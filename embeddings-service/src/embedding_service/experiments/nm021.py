"""NM-021: NM-020's cross-encoder scores as evidence inside the NM-019 gated hybrid.

  score     Needs model downloads (CPU workflow). Joined headline and lead of every article pair in
            the window through the three cross-encoders, both orders. Tuning sets by default,
            --heldout for the fresh and regression sets (also embeds the fresh set with Jina v3).
  freeze    Fits every row on tuning data, applies the choice rule of PROTOCOL.md and writes
            frozen.json. Never reads a held-out set.
  runtime   Needs model downloads. Times the frozen candidate's cross-encoders on the pairs its
            gate reads in the fresh set, and NM-019's own steps, on this machine.
  evaluate  Scores the frozen rows on the held-out sets and writes the report. Committed scores only.

See benchmarks/nm-021/PROTOCOL.md. Nothing here is used by the production worker.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import sys
import time
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import score as event_score
from embedding_service.experiments import nm017, nm018, nm019, nm020
from embedding_service.experiments.hybrid import HybridClusterer, HybridParams
from embedding_service.experiments.methods import run_persistent
from embedding_service.experiments.secondpass import CROSS_ENCODERS, part_text

ROOT = nm017.ROOT
DIR = ROOT / "benchmarks" / "nm-021"
SCORES = DIR / "scores"
FRESH = DIR / "fresh.json"
FROZEN = DIR / "frozen.json"
MODEL = nm020.MODEL
TUNING = nm020.TUNING
REGRESSION = (*nm020.BENCHMARKS, "real")
HELDOUT = ("fresh", *REGRESSION)
BASELINE = "nm019 | none"
POOLS = {"nm019": ("nm017-tuning",), "fixtures": ("nm017-tuning", "nm018-dev", "nm019-tuning"),
         "fixtures+hlgd": ("nm017-tuning", "nm018-dev", "nm019-tuning", "hlgd-train")}
CE_COLUMNS = {key: [f"{key}_full_{out}" for out in spec.outputs] for key, spec in CROSS_ENCODERS.items()}
ALL_CE = [c for cols in CE_COLUMNS.values() for c in cols]
EVIDENCE = {"none": [], "MiniLM": CE_COLUMNS["msmarco"], "NLI": CE_COLUMNS["nli"], "all three": ALL_CE}
logger = logging.getLogger("nm021")


# --- data -----------------------------------------------------------------------------------------

def load(names) -> dict[str, nm017.Fixture]:
    if "fresh" in names:
        nm017.FIXTURES.setdefault("fresh", FRESH)
    return {n: nm017.load(n) if n == "fresh" else nm020.load((n,))[n] for n in names}


def vectors(fixture: nm017.Fixture) -> dict[str, np.ndarray]:
    return nm017.vectors_for(fixture, MODEL, SCORES) if fixture.name == "fresh" else nm020.vectors(fixture)


@dataclass
class Data:
    """One set with NM-019's pair columns and the cross-encoder columns for every pair in the window."""
    fixture: nm017.Fixture
    general: np.ndarray
    pairs: np.ndarray
    y: np.ndarray                     # 2 same, 1 related, 0 unrelated
    hard: np.ndarray
    table: dict[str, np.ndarray]


def build(name: str, fixture: nm017.Fixture, phase: str) -> Data:
    vec = vectors(fixture)
    pairs, y, hard = nm017.pairs_and_labels(fixture)
    table = nm019.feature_table(fixture, vec, pairs, nm018.extract(fixture, nm018.NM018_VARIANT))
    stored = np.load(SCORES / f"rerank-{phase}.npz")
    if not np.array_equal(stored[f"{name}|pairs"], pairs):
        raise ValueError(f"Stored cross-encoder pairs for {name} do not match the fixture; run score again")
    table |= {str(c): stored[f"{name}|scores"][:, k].astype(float) for k, c in enumerate(stored["columns"])}
    return Data(fixture, vec["general"], pairs, y, hard, table)


def hlgd_train() -> tuple[dict, np.ndarray, np.ndarray]:
    """HLGD train pairs at or above cosine 0.78, as scored by NM-020: columns, labels, timelines."""
    stored = np.load(nm020.SCORES / "hlgd-train.npz")
    return ({c: stored[c].astype(float) for c in stored.files if c not in {"y", "timeline"}},
            stored["y"].astype(int), stored["timeline"].astype(int))


# --- score (needs models) ----------------------------------------------------------------------------

def rerank(jobs: list[tuple[dict, dict]], work: Path, tag: str, keys=tuple(CROSS_ENCODERS)) -> tuple[np.ndarray, dict]:
    """Joined headline and lead of each article pair, mean over both orders. One process per model."""
    texts = [t for a, b in jobs for t in ((part_text(a, "full"), part_text(b, "full")), (part_text(b, "full"), part_text(a, "full")))]
    unique = sorted(set(texts))
    at = {t: k for k, t in enumerate(unique)}
    path = work / f"{tag}-texts.json"
    path.write_text(json.dumps(unique), encoding="utf-8")
    columns, runs = [], {}
    for key in keys:
        out = work / f"{tag}-{key}.npy"
        subprocess.run([sys.executable, "-m", "embedding_service.experiments.nm020", "rerank-job", "--model", key,
                        "--texts", str(path), "--out", str(out)], check=True)
        columns.append(np.load(out)[[at[t] for t in texts]].reshape(len(jobs), 2, -1).mean(axis=1))
        runs[key] = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    return np.hstack(columns), runs


def require_frozen() -> dict:
    if not FROZEN.exists():
        raise SystemExit("frozen.json is missing: held-out sets are only read after the freeze")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if frozen["freshSha256"] != hashlib.sha256(FRESH.read_bytes()).hexdigest():
        raise SystemExit("fresh.json changed after the freeze")
    return frozen


def score(args) -> None:
    from embedding_service.experiments.resources import measured

    if args.heldout:
        require_frozen()
    SCORES.mkdir(parents=True, exist_ok=True)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    phase = "heldout" if args.heldout else "tuning"
    run: dict = {"phase": phase}
    fixtures = load(HELDOUT if args.heldout else TUNING)
    if args.heldout:
        from embedding_service.experiments.embedders import load_encoder
        with measured(run, "embedderLoad"):
            encoder = load_encoder(MODEL, "cpu", False, 512)
        fresh = fixtures["fresh"]
        with measured(run, "embedFresh"):
            vec = nm020.embed_kinds(encoder, fresh)
        np.savez_compressed(SCORES / f"fresh-{MODEL}.npz", **{
            f"{kind}|{a['id']}": v for kind, m in vec.items() for a, v in zip(fresh.articles, m, strict=True)})
        del encoder
    jobs, spans = [], {}
    for name, f in fixtures.items():
        pairs, _, _ = nm017.pairs_and_labels(f)
        spans[name] = (len(jobs), pairs)
        jobs += [(f.articles[i], f.articles[j]) for i, j in pairs]
    columns, run["rerankers"] = rerank(jobs, args.work_dir, phase)
    saved = {}
    for name, (start, pairs) in spans.items():
        saved[f"{name}|pairs"] = pairs.astype(np.int16)
        saved[f"{name}|scores"] = columns[start:start + len(pairs)].astype(np.float32)
    np.savez_compressed(SCORES / f"rerank-{phase}.npz", columns=np.array(ALL_CE), **saved)
    (SCORES / f"run-{phase}.json").write_text(json.dumps(run, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(run, indent=1))


# --- fitting -----------------------------------------------------------------------------------------

def row_columns(evidence: str) -> list[str]:
    base = next(c for c in nm019.pair_configs() if c.name == nm019.CANDIDATE).columns
    return [*base, *EVIDENCE[evidence]]


@dataclass
class Row:
    name: str
    columns: list[str]
    model: object
    c: float
    held: dict[str, np.ndarray]       # out-of-fold probabilities on the sets it was trained on

    def proba(self, name: str, data: Data) -> np.ndarray:
        if name in self.held:
            return self.held[name]
        return nm017.predict(self.model, np.column_stack([data.table[c] for c in self.columns]))

    def same(self, name: str, data: Data) -> np.ndarray:
        return nm017.same_matrix(len(data.fixture.articles), data.pairs, self.proba(name, data))

    def weights(self) -> list[float]:
        scaler, model = self.model[0], self.model[-1]
        values = np.concatenate([scaler.mean_, scaler.scale_, model.coef_.ravel(), model.intercept_])
        return [round(float(v), 5) for v in values]


def fit_row(pool: str, evidence: str, tuning: dict[str, Data]) -> Row:
    """NM-019's fit: three classes, C by five family folds, folds drawn the same way."""
    columns = row_columns(evidence)
    xs, ys, families, spans, start = [], [], [], {}, 0
    for n in POOLS[pool]:
        if n == "hlgd-train":
            table, y, timeline = hlgd_train()
            family = [f"{n}:{t}" for t in timeline]
        else:
            d = tuning[n]
            table, y = d.table, d.y
            family = [f"{n}:{d.fixture.family[i]}" for i, _ in d.pairs]
        xs.append(np.column_stack([table[c] for c in columns]))
        ys.append(y)
        families += family
        spans[n] = slice(start, start + len(y))
        start += len(y)
    x, y = np.vstack(xs), np.concatenate(ys)
    names = sorted(set(families))
    order = np.random.default_rng(nm017.SEED).permutation(len(names))
    fold_of = {names[k]: rank % 5 for rank, k in enumerate(order)}
    fold = np.array([fold_of[f] for f in families])
    model, c, _ = nm017.fit(x, y, fold)
    oof = nm017.out_of_fold(x, y, fold, c)
    return Row(f"{pool} | {evidence}", columns, model, c, {n: oof[s] for n, s in spans.items()})


def tune_gate(row: Row, tuning: dict[str, Data], sets: tuple[str, ...]) -> tuple[HybridParams, float]:
    """NM-019's sweep: best mean replay F1, then fewest false merges."""
    base = nm017.nm013_hybrid_params(MODEL)
    same = {n: row.same(n, tuning[n]) for n in sets}
    best = None
    for params, gate in nm017.gate_grid(tuning["nm017-tuning"].general, base):
        if gate <= 0:
            continue
        runs = [nm017.cluster(tuning[n].fixture, tuning[n].general, params, same[n], gate) for n in sets]
        objective = (np.mean([r["f1"] for r in runs]), -sum(r["falseMergePairs"] for r in runs))
        if best is None or objective > best[0]:
            best = (objective, params, gate)
    return best[1], best[2]


def choose(rows: dict[str, dict]) -> tuple[str, str]:
    """The rule in PROTOCOL.md. `rows`: name -> {"meanF1", "falseMergePairs"} on the four tuning sets."""
    limit = rows[BASELINE]["falseMergePairs"]
    with_ce = {n: r for n, r in rows.items() if not n.endswith("| none")}
    allowed = {n: r for n, r in with_ce.items() if r["falseMergePairs"] <= limit}
    if allowed:
        return max(allowed, key=lambda n: (allowed[n]["meanF1"], -allowed[n]["falseMergePairs"])), "best F1 within the false-merge limit"
    return min(with_ce, key=lambda n: (with_ce[n]["falseMergePairs"], -with_ce[n]["meanF1"])), "no row within the limit: fewest false merges"


def tuning_data() -> dict[str, Data]:
    return {n: build(n, f, "tuning") for n, f in load(TUNING).items()}


def tuned_row(pool: str, evidence: str, tuning: dict[str, Data]) -> tuple[str, dict]:
    sets = ("nm017-tuning", "nm-013") if pool == "nm019" else TUNING      # nm019: exactly as merged
    row = fit_row(pool, evidence, tuning)
    params, gate = tune_gate(row, tuning, sets)
    runs = {n: nm017.cluster(d.fixture, d.general, params, row.same(n, d), gate) for n, d in tuning.items()}
    return row.name, {
        "C": row.c, "gate": gate, "params": params.__dict__, "label": params.label(), "weights": row.weights(),
        "meanF1": round(float(np.mean([r["f1"] for r in runs.values()])), 4),
        "falseMergePairs": sum(r["falseMergePairs"] for r in runs.values()),
        "tuning": {n: {k: r[k] for k in ("precision", "recall", "f1", "falseMergePairs", "falseSplitPairs")} for n, r in runs.items()}}


def freeze(args) -> None:
    from joblib import Parallel, delayed

    tuning = tuning_data()
    rows = dict(Parallel(n_jobs=args.jobs)(delayed(tuned_row)(pool, evidence, tuning) for pool in POOLS for evidence in EVIDENCE))
    for name, entry in rows.items():
        print(f"{name}: mean F1 {entry['meanF1']:.3f}, false merge pairs {entry['falseMergePairs']}")
    name, why = choose(rows)
    FROZEN.write_text(json.dumps({"candidate": name, "why": why, "baseline": BASELINE,
                                  "freshSha256": hashlib.sha256(FRESH.read_bytes()).hexdigest(), "rows": rows}, indent=1) + "\n", encoding="utf-8")
    print(f"Candidate: {name} ({why})")


class FrozenRow:
    """A row as frozen: probabilities come from the committed weights, nothing is refitted."""

    def __init__(self, name: str, weights: list[float]) -> None:
        self.name, self.columns = name, row_columns(name.split(" | ")[1])
        n = len(self.columns)
        values = np.array(weights)
        self.mean, self.scale = values[:n], values[n:2 * n]
        self.coef, self.intercept = values[2 * n:-3].reshape(3, n), values[-3:]

    def proba(self, name: str, data: Data) -> np.ndarray:
        x = np.column_stack([data.table[c] for c in self.columns])
        z = (x - self.mean) / self.scale @ self.coef.T + self.intercept
        e = np.exp(z - z.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)

    def same(self, name: str, data: Data) -> np.ndarray:
        return nm017.same_matrix(len(data.fixture.articles), data.pairs, self.proba(name, data))


def frozen_rows(frozen: dict, names=None) -> dict[str, tuple[FrozenRow, HybridParams, float]]:
    return {n: (FrozenRow(n, frozen["rows"][n]["weights"]), HybridParams(**frozen["rows"][n]["params"]), frozen["rows"][n]["gate"])
            for n in names or frozen["rows"]}


# --- replay --------------------------------------------------------------------------------------------

class CountingHybrid(nm017.AspectGatedHybrid):
    """Records the article pairs whose probability the gate reads. Decisions are unchanged."""

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self.read: set[tuple[int, int]] = set()

    def check(self, a, b, cosine):
        failed = super().check(a, b, cosine)
        if failed in (None, "aspect"):
            self.read |= {(min(i, j), max(i, j)) for i in a.members for j in b.members}
        return failed


def replay(row: Row | FrozenRow, params: HybridParams, gate: float, name: str, d: Data) -> tuple[dict[str, str], set]:
    run = CountingHybrid(d.fixture.articles, d.general, params, row.same(name, d), gate)
    return run.run(), run.read


def pair_metrics(articles: list[dict], assignment: dict[str, str]) -> dict:
    """Pairwise precision, recall and F1, false merges and the gold events they join."""
    tp = fp = fn = 0
    joined = set()
    for a, b in combinations(articles, 2):
        together, same = assignment[a["id"]] == assignment[b["id"]], a["gold"] == b["gold"]
        tp += together and same
        fn += same and not together
        if together and not same:
            fp += 1
            joined.add("+".join(sorted((a["gold"], b["gold"]))))
    precision, recall = tp / max(1, tp + fp) if tp + fp else 1.0, tp / max(1, tp + fn)
    return {"precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
            "falseMergePairs": fp, "falseSplitPairs": fn, "eventsJoined": sorted(joined)}


def bootstrap(articles: list[dict], new: dict[str, str], old: dict[str, str], rounds: int = 2000) -> dict:
    """90% interval of new minus old, resampling gold events. Repeats of one event are not paired with each other."""
    keys = sorted({a["gold"] for a in articles})
    at = {k: n for n, k in enumerate(keys)}
    counts = {}
    for label, assignment in (("new", new), ("old", old)):
        together = np.zeros((len(keys), len(keys)))
        for a, b in combinations(articles, 2):
            if assignment[a["id"]] == assignment[b["id"]]:
                i, j = sorted((at[a["gold"]], at[b["gold"]]))
                together[i, j] += 1
        counts[label] = together
    sizes = np.array([sum(a["gold"] == k for a in articles) for k in keys])
    gold = sizes * (sizes - 1) / 2
    rng = np.random.default_rng(nm017.SEED)
    diffs = {"precision": [], "recall": [], "f1": []}
    for _ in range(rounds):
        w = np.bincount(rng.integers(0, len(keys), len(keys)), minlength=len(keys))
        value = {}
        for label, together in counts.items():
            tp = float((np.diag(together) * w).sum())
            fp = float((np.triu(together, 1) * np.outer(w, w)).sum())
            p, r = tp / (tp + fp) if tp + fp else 1.0, tp / float((gold * w).sum())
            value[label] = (p, r, 2 * p * r / (p + r) if p + r else 0.0)
        for k, metric in enumerate(diffs):
            diffs[metric].append(value["new"][k] - value["old"][k])
    return {m: [round(float(np.quantile(v, q)), 3) for q in (0.05, 0.95)] for m, v in diffs.items()}


def slices(d: Data) -> dict[str, list[dict]]:
    articles = d.fixture.articles
    return {"all": articles, "without side stories": [a for a in articles if "sideStory" not in a],
            "with a lead": [a for a in articles if a["excerpt"]], "headline only": [a for a in articles if not a["excerpt"]],
            "bridge attacks": [a for a in articles if a["gold"].startswith("kerch")]}


# --- runtime (needs models) ------------------------------------------------------------------------------

def runtime(args) -> None:
    """NM-019's own steps against the cross-encoder calls the gate asks for, on the fresh set."""
    frozen = require_frozen()
    names = [frozen["baseline"], frozen["candidate"]]
    rows = frozen_rows(frozen, names)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    began = time.perf_counter()
    fixture = load(("fresh",))["fresh"]
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    extracted = time.perf_counter()
    pairs, _, _ = nm017.pairs_and_labels(fixture)
    nm019.feature_table(fixture, vectors(fixture), pairs, extraction)
    featured = time.perf_counter()
    d = build("fresh", fixture, "heldout")
    out: dict = {"articles": len(fixture.articles), "windowPairs": len(pairs), "extractSeconds": round(extracted - began, 2),
                 "pairFeatureSeconds": round(featured - extracted, 2)}
    for name in names:
        started = time.perf_counter()
        _, read = replay(*rows[name], "fresh", d)
        entry = out[name] = {"replaySeconds": round(time.perf_counter() - started, 3), "pairsRead": len(read)}
        keys = [k for k, cols in CE_COLUMNS.items() if set(cols) <= set(rows[name][0].columns)]
        if keys and read:
            jobs = [(fixture.articles[i], fixture.articles[j]) for i, j in sorted(read)]
            _, entry["models"] = rerank(jobs, args.work_dir, "runtime", keys)
            entry["crossEncoderSeconds"] = round(sum(m["rerankSeconds"] for m in entry["models"].values()), 2)
            entry["peakRssMiB"] = max(m["rerankPeakRssMiB"] for m in entry["models"].values())
    (SCORES / "runtime.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=1))


# --- evaluate --------------------------------------------------------------------------------------------

def evaluate(args) -> None:
    frozen = require_frozen()
    rows = frozen_rows(frozen)
    held = {n: build(n, f, "heldout") for n, f in load(HELDOUT).items()}
    results: dict = {"candidate": frozen["candidate"], "baseline": frozen["baseline"], "rows": {}, "slices": {}, "pairs": {},
                     "fixtures": {n: {"articles": len(d.fixture.articles), "same": int((d.y == 2).sum())} for n, d in held.items()}}
    assigned = {}
    for name, (row, params, gate) in rows.items():
        results["rows"][name] = {}
        for n, d in held.items():
            assignment, read = replay(row, params, gate, n, d)
            check = event_score(d.fixture.raw, assignment)
            entry = pair_metrics(d.fixture.articles, assignment)
            assert entry["falseMergePairs"] == check["pairs"]["falseMerge"] and abs(entry["f1"] - check["f1"]) < 1e-3
            results["rows"][name][n] = entry | {"pairsRead": len(read)}
            assigned[name, n] = assignment
        fresh = held["fresh"]
        results["slices"][name] = {s: pair_metrics(a, assigned[name, "fresh"]) for s, a in slices(fresh).items()}
        predicted = row.proba("fresh", fresh).argmax(1)
        results["pairs"][name] = nm017.pair_report(fresh.y, predicted, fresh.hard)
    base = frozen["baseline"]
    results["difference"] = {name: {n: bootstrap(held[n].fixture.articles, assigned[name, n], assigned[base, n]) for n in held}
                             for name in rows if name != base}
    fresh = held["fresh"]
    results["context"] = {
        "production matcher, 0.82": pair_metrics(fresh.fixture.articles, run_persistent(fresh.fixture.articles, fresh.general, 0.82)),
        "NM-013 hybrid, no gate": pair_metrics(fresh.fixture.articles, HybridClusterer(
            fresh.fixture.articles, fresh.general, nm017.nm013_hybrid_params(MODEL)).run())}
    results["missed"] = {name: missed(fresh, assigned[name, "fresh"], *rows[name]) for name in (base, frozen["candidate"])}
    results["groups"] = {name: groups(held["fresh"], assigned[name, "fresh"]) for name in (base, frozen["candidate"])}
    timing = SCORES / "runtime.json"
    results["runtime"] = json.loads(timing.read_text(encoding="utf-8")) if timing.exists() else None
    (DIR / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    text = to_markdown(results, frozen)
    (DIR / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


def missed(d: Data, assignment: dict[str, str], row: FrozenRow, params: HybridParams, gate: float) -> dict[str, int]:
    """Why same-event pairs stayed apart, judged pair by pair."""
    articles, same = d.fixture.articles, row.same("fresh", d)
    out = {"splitPairs": 0, "belowMergeFloor": 0, "classifierBelowGate": 0, "neither": 0}
    for i, j in combinations(range(len(articles)), 2):
        if articles[i]["gold"] != articles[j]["gold"] or assignment[articles[i]["id"]] == assignment[articles[j]["id"]]:
            continue
        out["splitPairs"] += 1
        low = d.general[i] @ d.general[j] < params.merge_floor
        out["belowMergeFloor" if low else "classifierBelowGate" if same[i, j] < gate else "neither"] += 1
    return out


def groups(d: Data, assignment: dict[str, str]) -> dict[str, list[int]]:
    """Gold event -> sizes of the predicted events its reports ended up in."""
    out: dict[str, dict[str, int]] = {}
    for a in d.fixture.articles:
        parts = out.setdefault(a["gold"], {})
        parts[assignment[a["id"]]] = parts.get(assignment[a["id"]], 0) + 1
    return {k: sorted(v.values(), reverse=True) for k, v in out.items()}


SET_TITLES = {"fresh": "Fresh news", "nm-011": "NM-011", "nm017-holdout": "NM-017", "nm018-holdout": "NM-018",
              "nm019-holdout": "NM-019", "real": "NM-020 real"}


def _table(head: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def to_markdown(r: dict, frozen: dict) -> str:
    base, best = r["baseline"], r["candidate"]

    def mark(n: str) -> str:
        shown = n.replace(" | ", ", ")          # a bar would end the table cell
        return f"**{shown}**" if n == best else f"{shown} (NM-019 alone)" if n == base else shown

    prf = lambda e: [f"{e['precision']:.2f}", f"{e['recall']:.2f}", f"{e['f1']:.2f}", e["falseMergePairs"]]  # noqa: E731
    lines = ["# NM-021 results", "", "Generated by `python -m embedding_service.experiments.nm021 evaluate`. Rows are named by training pool, then cross-encoder. "
             "The candidate, in bold, and every gate were frozen on tuning data. Reading: FINDINGS.md.", "", "## Fresh news", ""]
    rows = []
    for n, e in r["rows"].items():
        d = r["difference"].get(n, {}).get("fresh")
        rows.append([mark(n), *prf(e["fresh"]), len(e["fresh"]["eventsJoined"]), e["fresh"]["falseSplitPairs"],
                     f"[{d['f1'][0]:+.2f}, {d['f1'][1]:+.2f}]" if d else "", e["fresh"]["pairsRead"]])
    f = r["fixtures"]["fresh"]
    lines += [f"{f['articles']} reports, {f['same']} same-event pairs.", ""]
    lines += _table(["Method", "Precision", "Recall", "F1", "False merge pairs", "Event pairs joined", "Split pairs", "F1 minus NM-019, 90%", "Pairs read by gate"], rows)
    lines += ["For context, not tuned or chosen here:", ""] + _table(["Method", "Precision", "Recall", "F1", "False merge pairs", "Event pairs joined"], [
        [n, *prf(e), len(e["eventsJoined"])] for n, e in r["context"].items()])
    lines += ["### Slices", ""] + _table(["Slice", "Method", "Precision", "Recall", "F1", "False merge pairs"],
                                       [[s, mark(n), *prf(r["slices"][n][s])] for s in r["slices"][base] for n in (base, best)])
    lines += ["### How each event was split", ""] + _table(["Event", "NM-019 alone", "Candidate"], [
        [k, " + ".join(map(str, v)), " + ".join(map(str, r["groups"][best][k]))] for k, v in r["groups"][base].items()])
    lines += ["### Same-event pairs left apart", ""] + _table(["Method", "Pairs", "Cosine below the merge floor", "Classifier below the gate", "Neither"], [
        [mark(n), *m.values()] for n, m in r["missed"].items()])
    lines += ["### Classifier alone, every pair in the window", ""] + _table(
        ["Method", "Same precision", "Same recall", "Same F1", "Macro F1"],
        [[mark(n), *(f"{p['same'][k]:.2f}" for k in ("precision", "recall", "f1")), f"{p['macroF1']:.2f}"] for n, p in r["pairs"].items()])
    lines += ["## Regression sets", "", "F1, then false merge pairs.", ""] + _table(["Method", *(SET_TITLES[n] for n in REGRESSION)], [
        [mark(n), *(f"{e[s]['f1']:.2f}, {e[s]['falseMergePairs']}" for s in REGRESSION)] for n, e in r["rows"].items()])
    lines += ["## Tuning", "", "Mean over NM-017 tuning, NM-013, NM-018 dev and NM-019 tuning. Trained sets are out of fold.", ""] + _table(
        ["Method", "Mean F1", "False merge pairs", "Gate", "Hybrid"],
        [[mark(n), f"{e['meanF1']:.3f}", e["falseMergePairs"], e["gate"], e["label"]] for n, e in frozen["rows"].items()])
    t = r["runtime"]
    if t:
        c = t[best]
        per = c.get("crossEncoderSeconds", 0) / t["articles"]
        lines += ["## Runtime", "", f"CPU runner, {t['articles']} fresh reports. Embedding is shared by both and not counted.", ""] + _table(
            ["Step", "Seconds", "Per report"],
            [["NM-019: evidence extraction", t["extractSeconds"], f"{1000 * t['extractSeconds'] / t['articles']:.0f} ms"],
             [f"NM-019: features for all {t['windowPairs']} pairs, every variant", t["pairFeatureSeconds"], f"{1000 * t['pairFeatureSeconds'] / t['articles']:.0f} ms"],
             ["NM-019: replay", t[base]["replaySeconds"], f"{1000 * t[base]['replaySeconds'] / t['articles']:.0f} ms"],
             ["Candidate: replay", c["replaySeconds"], f"{1000 * c['replaySeconds'] / t['articles']:.0f} ms"],
             [f"Candidate: cross-encoder on the {c['pairsRead']} pairs the gate reads", c.get("crossEncoderSeconds", 0), f"{1000 * per:.0f} ms"]])
        lines += _table(["Cross-encoder", "Text pairs", "Pairs per second", "Load s", "Peak MiB", "20 long pairs, 1 thread"], [
            [k, m["pairs"], m["pairsPerSecond"], m["loadSeconds"], m["rerankPeakRssMiB"], f"{m['singleThreadMsPer20Pairs']:.0f} ms"]
            for k, m in c.get("models", {}).items()])
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("score", "runtime"):
        p = sub.add_parser(name)
        p.add_argument("--work-dir", type=Path, default=Path("/tmp/nm021"))
        if name == "score":
            p.add_argument("--heldout", action="store_true")
    sub.add_parser("freeze").add_argument("--jobs", type=int, default=4)
    sub.add_parser("evaluate")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    {"score": score, "freeze": freeze, "runtime": runtime, "evaluate": evaluate}[args.command](args)


if __name__ == "__main__":
    main()
