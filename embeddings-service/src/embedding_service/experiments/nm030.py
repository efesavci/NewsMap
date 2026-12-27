"""NM-030: which NM-019 rule rejects genuine matches, and what happens when the largest one changes.

  diagnose  Asks every rule about every same-event pair of the seen NM-021 and NM-026 news, breaks the
            gate down by evidence group, and writes DIAGNOSIS.md and diagnosis.json.
  freeze    Scores the settings grid on tuning data, applies the choice rule of PROTOCOL.md and
            writes frozen.json. Never reads the fresh set.
  embed     Needs a model download (CPU workflow). Jina v3 vectors for the fresh set.
  runtime   Times the frozen arms on this machine.
  evaluate  Scores the frozen arms on the fresh and regression sets and writes the report.

Candidate generation is fixed: NM-019's attach step and its 0.847 merge floor. Only the gate, the pair
classifier's P(same), changes. Nothing here is used by the production worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import time
from collections import Counter
from dataclasses import asdict, dataclass, replace
from itertools import product
from pathlib import Path

import numpy as np

from embedding_service.experiments import nm017, nm018, nm019, nm020, nm021, nm026
from embedding_service.experiments.aspects import parse
from embedding_service.experiments.methods import run_persistent
from embedding_service.experiments.timematch import firm_conflict

ROOT = nm017.ROOT
DIR = ROOT / "benchmarks" / "nm-030"
VECTORS = DIR / "vectors"
FRESH = DIR / "fresh.json"
FROZEN = DIR / "frozen.json"
MODEL = nm020.MODEL
SET = "nm030-fresh"
SEEN_NEWS = ("fresh", nm026.SET, "real")                # NM-021, NM-026 and NM-020 news
TUNING = (*nm020.TUNING, *SEEN_NEWS)
REGRESSION = nm020.BENCHMARKS
SET_TITLES = nm021.SET_TITLES | {SET: "Fresh news", "fresh": "NM-021 news", nm026.SET: "NM-026 news", "nm017-tuning": "NM-017 tuning",
                                 "nm-013": "NM-013", "nm018-dev": "NM-018 dev", "nm019-tuning": "NM-019 tuning"}
GAP = "log_hours_apart18@aligned"
BASE_COLUMNS = tuple(nm021.row_columns("none"))
EVIDENCE = ("general", "action", "location", "quantities", "actors18", "time18")
GATES = (0.5, 0.55, 0.6, 0.65, 0.7, 0.8)
LIMITS = (12, 18, 24, 30, 36, 48)
CEILING = -1.0                                          # merge floor that proposes every pair

# A headline that says its event happened before: "hits bridge again", "third school attack".
REPEAT = re.compile(r"\b(again|another|second|third|fourth|fifth|once more|aftershocks?|latest|new wave|fresh|further|renewed|"
                    r"repeat(?:ed)?|days? after|(?:two|three|four) days)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Setting:
    """How one arm's gate treats the hours between two publication times, and where it cuts."""
    pool: str = "nm019"                                 # training data: "nm019", or "news" with the seen real news added
    column: bool = True                                 # False: refitted without the gap column
    limit: int = 0                                      # gaps up to this many hours count as zero
    shared: bool = False                                # only if both reports share something specific
    repeats: bool = False                               # not if exactly one headline announces a repeat
    gate: float = 0.5

    def label(self) -> str:
        text = "no gap column" if not self.column else f"gaps up to {self.limit} h count as zero" if self.limit else "gap as in NM-019"
        text += ", if something specific is shared" if self.shared else ""
        text += ", unless one headline announces a repeat" if self.repeats else ""
        return f"{text}; trained on {'NM-019 data and seen news' if self.pool == 'news' else 'NM-019 data'}; gate {self.gate:g}"


# --- data ------------------------------------------------------------------------------------------

def load(name: str) -> nm017.Fixture:
    if name == SET:
        nm017.FIXTURES.setdefault(SET, FRESH)
        return nm017.load(SET)
    return nm026.load((name,))[name]


def vectors(fixture: nm017.Fixture) -> dict[str, np.ndarray]:
    return nm017.vectors_for(fixture, MODEL, VECTORS) if fixture.name == SET else nm026.vectors(fixture)


@dataclass
class Data:
    """One set with NM-019's pair columns and what decides whether a gap is forgiven."""
    fixture: nm017.Fixture
    general: np.ndarray
    pairs: np.ndarray
    y: np.ndarray                                       # 2 same, 1 related, 0 unrelated
    table: dict[str, np.ndarray]
    links: dict[str, np.ndarray]                        # NM-026's shared evidence, per article pair
    shared: np.ndarray                                  # per pair: a place, another name, or two distinctive headline terms
    repeat: np.ndarray                                  # per pair: exactly one headline announces a repeat
    conflict: np.ndarray                                # per pair: both reports firmly state different days

    @property
    def hours(self) -> np.ndarray:
        return np.expm1(self.table["log_hours_apart18"])


def build(name: str) -> Data:
    fixture = load(name)
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    vec = vectors(fixture)
    pairs, y, _ = nm017.pairs_and_labels(fixture)
    table = nm019.feature_table(fixture, vec, pairs, extraction)
    links = nm026.route_links(fixture, extraction)
    return Data(fixture, vec["general"], pairs, y, table, links, *evidence(fixture, extraction, pairs, links))


def evidence(fixture, extraction, pairs, links) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    i, j = pairs.T
    titles = [a["title"] for a in fixture.articles]
    announced = np.array([bool(REPEAT.search(t)) for t in titles])
    shared = (links["place"][i, j] >= 1) | (links["entity"][i, j] >= 1) | (links["headline"][i, j] >= 2)
    return shared, announced[i] != announced[j], firm_conflict(extraction.times, titles, pairs)


def build_all(names, jobs: int = 4) -> dict[str, Data]:
    from joblib import Parallel, delayed
    return dict(zip(names, Parallel(n_jobs=jobs)(delayed(build)(n) for n in names), strict=True))


# --- the gate ----------------------------------------------------------------------------------------

def forgiven(d: Data, s: Setting) -> np.ndarray:
    """Pairs whose publication gap counts as zero. Two firmly stated, different days are never forgiven."""
    ok = (d.hours <= s.limit + 1e-6) & (s.limit > 0) & ~d.conflict
    if s.shared:
        ok &= d.shared
    if s.repeats:
        ok &= ~d.repeat
    return ok


def matrix(d: Data, s: Setting) -> np.ndarray:
    columns = {c: d.table[c] for c in BASE_COLUMNS if s.column or c != GAP}
    if s.column and s.limit:
        columns[GAP] = np.where(forgiven(d, s), 0.0, columns[GAP])
    return np.column_stack(list(columns.values()))


@dataclass(frozen=True)
class Weights:
    """A three-class logistic regression as plain numbers, so a frozen arm is never refitted."""
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    intercept: np.ndarray

    @classmethod
    def of(cls, model) -> Weights:
        scaler, lr = model[0], model[-1]
        return cls(*(np.round(v, 5) for v in (scaler.mean_, scaler.scale_, lr.coef_, lr.intercept_)))

    @classmethod
    def load(cls, raw: dict) -> Weights:
        return cls(**{k: np.array(v) for k, v in raw.items()})

    def dump(self) -> dict:
        return {k: getattr(self, k).tolist() for k in ("mean", "scale", "coef", "intercept")}

    def proba(self, x: np.ndarray) -> np.ndarray:
        z = (x - self.mean) / self.scale @ self.coef.T + self.intercept
        e = np.exp(z - z.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)


def nm019_weights() -> Weights:
    row, _, _ = nm026.matcher()
    return Weights(row.mean, row.scale, row.coef, row.intercept)


def training_view(s: Setting) -> Setting:
    """What the classifier is fitted on. With NM-019's own data a forgiven gap is a change at scoring
    time only: the weights stay NM-019's. With the news added the classifier learns from forgiven gaps."""
    return Setting(s.pool, s.column) if s.pool == "nm019" else replace(s, gate=0.5)


def pool_sets(pool: str) -> tuple[str, ...]:
    return ("nm017-tuning", *SEEN_NEWS) if pool == "news" else ("nm017-tuning",)


@dataclass
class Fitted:
    """Weights for unseen sets, and for each training set the weights that never saw it."""
    final: Weights
    held: dict[str, list[tuple[np.ndarray, Weights]]]   # set -> [(its pairs, weights)]

    def proba(self, name: str, x: np.ndarray) -> np.ndarray:
        out = self.final.proba(x)
        for mask, weights in self.held.get(name, []):
            out[mask] = weights.proba(x[mask])
        return out


def _folds(names, data) -> np.ndarray:
    """Five folds of whole story families, drawn as NM-019 drew them."""
    family = [f"{n}:{data[n].fixture.family[i]}" for n in names for i, _ in data[n].pairs]
    known = sorted(set(family))
    order = np.random.default_rng(nm017.SEED).permutation(len(known))
    fold_of = {known[k]: rank % 5 for rank, k in enumerate(order)}
    return np.array([fold_of[f] for f in family])


def fit(view: Setting, data: dict[str, Data]) -> Fitted:
    names = pool_sets(view.pool)
    x, y = np.vstack([matrix(data[n], view) for n in names]), np.concatenate([data[n].y for n in names])
    source = np.concatenate([[n] * len(data[n].y) for n in names])
    fold = _folds(names, data)
    model, c, _ = nm017.fit(x, y, fold)
    final = nm019_weights() if view == Setting() else Weights.of(model)
    held: dict[str, list] = {}
    for n in names:
        mine = source == n
        if n in SEEN_NEWS:                              # leave the whole set out, C chosen without it
            held[n] = [(np.ones(mine.sum(), dtype=bool), Weights.of(nm017.fit(x[~mine], y[~mine], fold[~mine])[0]))]
        else:
            held[n] = [((fold == k)[mine], Weights.of(nm017.make_classifier(c).fit(x[fold != k], y[fold != k]))) for k in np.unique(fold[mine])]
    return Fitted(final, held)


def same(d: Data, proba: np.ndarray) -> np.ndarray:
    return nm017.same_matrix(len(d.fixture.articles), d.pairs, proba)


# --- replay ------------------------------------------------------------------------------------------

def replay(d: Data, p_same: np.ndarray, gate: float, floor: float | None = None) -> tuple[dict[str, str], nm026.CandidateHybrid]:
    _, params, _ = nm026.matcher()
    view = nm026.Data(d.fixture, d.general, p_same, d.links)
    run = nm026.CandidateHybrid(view, params, gate, nm026.Generator(params.merge_floor if floor is None else floor))
    return run.run(), run


def score(d: Data, p_same: np.ndarray, gate: float, floor: float | None = None) -> dict:
    return nm021.pair_metrics(d.fixture.articles, replay(d, p_same, gate, floor)[0])


# --- diagnose ----------------------------------------------------------------------------------------

RULES = {"aspect": "gate: P(same) below 0.5", "entity": "shared name: cosine below 0.887 and no shared name or enough shared words",
         "event-type": "event type: headlines name different types", "time": "span: more than 72 hours apart", "place": "country: different countries"}


def failing_rules(d: Data, p_same: np.ndarray) -> list[tuple[int, int, set[str]]]:
    """Every rule that rejects each same-event pair when the two reports are compared alone."""
    _, params, gate = nm026.matcher()
    probe = nm017.AspectGatedHybrid(d.fixture.articles, d.general, params, p_same, gate)
    out = []
    for i, j in nm026.gold_pairs(nm026.Data(d.fixture, d.general, p_same, {})):
        a, b = probe._singleton(i), probe._singleton(j)
        overlap = len(a.words & b.words) / max(1, min(len(a.words), len(b.words)))
        tests = {"aspect": p_same[i, j] < gate, "time": abs(a.first - b.first) > params.max_span_hours * 3600,
                 "place": bool(a.countries and b.countries and not a.countries & b.countries),
                 "event-type": bool(a.anchor_types and b.anchor_types and not a.anchor_types & b.anchor_types),
                 "entity": float(d.general[i] @ d.general[j]) < params.strong_cosine and not a.context_entities & b.context_entities and overlap < params.context}
        out.append((i, j, {r for r, hit in tests.items() if hit}))
    return out


def group_columns(name: str) -> list[int]:
    known = set(nm019.group(name))
    return [k for k, c in enumerate(BASE_COLUMNS) if c.split("@")[0] in known]


def gate_breakdown(d: Data) -> dict:
    """For each evidence group: rejected genuine pairs that pass once the group reads like an accepted
    genuine pair's, and close pairs of different events that would pass with them."""
    weights = nm019_weights()
    x = matrix(d, Setting())
    p = weights.proba(x)[:, 2]
    genuine, close = d.y == 2, (d.y != 2) & (d.table["cos_general"] >= 0.80) & (d.hours <= 72)
    rejected, accepted = genuine & (p < 0.5), genuine & (p >= 0.5)
    out = {"genuine": int(genuine.sum()), "rejected": int(rejected.sum()), "readAsRelated": int((weights.proba(x)[rejected].argmax(1) == 1).sum()),
           "closeOthers": int(close.sum()), "closeOthersPassing": int((p[close] >= 0.5).sum()),
           "medianHoursApart": {"accepted": round(float(np.median(d.hours[accepted])), 1), "rejected": round(float(np.median(d.hours[rejected])), 1)},
           "acceptedByHours": {}, "groups": {}}
    for low, high in ((0, 1), (1, 12), (12, 24), (24, 48), (48, 1e9)):
        band = genuine & (d.hours >= low - 1e-6) & (d.hours < high - 1e-6)
        out["acceptedByHours"][f"{low} to {high} h" if high < 1e9 else f"{low} h or more"] = [int((band & accepted).sum()), int(band.sum())]
    for name, columns in [("publication gap alone", [BASE_COLUMNS.index(GAP)]), *((g, group_columns(g)) for g in EVIDENCE)]:
        changed = x.copy()
        changed[:, columns] = x[accepted][:, columns].mean(axis=0)
        q = weights.proba(changed)[:, 2]
        out["groups"][name] = {"rescued": int((q[rejected] >= 0.5).sum()), "closeOthersPassing": int((q[close] >= 0.5).sum())}
    return out


def diagnose(args) -> None:
    data = build_all(("fresh", nm026.SET), args.jobs)
    weights, (_, _, gate) = nm019_weights(), nm026.matcher()
    out = {}
    for name, d in data.items():
        p_same = same(d, weights.proba(matrix(d, Setting())))
        alone = failing_rules(d, p_same)
        entry = out[name] = {"any": Counter(r for _, _, f in alone for r in f), "only": Counter(next(iter(f)) for _, _, f in alone if len(f) == 1),
                             "passing": sum(not f for _, _, f in alone), "pairs": len(alone), "gate": gate_breakdown(d), "replay": {}}
        for label, floor in (("NM-019 candidates", None), ("every pair", CEILING)):
            assignment, run = replay(d, p_same, gate, floor)
            view = nm026.Data(d.fixture, d.general, p_same, d.links)
            entry["replay"][label] = nm021.pair_metrics(d.fixture.articles, assignment) | {"stops": nm026.rejections(view, assignment, run)}
    (DIR / "diagnosis.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    lines = ["# NM-030 diagnosis", "", "Generated by `python -m embedding_service.experiments.nm030 diagnose` on news seen in earlier tasks.", "",
             "## Which rule rejects genuine pairs", "", "Each same-event pair compared alone. A pair can fail several rules; \"only this one\" means no other rule objects.", ""]
    lines += nm021._table(["Rule", *(f"{SET_TITLES[n]}: {k}" for n in out for k in ("rejects", "only this one"))], [
        [text, *(e[k][r] for e in out.values() for k in ("any", "only"))] for r, text in RULES.items()]
        + [["passes every rule", *(v for e in out.values() for v in (e["passing"], ""))], ["same-event pairs", *(v for e in out.values() for v in (e["pairs"], ""))]])
    lines += ["## Which evidence makes the gate reject", "", "Each group is set to its average among accepted genuine pairs, one at a time. \"Others\" are pairs of "
              "different events with cosine 0.80 or more, published within 72 hours.", ""]
    names = list(next(iter(out.values()))["gate"]["groups"])
    lines += nm021._table(["Evidence", *(f"{SET_TITLES[n]}: {k}" for n in out for k in ("rescued", "others passing"))],
                          [["as is", *(v for e in out.values() for v in (f"0 of {e['gate']['rejected']}", f"{e['gate']['closeOthersPassing']} of {e['gate']['closeOthers']}"))]]
                          + [[g, *(v for e in out.values() for v in e["gate"]["groups"][g].values())] for g in names])
    lines += ["## Genuine pairs the gate accepts, by hours between publication times", ""] + nm021._table(
        ["Hours apart", *(SET_TITLES[n] for n in out)], [[b, *(f"{e['gate']['acceptedByHours'][b][0]} of {e['gate']['acceptedByHours'][b][1]}" for e in out.values())]
                                                         for b in next(iter(out.values()))["gate"]["acceptedByHours"]])
    lines += ["## In the replay", "", "Where missed same-event pairs stop. Aspect is the gate.", ""] + nm021._table(
        ["News", "Candidates", "Recall", "Stops"], [[SET_TITLES[n], c, f"{r['recall']:.2f}", ", ".join(f"{k} {v}" for k, v in r["stops"].items())]
                                                    for n, e in out.items() for c, r in e["replay"].items()])
    (DIR / "DIAGNOSIS.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print("\n".join(lines))


# --- freeze ------------------------------------------------------------------------------------------

def grids() -> dict[str, list[Setting]]:
    guards = [(False, False), (False, True), (True, False), (True, True)]
    return {"NM-019": [Setting()],
            "gate threshold only": [Setting(gate=g) for g in GATES],
            "no gap": [Setting(column=False, gate=g) for g in GATES],
            "capped gap": [Setting(limit=h, gate=g) for h, g in product(LIMITS, GATES)],
            "capped gap, guarded": [Setting(limit=h, shared=a, repeats=b, gate=g) for h, (a, b), g in product(LIMITS, guards[1:], GATES)],
            "real news": [Setting("news", gate=g) for g in GATES],
            "real news, no gap": [Setting("news", column=False, gate=g) for g in GATES],
            "real news, guarded gap": [Setting("news", limit=h, shared=True, repeats=True, gate=g) for h, g in product((24, 48), GATES)]}


def choose(rows: list[dict], limit: int) -> dict:
    """PROTOCOL.md: within the false-merge limit the best mean F1, then the fewest false merges.
    With nothing within the limit, the fewest false merges, then the best mean F1."""
    allowed = [r for r in rows if r["falseMergePairs"] <= limit]
    if allowed:
        return max(allowed, key=lambda r: (r["meanF1"], -r["falseMergePairs"]))
    return min(rows, key=lambda r: (r["falseMergePairs"], -r["meanF1"]))


def _score_view(settings: list[Setting], data: dict[str, Data]) -> list[dict]:
    """All settings that share one fitted classifier."""
    fitted = fit(training_view(settings[0]), data)
    out = []
    for s in settings:
        runs = {n: score(d, same(d, fitted.proba(n, matrix(d, s))), s.gate) for n, d in data.items()}
        out.append(asdict(s) | {"label": s.label(), "meanF1": round(float(np.mean([r["f1"] for r in runs.values()])), 4),
                                "falseMergePairs": sum(r["falseMergePairs"] for r in runs.values()),
                                "tuning": {n: {k: r[k] for k in ("precision", "recall", "f1", "falseMergePairs")} for n, r in runs.items()}})
    return out


def setting(row: dict) -> Setting:
    return Setting(**{k: row[k] for k in Setting.__dataclass_fields__})


def freeze(args) -> None:
    from joblib import Parallel, delayed

    data = build_all(TUNING, args.jobs)
    grid = grids()
    views: dict[Setting, list[Setting]] = {}
    for s in dict.fromkeys(s for settings in grid.values() for s in settings):
        views.setdefault(training_view(s), []).append(s)
    chunks = [v[k:k + 12] for v in views.values() for k in range(0, len(v), 12)]
    scored = {setting(r): r for rows in Parallel(n_jobs=args.jobs)(delayed(_score_view)(c, data) for c in chunks) for r in rows}
    limit = scored[Setting()]["falseMergePairs"]
    arms = {name: dict(choose([scored[s] for s in settings], limit)) for name, settings in grid.items()}
    changed = {n: r for n, r in arms.items() if n != "NM-019"}
    best = choose(list(changed.values()), limit)
    candidate = next(n for n, r in changed.items() if r == best)
    qualifies = best["falseMergePairs"] <= limit and best["meanF1"] > arms["NM-019"]["meanF1"]
    if candidate == "capped gap, guarded":              # ablations of the candidate's guards, never eligible
        s = setting(best)
        for name, part in (("candidate without guards", replace(s, shared=False, repeats=False)), ("candidate without the shared-evidence guard", replace(s, shared=False)),
                           ("candidate without the repeat guard", replace(s, repeats=False))):
            arms[name] = dict(scored[part])
    for r in arms.values():
        r["weights"] = fit(training_view(setting(r)), data).final.dump()
    _, params, _ = nm026.matcher()
    FROZEN.write_text(json.dumps({
        "candidate": candidate, "qualifies": qualifies, "falseMergeLimit": limit, "matcher": params.__dict__, "matcherSha256": _sha(nm021.FROZEN),
        "freshSha256": _sha(FRESH), "genericTermsSha256": hashlib.sha256(" ".join(sorted(nm026.generic_terms())).encode()).hexdigest(),
        "repeatPattern": REPEAT.pattern, "arms": arms, "grid": list(scored.values())}, indent=1) + "\n", encoding="utf-8")
    for n, r in arms.items():
        print(f"{n}: F1 {r['meanF1']:.3f}, false merge pairs {r['falseMergePairs']}, {r['label']}")
    print("Candidate:", candidate, "within the limit" if qualifies else "outside the limit")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_frozen() -> dict:
    if not FROZEN.exists():
        raise SystemExit("frozen.json is missing: the fresh set is only scored after the freeze")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if (frozen["freshSha256"], frozen["matcherSha256"], frozen["repeatPattern"]) != (_sha(FRESH), _sha(nm021.FROZEN), REPEAT.pattern):
        raise SystemExit("fresh.json, the NM-019 matcher or the repeat words changed after the freeze")
    return frozen


# --- embed and runtime ----------------------------------------------------------------------------------

def embed(args) -> None:
    from embedding_service.experiments.embedders import load_encoder
    require_frozen()
    fixture = load(SET)
    vec = nm020.embed_kinds(load_encoder(MODEL, "cpu", False, 512), fixture)
    VECTORS.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(VECTORS / f"{SET}-{MODEL}.npz", **{
        f"{kind}|{a['id']}": v.astype(np.float32) for kind, m in vec.items() for a, v in zip(fixture.articles, m, strict=True)})


def runtime(args) -> None:
    """Seconds on this machine, median of `rounds`. Embedding is the same for every arm and not timed."""
    frozen = require_frozen()
    d = build(SET)
    extraction = nm018.extract(d.fixture, nm018.NM018_VARIANT)
    median = lambda f: float(np.median([nm026._timed(f) for _ in range(args.rounds)]))  # noqa: E731
    nm026.generic_terms()

    def extract_afresh():
        parse.cache_clear()                             # loading the set above filled spaCy's parse cache
        nm018.extract(load(SET), nm018.NM018_VARIANT)

    out: dict = {"articles": len(d.fixture.articles), "rounds": args.rounds, "windowPairs": len(d.pairs),
                 "extractSeconds": round(nm026._timed(extract_afresh), 3),
                 "featureSeconds": round(median(lambda: nm019.feature_table(d.fixture, vectors(d.fixture), d.pairs, extraction)), 3),
                 "guardSeconds": round(median(lambda: evidence(d.fixture, extraction, d.pairs, nm026.route_links(d.fixture, extraction))), 4), "arms": {}}
    for name, row in frozen["arms"].items():
        s, weights = setting(row), Weights.load(row["weights"])
        out["arms"][name] = {"gateSeconds": round(median(lambda: same(d, weights.proba(matrix(d, s)))), 4),  # noqa: B023
                             "replaySeconds": round(median(lambda: replay(d, same(d, weights.proba(matrix(d, s))), s.gate)), 4)}  # noqa: B023
    (DIR / "runtime.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


# --- evaluate -----------------------------------------------------------------------------------------

def slices(d: Data) -> dict[str, list[dict]]:
    events = {e["key"]: e for e in d.fixture.raw["events"]}
    articles = d.fixture.articles
    pick = lambda f: [a for a in articles if f(a, events[a["gold"]])]  # noqa: E731
    stories = Counter(e["family"] for e in events.values())
    return {"all": articles, "repeated events": pick(lambda a, e: e.get("repeated")), "follow-ups": pick(lambda a, e: e.get("followUp")),
            "stories with several events": pick(lambda a, e: stories[e["family"]] > 1), "stories with one event": pick(lambda a, e: stories[e["family"]] == 1),
            "with a lead": pick(lambda a, e: a["excerpt"]), "headline only": pick(lambda a, e: not a["excerpt"])}


def evaluate(args) -> None:
    frozen = require_frozen()
    data = build_all((SET, *REGRESSION), args.jobs)
    fresh = data[SET]
    kinds = {e["key"]: "repeated" if e.get("repeated") else "follow-up" if e.get("followUp") else "single" for e in fresh.fixture.raw["events"]}
    results: dict = {"candidate": frozen["candidate"], "qualifies": frozen["qualifies"], "arms": {}, "ceiling": {}, "slices": {}, "rejections": {},
                     "difference": {}, "groups": {}, "kinds": Counter(kinds.values()),
                     "fixtures": {n: {"articles": len(d.fixture.articles), "events": len(d.fixture.raw["events"]), "same": int((d.y == 2).sum())} for n, d in data.items()}}
    assigned = {}
    for name, row in frozen["arms"].items():
        s, weights = setting(row), Weights.load(row["weights"])
        p_same = {n: same(d, weights.proba(matrix(d, s))) for n, d in data.items()}
        results["arms"][name] = {"label": s.label()} | {n: score(d, p_same[n], s.gate) for n, d in data.items()}
        assignment, run = replay(fresh, p_same[SET], s.gate)
        assigned[name] = assignment
        view = nm026.Data(fresh.fixture, fresh.general, p_same[SET], fresh.links)
        results["rejections"][name] = nm026.rejections(view, assignment, run)
        results["ceiling"][name] = score(fresh, p_same[SET], s.gate, CEILING)
        results["slices"][name] = {k: nm021.pair_metrics(a, assignment) for k, a in slices(fresh).items()}
        results["groups"][name] = nm021.groups(fresh, assignment)
        if name != "NM-019":
            results["difference"][name] = nm021.bootstrap(fresh.fixture.articles, assignment, assigned["NM-019"])
    results["production"] = nm021.pair_metrics(fresh.fixture.articles, run_persistent(fresh.fixture.articles, fresh.general, 0.82))
    timing = DIR / "runtime.json"
    results["runtime"] = json.loads(timing.read_text(encoding="utf-8")) if timing.exists() else None
    (DIR / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    text = to_markdown(results, frozen)
    (DIR / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


def to_markdown(r: dict, frozen: dict) -> str:
    table = nm021._table
    best = r["candidate"]
    mark = lambda n: f"**{n}**" if n == best else n  # noqa: E731
    prf = lambda e: [f"{e['precision']:.2f}", f"{e['recall']:.2f}", f"{e['f1']:.2f}", e["falseMergePairs"]]  # noqa: E731
    head = ["Precision", "Recall", "F1", "False merge pairs"]
    f = r["fixtures"][SET]
    lines = ["# NM-030 results", "", "Generated by `python -m embedding_service.experiments.nm030 evaluate`. Settings were frozen on tuning data; the chosen arm is in "
             "bold. Reading: FINDINGS.md.", "", "## Fresh news", "",
             f"{f['articles']} reports, {f['events']} events, {f['same']} same-event pairs. Candidate generation is NM-019's in every row.", ""]
    lines += table(["Gate", *head, "Event pairs joined", "F1 minus NM-019, 90%"], [
        [mark(n), *prf(e[SET]), len(e[SET]["eventsJoined"]), "" if n == "NM-019" else "[{:+.3f}, {:+.3f}]".format(*r["difference"][n]["f1"])] for n, e in r["arms"].items()])
    lines += table(["Row", "Setting"], [[mark(n), e["label"]] for n, e in r["arms"].items()])
    p = r["production"]
    lines += [f"Production matcher at 0.82, for context: precision {p['precision']:.2f}, recall {p['recall']:.2f}, F1 {p['f1']:.2f}, {p['falseMergePairs']} false merge pairs.", ""]
    lines += ["### With every pair proposed", "", "The ceiling of each gate, not a candidate.", ""] + table(["Gate", *head], [[mark(n), *prf(e)] for n, e in r["ceiling"].items()])
    lines += ["### Slices", ""] + table(["Slice", "Gate", *head], [[s, mark(n), *prf(r["slices"][n][s])] for s in r["slices"]["NM-019"] for n in ("NM-019", best)])
    lines += ["### Events joined by mistake", ""] + table(["Gate", "Events"], [[mark(n), ", ".join(r["arms"][n][SET]["eventsJoined"])] for n in ("NM-019", best)])
    reasons = sorted({k for e in r["rejections"].values() for k in e})
    lines += ["### Where missed same-event pairs stop", "", "By check, as named in `hybrid.py`; aspect is the gate.", ""] + table(
        ["Gate", *reasons], [[mark(n), *(e.get(k, 0) for k in reasons)] for n, e in r["rejections"].items()])
    lines += ["### How each event was split", ""] + table(["Event", "NM-019", "Candidate"], [
        [k, " + ".join(map(str, v)), " + ".join(map(str, r["groups"][best][k]))] for k, v in r["groups"]["NM-019"].items() if sum(v) > 1])
    lines += ["## Regression sets", "", "F1, then false merge pairs.", ""] + table(["Gate", *(SET_TITLES[n] for n in REGRESSION)], [
        [mark(n), *(f"{e[s]['f1']:.2f}, {e[s]['falseMergePairs']}" for s in REGRESSION)] for n, e in r["arms"].items()])
    lines += ["## Tuning", "", f"Mean over seven seen sets. At most {frozen['falseMergeLimit']} false merge pairs were allowed.", ""] + table(
        ["Gate", "Mean F1", "False merge pairs", *(SET_TITLES[n] for n in TUNING)],
        [[mark(n), f"{e['meanF1']:.3f}", e["falseMergePairs"], *(f"{e['tuning'][s]['f1']:.2f}, {e['tuning'][s]['falseMergePairs']}" for s in TUNING)] for n, e in frozen["arms"].items()])
    t = r["runtime"]
    if t:
        ms = lambda s: f"{1000 * s / t['articles']:.2f} ms"  # noqa: E731
        lines += ["## Runtime", "", f"CPU, {t['articles']} fresh reports, median of {t['rounds']}. Embedding is the same for all rows and not counted.", ""] + table(
            ["Step", "Seconds", "Per report"],
            [["All rows: evidence extraction (one run)", t["extractSeconds"], ms(t["extractSeconds"])],
             [f"All rows: features for all {t['windowPairs']} pairs in the window", t["featureSeconds"], ms(t["featureSeconds"])],
             ["Guarded rows only: shared evidence and repeat words", t["guardSeconds"], ms(t["guardSeconds"])],
             *[[f"{n}: gate and replay", a["replaySeconds"], ms(a["replaySeconds"])] for n, a in t["arms"].items()]])
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("diagnose", "freeze", "evaluate"):
        sub.add_parser(name).add_argument("--jobs", type=int, default=4)
    sub.add_parser("embed")
    sub.add_parser("runtime").add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    {"diagnose": diagnose, "freeze": freeze, "embed": embed, "runtime": runtime, "evaluate": evaluate}[args.command](args)


if __name__ == "__main__":
    main()
