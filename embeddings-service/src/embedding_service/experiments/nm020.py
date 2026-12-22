"""NM-020: second-pass event matching with cross-encoder reranking.

  score     Needs model downloads (CPU workflow). Embeds the real-news set and a sample of HLGD
            headlines with Jina v3, runs the cross-encoders on every pair at or above the 0.78
            candidate floor, and measures time and memory. Writes numbers only: no HLGD text.
            Without --heldout it reads tuning data only.
  evaluate  Fits on tuning data, compares production, NM-017 to NM-019 and the second pass, runs
            the ablations and writes the report. Needs only the committed scores.

See benchmarks/nm-020/README.md. Nothing here changes the production worker.
"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import score as event_score
from embedding_service.experiments import nm017, nm018, nm019, secondpass
from embedding_service.experiments.methods import run_persistent
from embedding_service.experiments.secondpass import CROSS_ENCODERS, FLOOR, PARTS, part_text

ROOT = nm017.ROOT
DIR = ROOT / "benchmarks" / "nm-020"
SCORES = DIR / "scores"
MODEL = "jina-v3"            # the production model, whose cosine range the matcher's constants assume
TUNING = ("nm017-tuning", "nm-013", "nm018-dev", "nm019-tuning")
BENCHMARKS = ("nm-011", "nm017-holdout", "nm018-holdout", "nm019-holdout")
HLGD_REPO = "philippelaban/hlgd"
HLGD_SAMPLE = {"train": 3000, "validation": 1500, "test": None}      # None: every pair
logger = logging.getLogger("nm020")


# --- data -----------------------------------------------------------------------------------------

def load(names) -> dict[str, nm017.Fixture]:
    out = {}
    for name in names:
        if name == "real":
            nm017.FIXTURES.setdefault("real", DIR / "real.json")
            out[name] = nm017.load(name)
        elif name in nm019.NEW_FIXTURES:
            out[name] = nm019.load_new(name)
        else:
            out.update(nm018.load_all((name,)))
    return out


def vectors(fixture: nm017.Fixture) -> dict[str, np.ndarray]:
    if fixture.name == "real":
        return nm017.vectors_for(fixture, MODEL, SCORES)
    return nm019.vectors(fixture, MODEL, nm019.VECTORS_DIR)


def candidate_pairs(fixture: nm017.Fixture, general: np.ndarray):
    """Article pairs inside the 14-day window at or above the candidate floor, with labels."""
    pairs, y, hard = nm017.pairs_and_labels(fixture)
    keep = np.array([general[i] @ general[j] >= FLOOR for i, j in pairs])
    return pairs[keep], y[keep], hard[keep]


def hlgd_split(split: str) -> list[dict]:
    """Headline pairs with a human same-event label, from Hugging Face's parquet export."""
    import pyarrow.parquet as pq
    from huggingface_hub import hf_hub_download, list_repo_files

    revision = "refs/convert/parquet"
    files = [f for f in list_repo_files(HLGD_REPO, repo_type="dataset", revision=revision)
             if f.endswith(".parquet") and f"/{split}/" in f"/{f}"]
    if not files:
        raise RuntimeError(f"No parquet files for HLGD {split}")
    rows = []
    for f in sorted(files):
        rows += pq.read_table(hf_hub_download(HLGD_REPO, f, repo_type="dataset", revision=revision)).to_pylist()
    size = HLGD_SAMPLE[split]
    index = np.arange(len(rows))
    if size and size < len(rows):
        index = np.sort(np.random.default_rng(nm017.SEED).choice(len(rows), size, replace=False))
    return [{**rows[k], "row": int(k)} for k in index]


# --- score (needs models) ---------------------------------------------------------------------------

def rerank_job(args) -> None:
    """One cross-encoder in its own process, so its memory is its own. Reads and writes files."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    from embedding_service.experiments.resources import measured

    spec = CROSS_ENCODERS[args.model]
    texts = json.loads(Path(args.texts).read_text(encoding="utf-8"))
    run: dict = {"model": spec.hf_name, "threads": torch.get_num_threads(), "pairs": len(texts)}
    with measured(run, "load"):
        tokenizer = AutoTokenizer.from_pretrained(spec.hf_name)
        model = AutoModelForSequenceClassification.from_pretrained(spec.hf_name).eval()
    run["commit"] = getattr(model.config, "_commit_hash", None)
    run["parameters"] = int(sum(p.numel() for p in model.parameters()))
    names = {str(v).lower(): int(k) for k, v in model.config.id2label.items()}
    columns = [names[o] for o in spec.outputs] if spec.key == "nli" else [0]

    def predict(batch):
        enc = tokenizer([a for a, _ in batch], [b for _, b in batch], padding=True, truncation=True, max_length=256,
                        return_tensors="pt")
        with torch.inference_mode():
            return model(**enc).logits.float().numpy()[:, columns]

    order = sorted(range(len(texts)), key=lambda k: len(texts[k][0]) + len(texts[k][1]))
    out = np.zeros((len(texts), len(columns)), dtype=np.float32)
    with measured(run, "rerank"):
        for start in range(0, len(order), 32):
            chunk = order[start:start + 32]
            out[chunk] = predict([texts[k] for k in chunk])
    run["pairsPerSecond"] = round(len(texts) / run["rerankSeconds"], 1)
    # Latency for one article with ten candidates, headline and lead, both orders, single thread.
    torch.set_num_threads(1)
    longest = [texts[k] for k in order[-200:]]
    times = []
    for start in range(0, 200, 20):
        began = time.perf_counter()
        predict(longest[start:start + 20])
        times.append(time.perf_counter() - began)
    run["singleThreadMsPer20Pairs"] = round(1000 * float(np.median(times)), 1)
    np.save(args.out, out)
    Path(args.out).with_suffix(".json").write_text(json.dumps(run), encoding="utf-8")


def rerank(jobs: list[tuple[dict, dict]], work: Path, tag: str) -> tuple[np.ndarray, dict]:
    """Scores both orders of every article pair for each part and averages them."""
    texts = [t for a, b in jobs for part in PARTS
             for t in ((part_text(a, part), part_text(b, part)), (part_text(b, part), part_text(a, part)))]
    unique = sorted(set(texts))
    at = {t: k for k, t in enumerate(unique)}
    path = work / f"{tag}-texts.json"
    path.write_text(json.dumps(unique), encoding="utf-8")
    columns, runs = [], {}
    for key, spec in CROSS_ENCODERS.items():
        out = work / f"{tag}-{key}.npy"
        subprocess.run([sys.executable, "-m", "embedding_service.experiments.nm020", "rerank-job", "--model", key,
                        "--texts", str(path), "--out", str(out)], check=True)
        raw = np.load(out)[[at[t] for t in texts]].reshape(len(jobs), len(PARTS), 2, len(spec.outputs)).mean(axis=2)
        columns.append(raw.reshape(len(jobs), -1))
        runs[key] = json.loads(out.with_suffix(".json").read_text(encoding="utf-8"))
    return np.hstack(columns), runs


def embed_kinds(encoder, fixture: nm017.Fixture) -> dict[str, np.ndarray]:
    from embedding_service.experiments.embedders import encode_all
    return {kind: encode_all(encoder, batch, 16, "cpu")[0] for kind, batch in nm017.texts(fixture).items()}


def score(args) -> None:
    from embedding_service.experiments.embedders import load_encoder
    from embedding_service.experiments.resources import measured

    SCORES.mkdir(parents=True, exist_ok=True)
    work = Path(args.work_dir)
    work.mkdir(parents=True, exist_ok=True)
    phase = "heldout" if args.heldout else "tuning"
    run: dict = {"phase": phase}
    with measured(run, "embedderLoad"):
        encoder = load_encoder(MODEL, "cpu", False, 512)
    names = (*BENCHMARKS, "real") if args.heldout else TUNING
    fixtures = load(names)
    if args.heldout:
        vec = embed_kinds(encoder, fixtures["real"])
        np.savez_compressed(SCORES / f"real-{MODEL}.npz", **{
            f"{kind}|{a['id']}": v.astype(np.float16) for kind, m in vec.items()
            for a, v in zip(fixtures["real"].articles, m, strict=True)})
    jobs, spans = [], {}
    for name, f in fixtures.items():
        pairs, _, _ = candidate_pairs(f, vectors(f)["general"])
        spans[name] = (len(jobs), pairs)
        jobs += [(f.articles[i], f.articles[j]) for i, j in pairs]

    hlgd = {}
    for split in (("test",) if args.heldout else ("train", "validation")):
        rows = hlgd_split(split)
        article = {}
        for r in rows:
            for side in "ab":
                key = (r[f"headline_{side}"], r[f"date_{side}"])
                article.setdefault(key, {"id": f"h{len(article)}", "title": key[0], "excerpt": "", "source": "hlgd",
                                         "publishedAt": f"{str(key[1])[:10]}T12:00:00Z", "gold": str(len(article))})
        articles = list(article.values())
        position = {k: n for n, k in enumerate(article)}
        f = nm017.Fixture(f"hlgd-{split}", {"events": []}, articles, [nm017.aspect_lib.extract(a) for a in articles],
                          None, ["x"] * len(articles))
        with measured(run, f"embedHlgd-{split}"):
            vec = embed_kinds(encoder, f)
        run[f"hlgd-{split}-texts"] = 3 * len(articles)
        pairs = np.array([[position[(r[f"headline_{s}"], r[f"date_{s}"])] for s in "ab"] for r in rows])
        y = np.array([2 if int(r["label"]) == 1 else 0 for r in rows])
        timeline = np.array([int(r["timeline_id"]) for r in rows])
        cos = np.einsum("ij,ij->i", vec["general"][pairs[:, 0]], vec["general"][pairs[:, 1]])
        keep = cos >= FLOOR
        run[f"hlgd-{split}"] = {"pairs": len(rows), "same": int((y == 2).sum()), "atFloor": int(keep.sum()),
                                "sameAtFloor": int((keep & (y == 2)).sum())}
        table = nm019.feature_table(f, vec, pairs[keep], nm018.extract(f, nm018.NM018_VARIANT))
        table |= pair_table(f, cos[keep], pairs[keep], table)
        hlgd[split] = (table, y[keep], timeline[keep], len(jobs))
        jobs += [(articles[i], articles[j]) for i, j in pairs[keep]]

    columns, run["rerankers"] = rerank(jobs, work, phase)
    names_ = secondpass.rerank_columns()
    saved = {}
    for name, (start, pairs) in spans.items():
        saved[f"{name}|pairs"] = pairs.astype(np.int16)
        saved[f"{name}|scores"] = columns[start:start + len(pairs)].astype(np.float32)
    np.savez_compressed(SCORES / f"rerank-{phase}.npz", columns=np.array(names_), **saved)
    for split, (table, y, timeline, start) in hlgd.items():
        table |= {c: columns[start:start + len(y), k] for k, c in enumerate(names_)}
        np.savez_compressed(SCORES / f"hlgd-{split}.npz", y=y.astype(np.int8), timeline=timeline.astype(np.int16),
                            **{c: np.asarray(table[c], dtype=np.float32) for c in used_columns()})
    (SCORES / f"run-{phase}.json").write_text(json.dumps(run, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(run, indent=1))


# --- features ---------------------------------------------------------------------------------------

def pair_table(fixture: nm017.Fixture, cosines: np.ndarray, pairs: np.ndarray, table: dict) -> dict:
    signals = [secondpass.matcher_signals(fixture.articles[i], fixture.articles[j], float(c))
               for (i, j), c in zip(pairs, cosines)]
    out = {name: np.array([s[name] for s in signals]) for name in ("lex_title", "ent_title", "hours", "score", "first_pass")}
    quantity = [x.quantities.get("magnitude", set()) for x in fixture.aspects]
    vetoes = secondpass.contradictions(table, [(quantity[i], quantity[j]) for i, j in pairs])
    return out | {f"veto_{k}": v.astype(float) for k, v in vetoes.items()}


CE_TITLE = [c for c in secondpass.rerank_columns() if "_title_" in c]
CE_LEAD = [c for c in secondpass.rerank_columns() if "_lead_" in c]
CE_FULL = [c for c in secondpass.rerank_columns() if "_full_" in c]
GROUPS: dict[str, list[str]] = {
    "cosine": ["cos_general"],
    "headline words": ["lex_title", "ent_title", "entity_overlap", "word_overlap"],
    "cross-encoder": CE_TITLE + CE_LEAD + CE_FULL,
    "actor and target": ["agent_match18", "target_match18", "role_swap18", "r_participants", "r_named_conflict"],
    "action": ["action_match", "cos_action"],
    "time": ["same_day18@aligned", "log_day_gap18@aligned", "log_hours_apart18@aligned", "cross_reference18"],
    "place": ["country_match", "place_match"],
    "quantities": ["quantity_shared", "quantity_conflict"],
}
PRIOR = {"NM-017 classifier": "NM-017 all aspects", "NM-018 classifier": "NM-018 all aspects",
         "NM-019 classifier": nm019.CANDIDATE}


def used_columns() -> list[str]:
    prior = [c for config in nm019.pair_configs() if config.name in PRIOR.values() for c in config.columns]
    mine = [c for cols in GROUPS.values() for c in cols]
    return sorted({*prior, *mine, "hours", "score", "first_pass", *(f"veto_{v}" for v in secondpass.VETOES)})


# --- tables ------------------------------------------------------------------------------------------

@dataclass
class Table:
    """Candidate pairs of one set: feature columns, labels and, except for HLGD, the articles."""
    name: str
    columns: dict[str, np.ndarray]
    y: np.ndarray                            # 2 same, 1 related, 0 unrelated
    hard: np.ndarray
    same_total: int                          # same pairs in the window, below the floor included
    pairs: np.ndarray | None = None
    fixture: nm017.Fixture | None = None
    general: np.ndarray | None = None
    full: dict | None = None                 # prior-classifier columns for every pair in the window
    full_pairs: np.ndarray | None = None
    block: np.ndarray | None = None          # resampling block per pair: HLGD timeline or event families

    @property
    def same(self) -> np.ndarray:
        return self.y == 2

    @property
    def first(self) -> np.ndarray:
        return self.columns["first_pass"] > 0

    def blocked(self, use_veto: bool, max_gap: float) -> np.ndarray:
        """Pairs the second pass may not join: a contradiction, or published further apart than max_gap hours."""
        late = self.columns["hours"] > max_gap
        return late | np.any([self.columns[f"veto_{v}"] > 0 for v in secondpass.VETOES], axis=0) if use_veto else late

    def x(self, names: list[str]) -> np.ndarray:
        return np.column_stack([self.columns[c] for c in names])


def fixture_table(name: str, fixture: nm017.Fixture, phase: str) -> Table:
    vec = vectors(fixture)
    general = vec["general"]
    all_pairs, all_y, _ = nm017.pairs_and_labels(fixture)
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    full = nm019.feature_table(fixture, vec, all_pairs, extraction)
    pairs, y, hard = candidate_pairs(fixture, general)
    at = {tuple(p): k for k, p in enumerate(all_pairs)}
    rows = np.array([at[tuple(p)] for p in pairs])
    table = {k: v[rows] for k, v in full.items()}
    table |= pair_table(fixture, table["cos_general"], pairs, table)
    stored = np.load(SCORES / f"rerank-{phase}.npz")
    if not np.array_equal(stored[f"{name}|pairs"], pairs):
        raise ValueError(f"Stored rerank pairs for {name} do not match the fixture; run score again")
    table |= {str(c): stored[f"{name}|scores"][:, k] for k, c in enumerate(stored["columns"])}
    family = fixture.family
    blocks = {b: k for k, b in enumerate(sorted({tuple(sorted((family[i], family[j]))) for i, j in pairs}))}
    block = np.array([blocks[tuple(sorted((family[i], family[j])))] for i, j in pairs])
    return Table(name, table, y, hard, int((all_y == 2).sum()), pairs, fixture, general, full, all_pairs, block)


def hlgd_table(split: str) -> Table:
    stored = np.load(SCORES / f"hlgd-{split}.npz")
    y = stored["y"].astype(int)
    run = json.loads((SCORES / f"run-{'heldout' if split == 'test' else 'tuning'}.json").read_text(encoding="utf-8"))
    columns = {c: stored[c].astype(float) for c in stored.files if c not in {"y", "timeline"}}
    return Table(f"hlgd-{split}", columns, y, np.zeros(len(y), dtype=bool), run[f"hlgd-{split}"]["same"],
                 block=stored["timeline"].astype(int))


# --- fitting ------------------------------------------------------------------------------------------

TARGET_PRECISION = 0.95
GAPS = (24.0, 48.0, secondpass.WINDOW_HOURS)      # publication gap limits the tuning may choose from


def fit(tables: list[Table], names: list[str], c: float):
    """Logistic regression on candidate pairs the first pass rejects. Every set weighs the same,
    and inside a set the same and not-same classes weigh the same."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    x, y, w = [], [], []
    for t in tables:
        keep = ~t.first
        same = t.same[keep]
        weight = np.where(same, 0.5 / max(1, same.sum()), 0.5 / max(1, (~same).sum()))
        x.append(t.x(names)[keep])
        y.append(same)
        w.append(weight)
    x, y, w = np.vstack(x), np.concatenate(y), np.concatenate(w)
    scaler = StandardScaler().fit(x, sample_weight=w)
    model = LogisticRegression(C=c, max_iter=5000).fit(scaler.transform(x), y, sample_weight=w * len(y) / w.sum())
    return scaler, model


def probability(fitted, x: np.ndarray) -> np.ndarray:
    scaler, model = fitted
    return model.predict_proba(scaler.transform(x))[:, 1]


@dataclass
class Fitted:
    names: list[str]
    model: tuple
    threshold: float
    max_gap: float
    use_veto: bool
    held: dict[str, np.ndarray]              # leave-one-set-out probabilities on the tuning sets
    tuning: dict

    def p(self, t: Table) -> np.ndarray:
        return self.held[t.name] if t.name in self.held else probability(self.model, t.x(self.names))

    def blocked(self, t: Table) -> np.ndarray:
        return t.blocked(self.use_veto, self.max_gap)

    def hits(self, t: Table) -> np.ndarray:
        return (self.p(t) >= self.threshold) & ~self.blocked(t) & ~t.first


def tune(tables: list[Table], names: list[str], use_veto: bool = True, gaps: tuple = GAPS) -> Fitted:
    """Chooses C, the publication gap limit and the threshold on leave-one-set-out probabilities,
    then refits on every set. Among settings that meet both precision floors it takes the one that
    recovers most rejected same pairs on the fixture sets:
      fixtures  pairs added by the second pass are at least 95% right, all sets pooled
      HLGD      pairs added are at least as often right as those production itself accepts there
    """
    wild = [t.name.startswith("hlgd") for t in tables]
    reference = [(int((t.first & t.same).sum()), int(t.first.sum())) for t, w in zip(tables, wild) if w]
    floor = sum(a for a, _ in reference) / sum(b for _, b in reference)
    total = sum(int((~t.first & t.same).sum()) for t, w in zip(tables, wild) if not w)
    best = None
    for c in (0.03, 0.1, 0.3):
        held = {t.name: probability(fit([o for o in tables if o is not t], names, c), t.x(names)) for t in tables}
        for gap in gaps:
            free = [~t.first & ~t.blocked(use_veto, gap) for t in tables]
            for threshold in np.round(np.arange(0.30, 0.996, 0.01), 2):
                counts = np.zeros((2, 2), dtype=int)          # fixtures, HLGD by right, wrong
                for t, w, ok in zip(tables, wild, free):
                    hit = ok & (held[t.name] >= threshold)
                    counts[int(w)] += [int((hit & t.same).sum()), int((hit & ~t.same).sum())]
                right, wrong = counts[:, 0], counts[:, 1]
                share = right / np.maximum(1, right + wrong)
                if not right.all() or share[0] < TARGET_PRECISION or share[1] < floor:
                    continue
                if best is None or right[0] > best[0]:
                    best = (int(right[0]), c, float(gap), float(threshold), held,
                            {"fixtures": counts[0].tolist(), "hlgd": counts[1].tolist()})
    if best is None:      # nothing meets the floors: the second pass stays silent
        held = {t.name: np.zeros(len(t.y)) for t in tables}
        return Fitted(names, fit(tables, names, 0.03), 1.01, 0.0, use_veto, held,
                      {"C": None, "threshold": None, "maxGapHours": None, "fixtures": [0, 0], "hlgd": [0, 0], "rejectedSame": total})
    _, c, gap, threshold, held, counts = best
    return Fitted(names, fit(tables, names, c), threshold, gap, use_veto, held,
                  {"C": c, "threshold": threshold, "maxGapHours": gap, **counts, "rejectedSame": total,
                   "hlgdPrecisionFloor": round(floor, 3)})


# --- scoring ---------------------------------------------------------------------------------------------

def prf(t: Table, predicted: np.ndarray) -> dict:
    tp, fp = int((predicted & t.same).sum()), int((predicted & ~t.same).sum())
    return {"tp": tp, "falseMerges": fp, "same": t.same_total, "precision": round(tp / max(1, tp + fp), 4),
            "recall": round(tp / max(1, t.same_total), 4), "hardFalseMerges": int((predicted & t.hard).sum())}


def pair_result(t: Table, second: np.ndarray) -> dict:
    """The pair as the private evaluation judges it: one article against an event holding the other."""
    second = second & ~t.first
    out = prf(t, t.first | second)
    out["recovered"], out["added"] = int((second & t.same).sum()), int((second & ~t.same).sum())
    out["rejectedSame"] = int((~t.first & t.same).sum())
    return out


def interval(t: Table, second: np.ndarray, rounds: int = 1000) -> dict:
    """90% block bootstrap (event families or HLGD timelines) of the pair recall gain and precision."""
    second = second & ~t.first
    index = [np.flatnonzero(t.block == b) for b in np.unique(t.block)]
    rng = np.random.default_rng(nm017.SEED)
    gains, precisions = [], []
    for _ in range(rounds):
        s = np.concatenate([index[k] for k in rng.integers(0, len(index), len(index))])
        same, hit, first = t.same[s], second[s], t.first[s]
        if same.any():
            gains.append((hit & same).sum() / same.sum())
        if (hit | first).any():
            precisions.append(((hit | first) & same).sum() / (hit | first).sum())
    q = lambda v: [round(float(np.quantile(v, 0.05)), 3), round(float(np.quantile(v, 0.95)), 3)]  # noqa: E731
    return {"recallGain90": q(gains), "precision90": q(precisions), "blocks": len(index)}


def matrix(t: Table, values: np.ndarray, pairs: np.ndarray | None = None) -> np.ndarray:
    pairs = t.pairs if pairs is None else pairs
    out = np.zeros((len(t.fixture.articles),) * 2, dtype=values.dtype)
    out[pairs[:, 0], pairs[:, 1]] = values
    out[pairs[:, 1], pairs[:, 0]] = values
    return out


def replay_result(t: Table, assignment: dict[str, str], replay: secondpass.SecondPassReplay | None = None) -> dict:
    report = event_score(t.fixture.raw, assignment)
    out = {"precision": report["precision"], "recall": report["recall"], "f1": report["f1"],
           "falseMergePairs": report["pairs"]["falseMerge"], "falseSplitPairs": report["pairs"]["falseSplit"],
           "mergedEvents": sorted("+".join(m["goldEvents"]) for m in report["falseMerges"])}
    if replay is not None:
        out["attaches"], out["comparisons"] = len(replay.second), replay.comparisons
    return out


def replay(t: Table, p: np.ndarray, threshold: float, blocked: np.ndarray, mode: str = "nearest") -> dict:
    run = secondpass.SecondPassReplay(t.fixture.articles, t.general, matrix(t, p), threshold, matrix(t, blocked), mode)
    return replay_result(t, run.run(), run)


def production(t: Table, threshold: float = 0.82) -> dict:
    return replay_result(t, run_persistent(t.fixture.articles, t.general, threshold))


# --- why similar articles are rejected ----------------------------------------------------------------------

def diagnose(t: Table) -> dict:
    """Same-event pairs at or above the floor that the first pass rejects, and what they lacked."""
    c = t.columns
    miss = t.same & ~t.first
    cosine, lexical, entities = c["cos_general"], c["lex_title"], c["ent_title"]
    clock = np.exp(-c["hours"] / 72)
    base = 0.82 * cosine + 0.03 * clock
    corroborated = (lexical >= 0.10) | (entities >= 0.12) | (cosine >= 0.94)
    band = miss & (cosine >= 0.88) & (cosine <= 0.935)
    q = lambda v: [round(float(x), 3) for x in np.quantile(v, [0.1, 0.5, 0.9])] if len(v) else []  # noqa: E731
    out = {"samePairsAtFloor": int(t.same.sum()), "belowFloor": t.same_total - int(t.same.sum()), "missed": int(miss.sum()),
           "missedCosine": q(cosine[miss]), "missedInBand088to0935": int(band.sum()),
           "headlineTermNeeded": q((0.82 - base)[miss]),
           "headlineTermPresent": q((0.08 * lexical + 0.07 * entities)[miss]),
           "noCorroboration": int((miss & ~corroborated).sum()), "scoreTooLow": int((miss & corroborated).sum()),
           "missedWithinADay": int((miss & (c["hours"] < 24)).sum()),
           "lookAlikeCosine": q(cosine[~t.same & t.hard]) if t.hard.any() else q(cosine[~t.same])}
    if t.fixture is not None:
        out["centroid"] = centroid_check(t)
    return out


def centroid_check(t: Table) -> dict:
    """When production rejects an article whose event it has already opened: nearest article against
    centroid cosine, and headline overlap with the nearest article against the event's word union."""
    from embedding_service.events.event_matcher import jaccard, normalize, title_tokens
    articles = t.fixture.articles
    assignment = run_persistent(articles, t.general)
    seen: dict[str, list[int]] = {}
    rows = []
    order = sorted(range(len(articles)), key=lambda i: (nm017.aspect_lib.parse_timestamp(articles[i]["publishedAt"]), articles[i]["id"]))
    for i in order:
        event = assignment[articles[i]["id"]]
        for members in seen.values():
            if event in seen or not all(articles[m]["gold"] == articles[i]["gold"] for m in members):
                continue
            centroid = normalize(np.mean(t.general[members], axis=0))
            near = members[int(np.argmax(t.general[members] @ t.general[i]))]
            words = title_tokens(articles[i]["title"])
            rows.append((len(members), float(t.general[i] @ t.general[near]), float(t.general[i] @ centroid),
                         jaccard(words, title_tokens(articles[near]["title"])),
                         jaccard(words, set().union(*(title_tokens(articles[m]["title"]) for m in members)))))
        seen.setdefault(event, []).append(i)
    several = [r for r in rows if r[0] > 1]
    mean = lambda k: round(float(np.mean([r[k] for r in several])), 3) if several else None  # noqa: E731
    return {"rejectedByOwnEvent": len(rows), "eventHadSeveralArticles": len(several), "nearestCosine": mean(1),
            "centroidCosine": mean(2), "headlineOverlapNearest": mean(3), "headlineOverlapEvent": mean(4)}


# --- earlier methods -------------------------------------------------------------------------------------------

def prior_models(tuning: Table) -> dict:
    """NM-017, NM-018 and NM-019 pair classifiers, fitted as in those tasks: on every pair of the
    NM-017 tuning set, three classes, C by family cross-validation."""
    fold = nm017.group_folds(tuning.fixture, tuning.full_pairs)
    _, y, _ = nm017.pairs_and_labels(tuning.fixture)
    out = {}
    for label, name in PRIOR.items():
        config = next(c for c in nm019.pair_configs() if c.name == name)
        x = np.column_stack([tuning.full[c] for c in config.columns])
        clf, c, _ = nm017.fit(x, y, fold)
        out[label] = (config, clf, nm017.out_of_fold(x, y, fold, c))
    return out


def prior_same(prior, t: Table) -> np.ndarray:
    config, clf, _ = prior
    return nm017.predict(clf, np.column_stack([t.columns[c] for c in config.columns])).argmax(1) == 2


def prior_gated(prior: dict, tables: dict[str, Table]) -> dict:
    """The aspect-gated hybrid of NM-017 to NM-019 on the sets given, with gate and merge floor
    tuned as in those tasks (NM-017 tuning set out of fold, and NM-013)."""
    base = nm017.nm013_hybrid_params(MODEL)
    out = {"NM-013 hybrid, no gate": {n: _gated(t, base, None, 0.0) for n, t in tables.items() if n not in TUNING}}
    for label, (config, clf, oof) in prior.items():
        same = {}
        for n, t in tables.items():
            proba = oof if n == "nm017-tuning" else nm017.predict(clf, np.column_stack([t.full[c] for c in config.columns]))
            same[n] = nm017.same_matrix(len(t.fixture.articles), t.full_pairs, proba)
        best = None
        for params, gate in nm017.gate_grid(tables["nm017-tuning"].general, base):
            if gate <= 0:
                continue
            runs = [_gated(tables[n], params, same[n], gate) for n in ("nm017-tuning", "nm-013")]
            objective = (np.mean([r["f1"] for r in runs]), -sum(r["falseMergePairs"] for r in runs))
            if best is None or objective > best[0]:
                best = (objective, params, gate)
        out[label.replace("classifier", "gated hybrid")] = {
            n: _gated(t, best[1], same[n], best[2]) for n, t in tables.items() if n not in TUNING}
    return out


def _gated(t: Table, params, same, gate) -> dict:
    r = nm017.cluster(t.fixture, t.general, params, same, gate)
    return {k: r[k] for k in ("precision", "recall", "f1", "falseMergePairs", "falseSplitPairs", "mergedEvents")}


# --- evaluate -----------------------------------------------------------------------------------------------------

ALL = [c for cols in GROUPS.values() for c in cols]


def without(*groups: str) -> list[str]:
    return [c for g, cols in GROUPS.items() if g not in groups for c in cols]


def variants() -> dict[str, tuple[list[str], bool, str, tuple]]:
    """name -> columns, vetoes on, comparison mode, gap limits allowed. Each is tuned on its own."""
    ce = GROUPS["cross-encoder"]
    rest = without("cross-encoder")
    out = {"second pass": (ALL, True, "nearest", GAPS),
           "cosine only": (GROUPS["cosine"], True, "nearest", GAPS),
           "cosine + cross-encoder": (GROUPS["cosine"] + ce, True, "nearest", GAPS),
           "evidence without cross-encoder": (rest, True, "nearest", GAPS),
           "no contradiction vetoes": (ALL, False, "nearest", GAPS),
           "no publication gap limit": (ALL, True, "nearest", (secondpass.WINDOW_HOURS,))}
    out |= {f"without {g}": (without(g), True, "nearest", GAPS) for g in GROUPS if g != "cross-encoder"}
    out |= {"cross-encoder on headlines only": (rest + CE_TITLE, True, "nearest", GAPS),
            "cross-encoder on leads only": (rest + CE_LEAD, True, "nearest", GAPS),
            "cross-encoder on headline + lead text only": (rest + CE_FULL, True, "nearest", GAPS)}
    out |= {f"only {spec.hf_name.split('/')[1]}": (rest + [c for c in ce if c.startswith(key)], True, "nearest", GAPS)
            for key, spec in CROSS_ENCODERS.items()}
    return out | {f"compare with {label}": (ALL, True, mode, GAPS) for label, mode in
                  {"best article": "best", "mean of articles": "mean", "centroid": "centroid"}.items()}


def evaluate(args) -> None:
    began = time.perf_counter()
    tuning = [fixture_table(n, f, "tuning") for n, f in load(TUNING).items()] + [hlgd_table(s) for s in ("train", "validation")]
    held = [] if args.dev_only else ([fixture_table(n, f, "heldout") for n, f in load((*BENCHMARKS, "real")).items()]
                                     + [hlgd_table("test")])
    scored = tuning if args.dev_only else held
    prior = prior_models(tuning[0])
    results: dict = {"devOnly": args.dev_only, "diagnosis": {t.name: diagnose(t) for t in scored}, "pairs": {}, "replay": {},
                     "tuned": {}, "runs": {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(SCORES.glob("run-*.json"))}}
    replayed = [t for t in scored if t.fixture is not None]
    nothing = {t.name: np.zeros(len(t.y), dtype=bool) for t in scored}
    results["pairs"]["production 0.82"] = {t.name: pair_result(t, nothing[t.name]) for t in scored}
    results["replay"]["production 0.82"] = {t.name: production(t) for t in replayed}
    for lower in (0.80, 0.78):
        results["replay"][f"production at {lower:.2f}"] = {t.name: production(t, lower) for t in replayed}
    for label, model in prior.items():
        hits = {t.name: prior_same(model, t) for t in scored}
        results["pairs"][f"second pass by {label}"] = {t.name: pair_result(t, hits[t.name]) for t in scored}
        results["replay"][f"second pass by {label}"] = {
            t.name: replay(t, hits[t.name].astype(float), 0.5, nothing[t.name]) for t in replayed}
        near = {t.name: hits[t.name] & ~t.blocked(True, 24.0) for t in scored}
        results["pairs"][f"second pass by {label}, vetoes and 24 h limit"] = {t.name: pair_result(t, near[t.name]) for t in scored}
        results["replay"][f"second pass by {label}, vetoes and 24 h limit"] = {
            t.name: replay(t, near[t.name].astype(float), 0.5, nothing[t.name]) for t in replayed}
    fitted: dict[tuple, Fitted] = {}
    for name, (columns, use_veto, mode, gaps) in variants().items():
        key = (tuple(columns), use_veto, gaps)
        if key not in fitted:
            fitted[key] = tune(tuning, columns, use_veto, gaps)
        f = fitted[key]
        results["tuned"][name] = f.tuning
        hits = {t.name: f.hits(t) for t in scored}
        if mode == "nearest":
            results["pairs"][name] = {t.name: pair_result(t, hits[t.name]) for t in scored}
        results["replay"][name] = {t.name: replay(t, f.p(t), f.threshold, f.blocked(t), mode) for t in replayed}
        if name == "second pass":
            results["intervals"] = {t.name: interval(t, hits[t.name]) for t in scored}
            results["weights"] = {c: round(float(w), 3) for c, w in zip(columns, f.model[1].coef_[0])}
            results["errors"] = {t.name: errors(t, hits[t.name], f) for t in replayed}
            results["curve"] = {t.name: curve(t, f) for t in scored}
    if not args.dev_only:
        results["replay"] |= prior_gated(prior, {t.name: t for t in [*tuning[:4], *replayed]})
    results["evaluateSeconds"] = round(time.perf_counter() - began, 1)
    out = DIR / ("dev-results.json" if args.dev_only else "results.json")
    out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    text = to_markdown(results)
    (DIR / ("DEV-RESULTS.md" if args.dev_only else "RESULTS.md")).write_text(text, encoding="utf-8")
    print(text)


def curve(t: Table, f: Fitted) -> list[dict]:
    """Recovered and added pairs at other thresholds. For reading only; none is chosen here."""
    return [{"threshold": x, **{k: v for k, v in pair_result(t, (f.p(t) >= x) & ~f.blocked(t)).items() if k in {"recovered", "added"}}}
            for x in (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)]


def errors(t: Table, hit: np.ndarray, f: Fitted) -> dict:
    """Second-pass false merges, and same pairs it still misses, named by event."""
    a, p, blocked = t.fixture.articles, f.p(t), f.blocked(t)
    row = lambda k: {"events": [a[t.pairs[k][0]]["gold"], a[t.pairs[k][1]]["gold"]], "p": round(float(p[k]), 3),  # noqa: E731
                     "cosine": round(float(t.columns["cos_general"][k]), 3), "blocked": bool(blocked[k]), "hours": round(float(t.columns["hours"][k]), 1),
                     "titles": [a[i]["title"] for i in t.pairs[k]]}
    rejected = ~t.first
    return {"falseMerges": [row(k) for k in np.flatnonzero(rejected & hit & ~t.same)],
            "missed": [row(k) for k in np.flatnonzero(rejected & ~hit & t.same)]}


# --- report ----------------------------------------------------------------------------------------------------------

TITLES = {"real": "Real news (new)", "hlgd-test": "HLGD test (new)", "nm-011": "NM-011", "nm017-holdout": "NM-017",
          "nm018-holdout": "NM-018", "nm019-holdout": "NM-019", "hlgd-train": "HLGD train", "hlgd-validation": "HLGD val"}


def to_markdown(r: dict) -> str:
    order = [n for n in (*TITLES, *TUNING) if n in r["pairs"]["production 0.82"]]
    title = lambda n: TITLES.get(n, n)  # noqa: E731
    head = lambda cols: ["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]  # noqa: E731
    lines = ["# NM-020 results" + (" (development sets only)" if r["devOnly"] else ""), "",
             "Generated by `python -m embedding_service.experiments.nm020 evaluate`. Jina v3 vectors, 0.78 candidate floor. "
             "Everything is fitted and chosen on tuning data. See FINDINGS.md for the reading.", "",
             "## Why similar articles are rejected", ""]
    lines += head(["Set", "Same pairs", "Rejected at floor", "of which no headline evidence", "of which score below 0.82",
                   "Cosine of rejected (10/50/90%)", "Headline term needed", "Headline term present", "Look-alike cosine"])
    for n in order:
        d = r["diagnosis"][n]
        f = lambda k: " / ".join(f"{x:.3f}" for x in d[k]) or "none"  # noqa: E731, B023
        lines.append(f"| {title(n)} | {d['samePairsAtFloor'] + d['belowFloor']} | {d['missed']} | {d['noCorroboration']} | "
                     f"{d['scoreTooLow']} | {f('missedCosine')} | {f('headlineTermNeeded')} | {f('headlineTermPresent')} | {f('lookAlikeCosine')} |")
    lines += ["", "Articles production rejects although their event is open, for events that already hold several articles:", ""]
    lines += head(["Set", "Rejected by own event", "of which several articles", "Nearest cosine", "Centroid cosine",
                   "Headline overlap, nearest", "Headline overlap, whole event"])
    for n in order:
        d = r["diagnosis"][n].get("centroid")
        if d:
            lines.append(f"| {title(n)} | {d['rejectedByOwnEvent']} | {d['eventHadSeveralArticles']} | {d['nearestCosine']} | "
                         f"{d['centroidCosine']} | {d['headlineOverlapNearest']} | {d['headlineOverlapEvent']} |")
    lines += ["", "## Pairs", "", "Precision / recall, then false merges. One article against an event holding only the other, "
              "as in the private 60-pair check.", ""]
    lines += head(["Method"] + [title(n) for n in order])
    for m, row in r["pairs"].items():
        lines.append(f"| {m} | " + " | ".join(f"{row[n]['precision']:.2f} / {row[n]['recall']:.2f}, {row[n]['falseMerges']}"
                                             for n in order) + " |")
    lines += ["", "Second pass, 90% block bootstrap:", ""] + head(["Set", "Recovered", "False merges added", "Recall gain", "Precision", "Blocks"])
    for n in order:
        i, p = r["intervals"][n], r["pairs"]["second pass"][n]
        lines.append(f"| {title(n)} | {p['recovered']} of {p['rejectedSame']} | {p['added']} | {i['recallGain90']} | {i['precision90']} | {i['blocks']} |")
    replayed = [n for n in order if n in r["replay"]["production 0.82"]]
    lines += ["", "## Replay through the incremental pipeline", "", "Pair F1, false merge pairs, false split pairs.", ""]
    lines += head(["Method"] + [title(n) for n in replayed])
    for m, row in r["replay"].items():
        lines.append(f"| {m} | " + " | ".join(f"{row[n]['f1']:.2f}, {row[n]['falseMergePairs']}, {row[n]['falseSplitPairs']}"
                                             for n in replayed) + " |")
    lines += ["", "## Operating points", ""] + head(["Variant", "C", "Threshold", "Gap limit, h", "Tuning fixtures: recovered / added", "Tuning HLGD: recovered / added"])
    for m, t in r["tuned"].items():
        lines.append(f"| {m} | {t['C']} | {t['threshold']} | {t['maxGapHours']} | {t['fixtures'][0]} of {t['rejectedSame']} / "
                     f"{t['fixtures'][1]} | {t['hlgd'][0]} / {t['hlgd'][1]} |")
    lines += ["", "Second pass at other thresholds (recovered / added pairs). For reading only.", ""]
    lines += head(["Set"] + [str(c["threshold"]) for c in r["curve"][order[0]]])
    for n in order:
        lines.append(f"| {title(n)} | " + " | ".join(f"{c['recovered']} / {c['added']}" for c in r["curve"][n]) + " |")
    lines += ["", "## Runtime and memory, CPU runner", ""]
    lines += head(["Phase", "Model", "Parameters", "Threads", "Text pairs", "Pairs per second", "ms per 20 pairs, 1 thread", "Peak RSS MiB", "Load s"])
    for phase, run in r["runs"].items():
        for m in run["rerankers"].values():
            lines.append(f"| {phase} | {m['model']} | {m['parameters'] / 1e6:.1f} M | {m['threads']} | {m['pairs']} | {m['pairsPerSecond']} | "
                         f"{m['singleThreadMsPer20Pairs']} | {m.get('rerankPeakRssMiB')} | {m['loadSeconds']} |")
    lines += ["", "## Weights of the second pass", "", ", ".join(f"{c} {w:+.2f}" for c, w in sorted(
        r["weights"].items(), key=lambda x: -abs(x[1]))), "", "## Second-pass false merges on fixtures", ""]
    for n in replayed:
        for e in r["errors"][n]["falseMerges"]:
            lines.append(f"- {title(n)}, p {e['p']}, cosine {e['cosine']}: {e['titles'][0]} | {e['titles'][1]}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("score")
    p.add_argument("--heldout", action="store_true")
    p.add_argument("--work-dir", default="outputs/nm020")
    p = sub.add_parser("evaluate")
    p.add_argument("--dev-only", action="store_true", help="score the tuning sets, leave one set out, instead")
    p = sub.add_parser("rerank-job")
    p.add_argument("--model", choices=list(CROSS_ENCODERS), required=True)
    p.add_argument("--texts", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)
    {"score": score, "evaluate": evaluate, "rerank-job": rerank_job}[args.command](args)


if __name__ == "__main__":
    main()
