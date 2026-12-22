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
from pathlib import Path

import numpy as np

from embedding_service.experiments import nm017, nm018, nm019, secondpass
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("score")
    p.add_argument("--heldout", action="store_true")
    p.add_argument("--work-dir", default="outputs/nm020")
    p = sub.add_parser("rerank-job")
    p.add_argument("--model", choices=list(CROSS_ENCODERS), required=True)
    p.add_argument("--texts", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    {"score": score, "rerank-job": rerank_job}[args.command](args)


if __name__ == "__main__":
    main()
