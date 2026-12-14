"""NM-013: compare event grouping methods and embedding models.

Tune on the separate NM-013 tuning examples, then report on the frozen NM-011 set.

  embed      Embed both fixtures with one model; save vectors, time and memory.
  embed-all  Run `embed` for several models, each in a fresh process for clean memory numbers.
  evaluate   Sweep each method on the tuning set, apply the best setting to NM-011, write a report.
  private    Time a model and method on a private crawl (aggregate numbers only, nothing uploaded).

See benchmarks/nm-013/README.md for the RTX 3060 runbook.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import platform
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

from embedding_service.benchmarks.event_matching import DEFAULT_FIXTURE as NM011_FIXTURE
from embedding_service.benchmarks.event_matching import article_text, fixture_articles, load_fixture, score
from embedding_service.experiments import methods
from embedding_service.experiments.resources import cuda_peak, cuda_reset, measured

ROOT = Path(__file__).resolve().parents[3]
NM013_DIR = ROOT / "benchmarks" / "nm-013"
FIXTURES = {"nm-011": NM011_FIXTURE, "nm-013": NM013_DIR / "tuning.json"}
VECTORS_DIR = NM013_DIR / "vectors"
PRIVATE_OUT = ROOT / "outputs" / "nm013-private"
MODEL_KEYS = ("jina-v3", "qwen3-0.6b", "bge-m3")
logger = logging.getLogger("nm013")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def versions() -> dict:
    found = {"python": platform.python_version(), "platform": platform.platform()}
    for name in ("torch", "transformers", "numpy", "sklearn"):
        try:
            found[name] = __import__(name).__version__
        except ImportError:
            pass
    return found


# --- embed -------------------------------------------------------------------------------

def embed(model: str, device: str, batch_size: int, max_length: int, fp16: bool, out_dir: Path,
          throughput_texts: int) -> dict:
    from embedding_service.experiments.embedders import MODELS, encode_all, load_encoder, resolve_device

    device = resolve_device(device)
    out_dir.mkdir(parents=True, exist_ok=True)
    run: dict = {"model": model, "hfName": MODELS[model].hf_name, "device": device, "fp16": fp16 and device != "cpu",
                 "requestedBatchSize": batch_size, "maxLength": max_length, "versions": versions(), "fixtures": {}}
    cuda_reset()
    with measured(run, "load"):
        encoder = load_encoder(model, device, fp16, max_length)
    run.update({f"load{k[0].upper()}{k[1:]}": v for k, v in cuda_peak().items()})
    run["modelCommit"] = getattr(encoder, "commit", None)

    for name, path in FIXTURES.items():
        articles = fixture_articles(load_fixture(path))
        texts = [article_text(a) for a in articles]
        stats: dict = {"articles": len(texts), "fixtureSha256": sha256(path)}
        cuda_reset()
        with measured(stats, "embed"):
            vectors, final_batch = encode_all(encoder, texts, batch_size, device)
        stats.update(cuda_peak())
        stats["finalBatchSize"] = final_batch
        np.savez_compressed(out_dir / f"{name}-{model}.npz", **{a["id"]: v for a, v in zip(articles, vectors, strict=True)})
        run["fixtures"][name] = stats

    if throughput_texts:
        pool = [article_text(a) for path in FIXTURES.values() for a in fixture_articles(load_fixture(path))]
        texts = (pool * (throughput_texts // len(pool) + 1))[:throughput_texts]
        stats = {"texts": len(texts)}
        encode_all(encoder, texts[:batch_size], batch_size, device)  # warm-up
        cuda_reset()
        with measured(stats, "embed"):
            _, stats["finalBatchSize"] = encode_all(encoder, texts, batch_size, device)
        stats.update(cuda_peak())
        stats["textsPerSecond"] = round(len(texts) / stats["embedSeconds"], 1)
        run["throughput"] = stats

    (out_dir / f"{model}.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    logger.info("Saved %s vectors to %s", model, out_dir)
    return run


def embed_all(args) -> None:
    failed = []
    for model in args.models:
        command = [sys.executable, "-m", "embedding_service.experiments.nm013", "embed", "--model", model,
                   "--device", args.device, "--batch-size", str(args.batch_size), "--max-length", str(args.max_length),
                   "--out-dir", str(args.out_dir), "--throughput-texts", str(args.throughput_texts)]
        if not args.fp16:
            command.append("--no-fp16")
        logger.info("Running %s", " ".join(command))
        if subprocess.run(command).returncode:
            failed.append(model)
    if failed:
        raise SystemExit(f"Embedding failed for: {', '.join(failed)}")


# --- evaluate ------------------------------------------------------------------------------

def load_vectors(path: Path, articles: list[dict]) -> np.ndarray:
    saved = np.load(path)
    return np.vstack([saved[a["id"]] for a in articles]).astype(np.float32)


def run_method(method: str, articles: list[dict], vectors: np.ndarray, params) -> dict[str, str]:
    if method == "persistent":
        return methods.run_persistent(articles, vectors, **params)
    if method == "hdbscan":
        return methods.run_hdbscan(articles, vectors, **params)
    if method == "contextual":
        return methods.run_contextual(articles, vectors, params)
    raise ValueError(method)


def objective(report: dict) -> tuple:
    # F1 first; ties go to fewer false merges, which are worse for readers than splits.
    return (round(report["f1"], 4), -report["pairs"]["falseMerge"])


def describe(params) -> str:
    if isinstance(params, methods.ContextualParams):
        return params.label()
    return ", ".join(f"{k} {v}" for k, v in params.items())


def summarize(report: dict) -> dict:
    return {key: report[key] for key in ("precision", "recall", "f1", "predictedEvents")} | {
        "falseMergePairs": report["pairs"]["falseMerge"], "falseSplitPairs": report["pairs"]["falseSplit"],
        "eventsMerged": len(report["falseMerges"]), "eventsSplit": len(report["falseSplits"]),
        "stableIdMismatches": len(report["stableIdMismatches"])}


def evaluate_model(model: str, vectors_dir: Path) -> list[dict]:
    tuning_fixture, eval_fixture = load_fixture(FIXTURES["nm-013"]), load_fixture(FIXTURES["nm-011"])
    tuning, evaluation = fixture_articles(tuning_fixture), fixture_articles(eval_fixture)
    tuning_vectors = load_vectors(vectors_dir / f"nm-013-{model}.npz", tuning)
    eval_vectors = load_vectors(vectors_dir / f"nm-011-{model}.npz", evaluation)
    unit = tuning_vectors / np.linalg.norm(tuning_vectors, axis=1, keepdims=True)
    grids = {"persistent": methods.persistent_grid(), "hdbscan": methods.hdbscan_grid(),
             "contextual": methods.contextual_grid(unit @ unit.T)}

    rows = []
    if model == "jina-v3":  # the production configuration, untuned
        rows.append(score_row(model, "persistent (production 0.82)", {"threshold": 0.82}, "persistent",
                              tuning_fixture, tuning, tuning_vectors, eval_fixture, evaluation, eval_vectors))
    for method, grid in grids.items():
        started = time.perf_counter()
        best = max(grid, key=lambda p: objective(score(tuning_fixture, run_method(method, tuning, tuning_vectors, p))))
        sweep_seconds = time.perf_counter() - started
        row = score_row(model, f"{method} (tuned)", best, method, tuning_fixture, tuning, tuning_vectors,
                        eval_fixture, evaluation, eval_vectors)
        row["sweep"] = {"settings": len(grid), "seconds": round(sweep_seconds, 2)}
        rows.append(row)
    return rows


def score_row(model, label, params, method, tuning_fixture, tuning, tuning_vectors, eval_fixture, evaluation, eval_vectors) -> dict:
    tuned = score(tuning_fixture, run_method(method, tuning, tuning_vectors, params))
    timing: dict = {}
    with measured(timing, "match"):
        report = score(eval_fixture, run_method(method, evaluation, eval_vectors, params))
    return {"model": model, "method": label, "params": describe(params),
            "paramsRaw": params.__dict__ if isinstance(params, methods.ContextualParams) else params,
            "tuning": summarize(tuned), "nm011": summarize(report) | timing,
            "nm011FalseMerges": ["+".join(m["goldEvents"]) for m in report["falseMerges"]],
            "nm011FalseSplits": [s["goldEvent"] for s in report["falseSplits"]]}


def to_markdown(rows: list[dict], runs: dict[str, dict]) -> str:
    lines = ["# NM-013 results", "",
             "Parameters were chosen on the NM-013 tuning set (best F1, then fewest false merges) and then applied "
             "once to the frozen NM-011 set. NM-011 numbers are the ones to compare.", "",
             "## Frozen NM-011 evaluation", "",
             "| Model | Method | Precision | Recall | F1 | False merge pairs | False split pairs | Events merged | Events split | Stable ID mismatches | Match s |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        e = r["nm011"]
        lines.append(f"| {r['model']} | {r['method']} | {e['precision']:.3f} | {e['recall']:.3f} | {e['f1']:.3f} | "
                     f"{e['falseMergePairs']} | {e['falseSplitPairs']} | {e['eventsMerged']} | {e['eventsSplit']} | "
                     f"{e['stableIdMismatches']} | {e['matchSeconds']} |")
    lines += ["", "## Tuning set (used for selection)", "",
              "| Model | Method | Setting | Precision | Recall | F1 | False merge pairs | False split pairs |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        t = r["tuning"]
        lines.append(f"| {r['model']} | {r['method']} | {r['params']} | {t['precision']:.3f} | {t['recall']:.3f} | "
                     f"{t['f1']:.3f} | {t['falseMergePairs']} | {t['falseSplitPairs']} |")
    if runs:
        lines += ["", "## Embedding cost", "",
                  "| Model | Device | fp16 | Load s | Load peak RSS MiB | NM-011 embed s | Embed peak RSS MiB | GPU peak MiB | Throughput texts/s | Final batch |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for model, run in runs.items():
            fx = run["fixtures"]["nm-011"]
            tp = run.get("throughput", {})
            gpu = tp.get("cudaPeakAllocatedMiB", fx.get("cudaPeakAllocatedMiB", "n/a"))
            lines.append(f"| {model} | {run['device']} | {run['fp16']} | {run.get('loadSeconds')} | {run.get('loadPeakRssMiB')} | "
                         f"{fx.get('embedSeconds')} | {fx.get('embedPeakRssMiB')} | {gpu} | {tp.get('textsPerSecond', 'n/a')} | "
                         f"{tp.get('finalBatchSize', fx.get('finalBatchSize'))} |")
    lines += ["", "## NM-011 errors per configuration", ""]
    for r in rows:
        merges = ", ".join(r["nm011FalseMerges"]) or "none"
        lines.append(f"- **{r['model']} · {r['method']}**: split {', '.join(r['nm011FalseSplits']) or 'none'}. Merged: {merges}.")
    return "\n".join(lines) + "\n"


def evaluate(args) -> None:
    rows, runs = [], {}
    for model in args.models:
        if not all((args.vectors_dir / f"{f}-{model}.npz").exists() for f in FIXTURES):
            logger.warning("Skipping %s: vectors missing in %s", model, args.vectors_dir)
            continue
        meta = args.vectors_dir / f"{model}.json"
        if meta.exists():
            runs[model] = json.loads(meta.read_text(encoding="utf-8"))
            for name, path in FIXTURES.items():
                if runs[model]["fixtures"][name]["fixtureSha256"] != sha256(path):
                    raise SystemExit(f"{model} vectors for {name} are stale; re-run embed")
        rows += evaluate_model(model, args.vectors_dir)
    if not rows:
        raise SystemExit("No vectors found. Run `embed` first.")
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    args.output_json.write_text(json.dumps({"rows": rows, "embedding": runs}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = to_markdown(rows, runs)
    if args.output_md:
        args.output_md.write_text(markdown, encoding="utf-8")
    print(markdown)


# --- private crawl -------------------------------------------------------------------------

def private(args) -> None:
    """Times one model and method on private articles. Writes aggregate numbers only, locally."""
    from embedding_service.experiments.embedders import encode_all, load_encoder, resolve_device
    from embedding_service.io.articles import load_articles

    loaded = load_articles(str(args.input_dir))
    articles = sorted(({"id": a.article_id, "title": a.title or "", "source": a.source or "unknown",
                        "publishedAt": str(a.metadata.get("publishTime") or a.metadata.get("crawledAt") or ""),
                        "excerpt": str(a.metadata.get("excerpt", ""))[:800]} for a in loaded),
                      key=lambda a: (methods.parse_timestamp(a["publishedAt"]), a["id"]))
    results = json.loads(args.results.read_text(encoding="utf-8"))
    device = resolve_device(args.device)
    report: dict = {"articles": len(articles), "model": args.model, "device": device, "versions": versions()}
    cuda_reset()
    with measured(report, "load"):
        encoder = load_encoder(args.model, device, args.fp16, args.max_length)
    with measured(report, "embed"):
        vectors, report["finalBatchSize"] = encode_all(encoder, [article_text(a) for a in articles], args.batch_size, device)
    report.update(cuda_peak())
    report["textsPerSecond"] = round(len(articles) / report["embedSeconds"], 1)
    report["methods"] = {}
    for row in results["rows"]:
        if row["model"] != args.model:
            continue
        method = row["method"].split(" ")[0]
        params = methods.ContextualParams(**row["paramsRaw"]) if method == "contextual" else row["paramsRaw"]
        timing: dict = {}
        with measured(timing, "match"):
            assignment = run_method(method, articles, vectors, params)
        sizes = Counter(Counter(assignment.values()).values())
        report["methods"][row["method"]] = timing | {
            "events": len(set(assignment.values())), "singletons": sizes.get(1, 0),
            "largestEvent": max(sizes), "sizeHistogram": dict(sorted(sizes.items()))}
    PRIVATE_OUT.mkdir(parents=True, exist_ok=True)
    out = PRIVATE_OUT / f"{args.model}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nSaved to {out} (gitignored). Share only these aggregate numbers.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def model_options(p, many: bool):
        if many:
            p.add_argument("--models", nargs="+", choices=MODEL_KEYS, default=list(MODEL_KEYS))
        else:
            p.add_argument("--model", choices=MODEL_KEYS, required=True)
        p.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda", "mps"])
        p.add_argument("--batch-size", type=int, default=16, help="Starting batch; halves on out-of-memory")
        p.add_argument("--max-length", type=int, default=512)
        p.add_argument("--no-fp16", dest="fp16", action="store_false", help="fp16 is used on CUDA/MPS by default")

    for name, many in (("embed", False), ("embed-all", True)):
        p = sub.add_parser(name)
        model_options(p, many)
        p.add_argument("--out-dir", type=Path, default=VECTORS_DIR)
        p.add_argument("--throughput-texts", type=int, default=512, help="Repeat fixture texts to time steady throughput; 0 skips")
    p = sub.add_parser("evaluate")
    p.add_argument("--models", nargs="+", choices=MODEL_KEYS, default=list(MODEL_KEYS))
    p.add_argument("--vectors-dir", type=Path, default=VECTORS_DIR)
    p.add_argument("--output-json", type=Path, default=NM013_DIR / "results.json")
    p.add_argument("--output-md", type=Path, default=NM013_DIR / "RESULTS.md")
    p = sub.add_parser("private")
    model_options(p, False)
    p.add_argument("--input-dir", type=Path, default=ROOT / "data" / "private" / "articles")
    p.add_argument("--results", type=Path, default=NM013_DIR / "results.json")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)  # quiet sweeps
    if args.command == "embed":
        embed(args.model, args.device, args.batch_size, args.max_length, args.fp16, args.out_dir, args.throughput_texts)
    elif args.command == "embed-all":
        embed_all(args)
    elif args.command == "evaluate":
        evaluate(args)
    else:
        private(args)


if __name__ == "__main__":
    main()
