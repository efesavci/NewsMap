"""NM-026: candidate generation for the NM-019 gated hybrid, with its matcher held fixed.

  trace     Follows every same-event pair NM-019 misses on the NM-021 news through the replay:
            never proposed, or proposed and rejected, and by what. Writes TRACE.md and trace.json.
  freeze    Scores the settings grid on tuning data, applies the choice rule of PROTOCOL.md and
            writes frozen.json. Never reads the fresh set.
  embed     Needs a model download (CPU workflow). Jina v3 vectors for the fresh set.
  runtime   Times candidate generation and replay for the frozen arms on this machine.
  evaluate  Scores the frozen arms on the fresh and regression sets and writes the report.

What is fixed: the production EventMatcher attach step, every consistency check, the classifier
weights and the 0.5 gate, all read from benchmarks/nm-021/frozen.json. What varies: which pairs of
events the merge step hands to those checks. Nothing here is used by the production worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import combinations
from pathlib import Path

import numpy as np

from embedding_service.experiments import nm017, nm018, nm019, nm020, nm021
from embedding_service.experiments.aspects import ACTION_FAMILIES, country_words, parse
from embedding_service.experiments.hybrid import HybridParams
from embedding_service.experiments.methods import EVENT_TYPES, content_tokens, run_persistent

ROOT = nm017.ROOT
DIR = ROOT / "benchmarks" / "nm-026"
VECTORS = DIR / "vectors"
FRESH = DIR / "fresh.json"
FROZEN = DIR / "frozen.json"
MODEL = nm020.MODEL
SET = "nm026-fresh"                                     # nm021's fresh set keeps the name "fresh"
TUNING = (*nm020.TUNING, "fresh")
REGRESSION = (*nm020.BENCHMARKS, "real")
ROUTES = ("place", "entity", "time", "headline")
FLOORS = (0.84, 0.83, 0.82, 0.81, 0.80, 0.79, 0.78, 0.76, 0.74, 0.72, 0.70)
ROUTE_FLOORS = (0.0, 0.70, 0.74, 0.78)
SPAN_HOURS = 72                                         # NM-019's span check rejects anything wider
COSINE_COLUMN = "cos_general"


@dataclass(frozen=True)
class Generator:
    """Which event pairs reach the matcher: closest members at or above `floor`, or any member pair
    that one of `routes` links and whose cosine is at least `route_floor`."""
    floor: float
    routes: tuple[str, ...] = ()
    route_floor: float = 0.0
    terms: int = 2                                      # distinctive headline terms that must be shared

    def label(self) -> str:
        text = f"cosine at least {self.floor:g}"
        if self.routes:
            text += " or " + ", ".join(f"headline ({self.terms}+ terms)" if r == "headline" else r for r in self.routes)
            text += f" at cosine {self.route_floor:g} or more" if self.route_floor else " at any cosine"
        return text


# --- data ------------------------------------------------------------------------------------------

def load(names) -> dict[str, nm017.Fixture]:
    if SET in names:
        nm017.FIXTURES.setdefault(SET, FRESH)
    return {n: nm017.load(n) if n == SET else nm021.load((n,))[n] for n in names}


def vectors(fixture: nm017.Fixture) -> dict[str, np.ndarray]:
    return nm017.vectors_for(fixture, MODEL, VECTORS) if fixture.name == SET else nm021.vectors(fixture)


@dataclass
class Data:
    """One set with everything the fixed matcher and the retrieval routes read."""
    fixture: nm017.Fixture
    general: np.ndarray
    same: np.ndarray                                    # NM-019's P(same) for every article pair
    links: dict[str, np.ndarray]                        # route -> shared evidence count per article pair

    @property
    def cosine(self) -> np.ndarray:
        return self.general @ self.general.T


def matcher() -> tuple[nm021.FrozenRow, HybridParams, float]:
    frozen = json.loads(nm021.FROZEN.read_text(encoding="utf-8"))
    return nm021.frozen_rows(frozen, [nm021.BASELINE])[nm021.BASELINE]


def same_event_table(fixture: nm017.Fixture, extraction=None) -> nm021.Data:
    vec = vectors(fixture)
    pairs, y, hard = nm017.pairs_and_labels(fixture)
    extraction = extraction or nm018.extract(fixture, nm018.NM018_VARIANT)
    return nm021.Data(fixture, vec["general"], pairs, y, hard, nm019.feature_table(fixture, vec, pairs, extraction))


def build(names) -> dict[str, Data]:
    """P(same) comes from the frozen weights, except on the classifier's own training set, where
    NM-021's out-of-fold probabilities are recomputed so tuning does not read fitted scores."""
    row, _, _ = matcher()
    out = {}
    for name, fixture in load(names).items():
        extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
        table = same_event_table(fixture, extraction)
        scorer = nm021.fit_row("nm019", "none", {name: table}) if name == "nm017-tuning" else row
        out[name] = Data(fixture, table.general, scorer.same(name, table), route_links(fixture, extraction))
    return out


# --- retrieval routes --------------------------------------------------------------------------------

@lru_cache(maxsize=None)
def generic_terms(leave_out: str = "") -> frozenset[str]:
    """Headline words that say what kind of event it is, not which one: the event vocabularies of
    NM-013 and NM-017, country names, and words used by headlines of two or more tuning events.
    A tuning set is scored without its own headlines (`leave_out`), as a new set would be."""
    known = {w for v in (*ACTION_FAMILIES.values(), *EVENT_TYPES.values()) for term in v for w in content_tokens(term)}
    known |= {w for name in country_words() for w in content_tokens(name)}
    events: Counter = Counter()
    for name in TUNING:
        if name == leave_out:
            continue
        by_event = defaultdict(set)
        for a in _raw_articles(name):
            by_event[a["gold"]] |= content_tokens(a["title"])
        events.update(w for words in by_event.values() for w in words)
    return frozenset(known | {w for w, n in events.items() if n >= 2})


def _raw_articles(name: str) -> list[dict]:
    from embedding_service.benchmarks.event_matching import fixture_articles, load_fixture
    path = {**nm017.FIXTURES, **nm018.NEW_FIXTURES, **nm019.NEW_FIXTURES, "fresh": nm021.FRESH}[name]
    return fixture_articles(load_fixture(path))


def distinctive_terms(title: str, leave_out: str = "") -> set[str]:
    return {w for w in content_tokens(title) if not any(c.isdigit() for c in w)} - generic_terms(leave_out)


def route_links(fixture: nm017.Fixture, extraction: nm018.Extraction) -> dict[str, np.ndarray]:
    """Evidence shared by each article pair within the span check's 72 hours, per route.

    place     place names below country level (spaCy GPE, LOC, FAC)
    entity    other named entities: people, organisations, products
    time      same estimated occurrence day and a shared country and event family
    headline  distinctive headline terms
    """
    aspects = fixture.aspects
    terms = [distinctive_terms(a["title"], fixture.name) for a in fixture.articles]
    n = len(aspects)
    out = {r: np.zeros((n, n), dtype=np.int16) for r in ROUTES}
    for i, j in combinations(range(n), 2):
        a, b = aspects[i], aspects[j]
        if abs(a.published - b.published) > SPAN_HOURS * 3600:
            continue
        shared = {"place": len(a.places & b.places),
                  "entity": len((a.entities - a.places) & (b.entities - b.places)),
                  "time": int(extraction.times[i].day == extraction.times[j].day and bool(a.countries & b.countries)
                              and bool(a.actions & b.actions)),
                  "headline": len(terms[i] & terms[j])}
        for r, value in shared.items():
            out[r][i, j] = out[r][j, i] = value
    return out


def linked(d: Data, g: Generator) -> np.ndarray:
    """Article pairs a route proposes, before the cosine floor is applied on top."""
    hit = np.zeros_like(d.cosine, dtype=bool)
    for r in g.routes:
        hit |= d.links[r] >= (g.terms if r == "headline" else 1)
    return hit & (d.cosine >= g.route_floor)


# --- replay ------------------------------------------------------------------------------------------

class CandidateHybrid(nm017.AspectGatedHybrid):
    """The NM-019 replay with a pluggable proposer. Attach, checks, gate and merge order are inherited.
    `history` records what happened to each article pair, for the trace and the candidate counts."""

    def __init__(self, d: Data, params: HybridParams, gate: float, g: Generator) -> None:
        super().__init__(d.fixture.articles, d.general, params, d.same, gate)
        self.generator, self.hits = g, linked(d, g)
        self.history: dict[tuple[int, int], set[tuple[str, str]]] = defaultdict(set)
        self.proposals: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()
        self.checks, self.stage = 0, "attach"

    def _note(self, left, right, outcome: str) -> None:
        for i in left:
            for j in right:
                self.history[min(i, j), max(i, j)].add((self.stage, outcome))

    def check(self, a, b, cosine):
        failed = super().check(a, b, cosine)
        self._note(a.members, b.members, failed or "accepted")
        if self.stage == "merge":
            self.checks += 1
            self.proposals.add(tuple(sorted((tuple(sorted(a.members)), tuple(sorted(b.members))))))
        return failed

    def _attach(self, index: int) -> None:
        self.stage = "attach"
        for e in self.events.values():
            near = abs(self.times[index] - e.last) <= self.params.window_hours * 3600
            if near and float(self.unit[index] @ e.centroid) >= 0.78 - 1e-6:        # the matcher's own shortlist
                self._note([index], e.members, "shortlisted")
        super()._attach(index)

    def _propose(self, now: float) -> None:
        self.stage = "merge"
        active = [e for e in self.events.values() if now - e.last <= self.params.window_hours * 3600]
        pairs = []
        for a, b in combinations(active, 2):
            cosine = self._closest(a, b)
            if cosine >= self.generator.floor or self.hits[np.ix_(a.members, b.members)].any():
                pairs.append((cosine, a.event_id, b.event_id))
        for cosine, left, right in sorted(pairs, reverse=True):
            a, b = self.events.get(left), self.events.get(right)
            if a is None or b is None or self.check(a, b, cosine):
                continue
            keep, other = sorted((a, b), key=lambda e: (e.first, e.event_id))
            self._absorb(keep, other)
            del self.events[other.event_id]


def replay(d: Data, g: Generator) -> tuple[dict[str, str], CandidateHybrid]:
    _, params, gate = matcher()
    run = CandidateHybrid(d, params, gate, g)
    return run.run(), run


def gold_pairs(d: Data) -> list[tuple[int, int]]:
    articles = d.fixture.articles
    return [(i, j) for i, j in combinations(range(len(articles)), 2) if articles[i]["gold"] == articles[j]["gold"]]


def result(d: Data, g: Generator) -> tuple[dict, dict[str, str]]:
    """Candidate recall counts a same-event pair when the merge step is given the two articles' events
    or they were already joined; `pairRecall` is the stricter share the generator links directly."""
    assignment, run = replay(d, g)
    articles, gold = d.fixture.articles, gold_pairs(d)
    together = [assignment[articles[i]["id"]] == assignment[articles[j]["id"]] for i, j in gold]
    reached = [t or any(stage == "merge" for stage, _ in run.history.get(p, ())) for p, t in zip(gold, together, strict=True)]
    n = len(articles)
    direct = np.triu((d.cosine >= g.floor) | linked(d, g), 1)
    window = np.zeros((n, n), dtype=bool)
    pairs, _, _ = nm017.pairs_and_labels(d.fixture)
    window[pairs[:, 0], pairs[:, 1]] = True
    direct &= window
    return nm021.pair_metrics(articles, assignment) | {
        "candidateRecall": round(float(np.mean(reached)), 4), "pairRecall": round(float(np.mean([direct[p] for p in gold])), 4),
        "pairsPerArticle": round(int(direct.sum()) / n, 2), "eventPairsPerArticle": round(len(run.proposals) / n, 2),
        "checksPerArticle": round(run.checks / n, 2)}, assignment


# --- trace -------------------------------------------------------------------------------------------

OUTCOMES = ("never proposed: not shortlisted at attach either", "never proposed: shortlisted at attach, below the matcher's score",
            "proposed, rejected", "proposed and accepted at some point")


def fate(history: set[tuple[str, str]]) -> tuple[str, str]:
    """What happened to one missed pair: the stage it reached, and the checks that rejected it."""
    merge = sorted({o for s, o in history if s == "merge"})
    attach = sorted({o for s, o in history if s == "attach" and o not in ("shortlisted", "accepted")})
    if "accepted" in merge:
        return OUTCOMES[3], ""
    if merge:
        return OUTCOMES[2], " and ".join(merge)
    if attach:
        return "attach blocked by a check", " and ".join(attach)
    return (OUTCOMES[1] if ("attach", "shortlisted") in history else OUTCOMES[0]), ""


def trace_set(d: Data, table: nm021.Data | None = None) -> dict:
    """The missed same-event pairs of plain NM-019, split at the merge floor. For the pairs that were
    never proposed it also asks the fixed checks what they would say about the two articles alone."""
    row, params, gate = matcher()
    assignment, run = replay(d, Generator(params.merge_floor))
    articles, cosine = d.fixture.articles, d.cosine
    missed = [(i, j) for i, j in gold_pairs(d) if assignment[articles[i]["id"]] != assignment[articles[j]["id"]]]
    out = {"samePairs": len(gold_pairs(d)), "missed": len(missed), "belowFloor": 0, "fates": {"below": Counter(), "above": Counter()},
           "neverProposedChecks": Counter(), "cosineBands": Counter(), "gateIfCosineWereStrong": 0, "pairs": []}
    raised = None
    if table is not None:
        table = nm021.Data(**{**table.__dict__, "table": {**table.table, COSINE_COLUMN: np.maximum(table.table[COSINE_COLUMN], params.strong_cosine)}})
        raised = row.same(d.fixture.name, table)
    probe = nm017.AspectGatedHybrid(articles, d.general, params, d.same, gate)
    for i, j in missed:
        low = cosine[i, j] < params.merge_floor
        stage, why = fate(run.history.get((i, j), set()))
        out["belowFloor"] += bool(low)
        out["fates"]["below" if low else "above"][f"{stage}{': ' + why if why else ''}"] += 1
        entry = {"a": articles[i]["id"], "b": articles[j]["id"], "event": articles[i]["gold"], "cosine": round(float(cosine[i, j]), 3),
                 "pSame": round(float(d.same[i, j]), 3), "stage": stage, "rejectedBy": why}
        if low:
            out["cosineBands"]["below 0.78" if cosine[i, j] < 0.78 else "0.78 to 0.847"] += 1
            if stage in OUTCOMES[:2]:
                verdict = probe.check(probe._singleton(i), probe._singleton(j), float(cosine[i, j])) or "would pass"
                entry["checkAlone"] = verdict
                out["neverProposedChecks"][verdict] += 1
                if verdict == "aspect" and raised is not None:
                    out["gateIfCosineWereStrong"] += bool(raised[i, j] >= gate)
        out["pairs"].append(entry)
    return out


def trace(args) -> None:
    fixture = load(("fresh",))["fresh"]
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    table = same_event_table(fixture, extraction)
    row, params, gate = matcher()
    d = Data(fixture, table.general, row.same("fresh", table), route_links(fixture, extraction))
    r = trace_set(d, table)
    (DIR / "trace.json").write_text(json.dumps(r, indent=1) + "\n", encoding="utf-8")
    never = sum(n for s, n in r["fates"]["below"].items() if s.startswith("never proposed"))
    lines = ["# NM-026 trace of the pairs NM-019 misses", "",
             "Generated by `python -m embedding_service.experiments.nm026 trace` on the NM-021 news. Every pair is in `trace.json`.", "",
             f"{r['samePairs']} same-event pairs, {r['missed']} missed, {r['belowFloor']} of them below cosine {params.merge_floor}.", "",
             f"## The {r['belowFloor']} pairs below the floor", "",
             f"{never} were never proposed for a merge. {r['belowFloor'] - never} were, because another report of the same two groups was close enough, and were rejected.", ""]
    lines += nm021._table(["What happened", "Pairs"], [[s, n] for s, n in r["fates"]["below"].most_common()])
    lines += [f"Cosine: {', '.join(f'{n} {band}' for band, n in r['cosineBands'].items())}.", "",
              f"## What the fixed checks say about the {never} pairs never proposed", "", "Asked about the two reports alone.", ""]
    names = {"aspect": f"rejected by the gate (P(same) below {gate})", "entity": f"rejected: cosine below {params.strong_cosine} and no shared name or enough shared words",
             "place": "rejected: different countries", "event-type": "rejected: different event types", "time": "rejected: over 72 hours apart"}
    lines += nm021._table(["Verdict", "Pairs"], [[names.get(k, k), n] for k, n in r["neverProposedChecks"].most_common()])
    lines += [f"Of the {r['neverProposedChecks']['aspect']} the gate rejects, {r['gateIfCosineWereStrong']} would pass it if their cosine read {params.strong_cosine}.", "",
              "## Missed pairs above the floor", ""]
    lines += nm021._table(["What happened", "Pairs"], [[s, n] for s, n in r["fates"]["above"].most_common()])
    (DIR / "TRACE.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print("\n".join(lines))


# --- freeze -------------------------------------------------------------------------------------------

def threshold_grid() -> list[Generator]:
    return [Generator(f) for f in FLOORS]


def route_grid(floor: float) -> list[Generator]:
    out = []
    for size in range(1, len(ROUTES) + 1):
        for routes in combinations(ROUTES, size):
            for low in ROUTE_FLOORS:
                out += [Generator(floor, routes, low, terms) for terms in ((1, 2) if "headline" in routes else (2,))]
    return out


def summary(runs: dict[str, dict]) -> dict:
    mean = lambda k: round(float(np.mean([r[k] for r in runs.values()])), 4)  # noqa: E731
    return {"meanF1": mean("f1"), "falseMergePairs": sum(r["falseMergePairs"] for r in runs.values()),
            "candidateRecall": mean("candidateRecall"), "pairRecall": mean("pairRecall"),
            "eventPairsPerArticle": mean("eventPairsPerArticle"), "pairsPerArticle": mean("pairsPerArticle")}


def choose(rows: list[dict], limit: int) -> dict:
    """PROTOCOL.md: within the false-merge limit, best mean F1, then candidate recall, then fewest event pairs."""
    allowed = [r for r in rows if r["falseMergePairs"] <= limit] or [min(rows, key=lambda r: (r["falseMergePairs"], -r["meanF1"]))]
    return max(allowed, key=lambda r: (r["meanF1"], r["candidateRecall"], -r["eventPairsPerArticle"]))


def _score_grid(g: Generator, data: dict[str, Data]) -> dict:
    return asdict(g) | {"label": g.label()} | summary({n: result(d, g)[0] for n, d in data.items()})


def freeze(args) -> None:
    from joblib import Parallel, delayed

    data = build(TUNING)
    _, params, gate = matcher()
    base = Generator(params.merge_floor)
    grids = {"NM-019": [base], "threshold": threshold_grid(), "routes": route_grid(base.floor), "every pair": [Generator(-1.0)]}
    flat = [(arm, g) for arm, gs in grids.items() for g in gs]
    scored = Parallel(n_jobs=args.jobs)(delayed(_score_grid)(g, data) for _, g in flat)
    rows: dict[str, list[dict]] = defaultdict(list)
    for (arm, _), r in zip(flat, scored, strict=True):
        rows[arm].append(r)
    limit = rows["NM-019"][0]["falseMergePairs"]
    arms = {"NM-019": rows["NM-019"][0], "lower threshold": choose(rows["threshold"], limit), "extra routes": choose(rows["routes"], limit)}
    candidate = choose([arms["lower threshold"], arms["extra routes"]], limit)
    name = next(n for n, r in arms.items() if r is candidate)
    best = arms["extra routes"]
    for r in ROUTES:                                    # ablations at the chosen route settings, never eligible
        arms[f"only {r}"] = _score_grid(Generator(base.floor, (r,), best["route_floor"], best["terms"]), data)
    arms["every pair"] = rows["every pair"][0]
    FROZEN.write_text(json.dumps({
        "candidate": name, "falseMergeLimit": limit, "gate": gate, "matcher": params.__dict__,
        "matcherSha256": _sha(nm021.FROZEN), "freshSha256": _sha(FRESH), "genericTermsSha256": hashlib.sha256(" ".join(sorted(generic_terms())).encode()).hexdigest(),
        "arms": arms, "grid": {k: rows[k] for k in ("threshold", "routes")}}, indent=1) + "\n", encoding="utf-8")
    for n, r in arms.items():
        print(f"{n}: {r['label']}: F1 {r['meanF1']}, false merges {r['falseMergePairs']}, candidate recall {r['candidateRecall']}")
    print("Candidate:", name)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_frozen() -> dict:
    if not FROZEN.exists():
        raise SystemExit("frozen.json is missing: the fresh set is only scored after the freeze")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if frozen["freshSha256"] != _sha(FRESH) or frozen["matcherSha256"] != _sha(nm021.FROZEN):
        raise SystemExit("fresh.json or the NM-019 matcher changed after the freeze")
    return frozen


def generator(row: dict) -> Generator:
    return Generator(row["floor"], tuple(row["routes"]), row["route_floor"], row["terms"])


# --- embed and runtime ----------------------------------------------------------------------------------

def embed(args) -> None:
    from embedding_service.experiments.embedders import load_encoder
    require_frozen()
    fixture = load((SET,))[SET]
    vec = nm020.embed_kinds(load_encoder(MODEL, "cpu", False, 512), fixture)
    VECTORS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(VECTORS / f"{SET}-{MODEL}.npz", **{
        f"{kind}|{a['id']}": v.astype(np.float32) for kind, m in vec.items() for a, v in zip(fixture.articles, m, strict=True)})


def runtime(args) -> None:
    """Seconds on this machine, median of `rounds`. Embedding is the same for every arm and not timed."""
    frozen = require_frozen()
    fixture = load((SET,))[SET]
    median = lambda f: float(np.median([_timed(f) for _ in range(args.rounds)]))  # noqa: E731
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    table = same_event_table(fixture, extraction)
    pairs = table.pairs
    n = len(fixture.articles)
    generic_terms()

    def extract_afresh():
        parse.cache_clear()                             # loading the set above filled spaCy's parse cache
        nm018.extract(load((SET,))[SET], nm018.NM018_VARIANT)

    out: dict = {"articles": n, "rounds": args.rounds, "windowPairs": len(pairs),
                 "extractSeconds": round(_timed(extract_afresh), 3),
                 "featureSeconds": round(median(lambda: nm019.feature_table(fixture, vectors(fixture), pairs, extraction)), 3),
                 "linkSeconds": round(median(lambda: route_links(fixture, extraction)), 4), "arms": {}}
    d = Data(fixture, table.general, matcher()[0].same(SET, table), route_links(fixture, extraction))
    for name, row in frozen["arms"].items():
        g = generator(row)
        out["arms"][name] = {"replaySeconds": round(median(lambda: replay(d, g)), 4), "checks": replay(d, g)[1].checks}  # noqa: B023
    (DIR / "runtime.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


def _timed(f) -> float:
    began = time.perf_counter()
    f()
    return time.perf_counter() - began


# --- evaluate -----------------------------------------------------------------------------------------

def slices(d: Data) -> dict[str, list[dict]]:
    repeated = {e["key"] for e in d.fixture.raw["events"] if e.get("repeatedPlace")}
    articles = d.fixture.articles
    return {"all": articles, "repeated events at one place": [a for a in articles if a["gold"] in repeated],
            "with a lead": [a for a in articles if a["excerpt"]], "headline only": [a for a in articles if not a["excerpt"]],
            "without side stories": [a for a in articles if "sideStory" not in a]}


def rejections(d: Data, assignment: dict[str, str], run: CandidateHybrid) -> dict[str, int]:
    """Missed same-event pairs by the furthest point they reached under this generator."""
    ids = [a["id"] for a in d.fixture.articles]
    out: Counter = Counter()
    for i, j in gold_pairs(d):
        if assignment[ids[i]] != assignment[ids[j]]:
            stage, why = fate(run.history.get((i, j), set()))
            out["never proposed" if stage.startswith("never") else why or stage] += 1
    return dict(out.most_common())


def evaluate(args) -> None:
    frozen = require_frozen()
    data = build((SET, *REGRESSION))
    fresh = data[SET]
    arms = {n: generator(r) for n, r in frozen["arms"].items()}
    results: dict = {"candidate": frozen["candidate"], "arms": {}, "slices": {}, "rejections": {}, "difference": {}, "joined": {},
                     "fixtures": {n: {"articles": len(d.fixture.articles), "same": len(gold_pairs(d)), "events": len(d.fixture.raw["events"])} for n, d in data.items()}}
    assigned = {}
    for name, g in arms.items():
        entry = results["arms"][name] = {"label": g.label()}
        for n, d in data.items():
            entry[n], assigned[name, n] = result(d, g)
        assignment, run = replay(fresh, g)
        results["rejections"][name] = rejections(fresh, assignment, run)
        results["slices"][name] = {s: nm021.pair_metrics(a, assignment) for s, a in slices(fresh).items()}
        if name != "NM-019":
            results["difference"][name] = nm021.bootstrap(fresh.fixture.articles, assignment, assigned["NM-019", SET])
    results["curve"] = [{"label": g.label()} | result(fresh, g)[0] for g in (arms["NM-019"], *threshold_grid())]
    results["production"] = nm021.pair_metrics(fresh.fixture.articles, run_persistent(fresh.fixture.articles, fresh.general, 0.82))
    timing = DIR / "runtime.json"
    results["runtime"] = json.loads(timing.read_text(encoding="utf-8")) if timing.exists() else None
    (DIR / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    text = to_markdown(results, frozen)
    (DIR / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


def to_markdown(r: dict, frozen: dict) -> str:
    table = nm021._table
    mark = lambda n: f"**{n}**" if n == r["candidate"] else n  # noqa: E731
    two = lambda x: f"{x:.2f}"  # noqa: E731
    row = lambda e: [two(e["candidateRecall"]), two(e["pairRecall"]), e["pairsPerArticle"], e["eventPairsPerArticle"], two(e["precision"]),  # noqa: E731
                     two(e["recall"]), two(e["f1"]), e["falseMergePairs"]]
    head = ["Candidate recall", "Linked directly", "Article pairs per article", "Event pairs per article", "Precision", "Recall", "F1", "False merge pairs"]
    f = r["fixtures"][SET]
    lines = ["# NM-026 results", "", "Generated by `python -m embedding_service.experiments.nm026 evaluate`. Settings were frozen on tuning data; the chosen "
             "arm is in bold. Reading: FINDINGS.md.", "", "## Fresh news", "",
             f"{f['articles']} reports, {f['events']} events, {f['same']} same-event pairs. The matcher is NM-019's in every row.", ""]
    lines += table(["Candidates", *head, "F1 minus NM-019, 90%"], [
        [mark(n), *row(e[SET]), "" if n == "NM-019" else "[{:+.3f}, {:+.3f}]".format(*r["difference"][n]["f1"])] for n, e in r["arms"].items()])
    lines += ["Candidate recall: same-event pairs whose groups the merge step compares, or that are already joined. Linked directly: pairs the "
              "rule links on their own. Event pairs: distinct pairs of groups handed to the matcher.", ""]
    lines += table(["Row", "Rule"], [[n, e["label"].replace("cosine at least -1", "no floor")] for n, e in r["arms"].items()])
    p = r["production"]
    lines += [f"Production matcher at 0.82, for context: precision {two(p['precision'])}, recall {two(p['recall'])}, F1 {two(p['f1'])}, {p['falseMergePairs']} false merge pairs.", ""]
    names = [n for n in r["arms"] if not n.startswith("only")]
    lines += ["### Slices", ""] + table(["Slice", "Candidates", "Precision", "Recall", "F1", "False merge pairs", "Events joined"], [
        [s, mark(n), two(e["precision"]), two(e["recall"]), two(e["f1"]), e["falseMergePairs"], ", ".join(e["eventsJoined"])]
        for s in r["slices"]["NM-019"] for n in names for e in (r["slices"][n][s],)])
    reasons = sorted({k for n in names for k in r["rejections"][n]})
    lines += ["### Where missed same-event pairs stop", "", "By check, as named in `hybrid.py`; aspect is the 0.5 gate.", ""] + table(
        ["Candidates", *reasons], [[mark(n), *(r["rejections"][n].get(k, 0) for k in reasons)] for n in names])
    lines += ["### Every threshold", "", "Fresh news, for context. Only the frozen threshold was eligible.", ""] + table(
        ["Candidates", *head], [[c["label"], *row(c)] for c in r["curve"]])
    lines += ["## Regression sets", "", "F1, then false merge pairs.", ""] + table(["Candidates", *(nm021.SET_TITLES[n] for n in REGRESSION)], [
        [mark(n), *(f"{two(e[s]['f1'])}, {e[s]['falseMergePairs']}" for s in REGRESSION)] for n, e in r["arms"].items()])
    lines += ["## Tuning", "", "Mean over the four tuning sets and the NM-021 news.", ""] + table(
        ["Candidates", "F1", "False merge pairs", "Candidate recall", "Event pairs per article"],
        [[mark(n), f"{e['meanF1']:.3f}", e["falseMergePairs"], f"{e['candidateRecall']:.3f}", e["eventPairsPerArticle"]] for n, e in frozen["arms"].items()])
    t = r["runtime"]
    if t:
        ms = lambda s: f"{1000 * s / t['articles']:.2f} ms"  # noqa: E731
        lines += ["## Runtime", "", f"CPU, {t['articles']} fresh reports, median of {t['rounds']}. Embedding is the same for all rows and not counted.", ""] + table(
            ["Step", "Seconds", "Per report"],
            [["All rows: evidence extraction (one run)", t["extractSeconds"], ms(t["extractSeconds"])],
             [f"All rows: features for all {t['windowPairs']} pairs in the window", t["featureSeconds"], ms(t["featureSeconds"])],
             ["Extra routes only: linking pairs", t["linkSeconds"], ms(t["linkSeconds"])],
             *[[f"{n}: replay, {a['checks']} checks", a["replaySeconds"], ms(a["replaySeconds"])] for n, a in t["arms"].items()]])
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("trace", "embed", "evaluate"):
        sub.add_parser(name)
    sub.add_parser("freeze").add_argument("--jobs", type=int, default=4)
    sub.add_parser("runtime").add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    {"trace": trace, "freeze": freeze, "embed": embed, "runtime": runtime, "evaluate": evaluate}[args.command](args)


if __name__ == "__main__":
    main()
