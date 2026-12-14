"""NM-011 benchmark: replay labeled articles through the persistent event pipeline.

The fixture groups articles by a gold event key. Articles are embedded, written to a
temporary HDF5 artifact and replayed through ``run_event_pipeline`` exactly as the
production worker would, so the benchmark measures the real matcher, candidate index
and event store. Results are reported as pairwise precision and recall, named false
merges and false splits, and whether each gold event kept its expected stable ID.

Embedders:
  hashing  Deterministic bag-of-words vectors. Needs no model or network, so CI can
           run it. It is a lexical baseline ("without embeddings"), not the Jina model
           the matcher thresholds were tuned for.
  jina     The production model (jinaai/jina-embeddings-v3). Needs the model download.
  vectors  Replays vectors saved earlier with --save-vectors, e.g. a Jina run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

from embedding_service.events.event_matcher import STOPWORDS
from embedding_service.io.embeddings import save_embeddings_h5
from embedding_service.models import Article
from embedding_service.pipelines.event_pipeline import run_event_pipeline, stable_event_id

DEFAULT_FIXTURE = Path(__file__).resolve().parents[3] / "benchmarks" / "nm-011" / "events.json"
WORD_RE = re.compile(r"[a-z0-9]+")


def load_fixture(path: str | Path = DEFAULT_FIXTURE) -> dict:
    fixture = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for event in fixture["events"]:
        for article in event["articles"]:
            if article["id"] in seen:
                raise ValueError(f"Duplicate article id in fixture: {article['id']}")
            seen.add(article["id"])
    return fixture


def fixture_articles(fixture: dict) -> list[dict]:
    rows = []
    for event in fixture["events"]:
        for article in event["articles"]:
            rows.append({**article, "gold": event["key"], "tags": event["tags"]})
    return sorted(rows, key=lambda row: (row["publishedAt"], row["id"]))


def article_text(article: dict) -> str:
    return f"{article['title']}\n\n{article.get('excerpt', '')}".strip()


class HashingEmbedder:
    """Signed feature hashing over words and word pairs. Stable across runs and platforms."""

    def __init__(self, dimension: int = 512) -> None:
        self.dimension = dimension

    def _features(self, text: str, weight: float) -> Counter:
        words = [w[:-1] if len(w) > 4 and w.endswith("s") else w
                 for w in WORD_RE.findall(text.lower()) if len(w) > 2 and w not in STOPWORDS]
        features = Counter()
        for word in words:
            features[word] += weight
        for left, right in zip(words, words[1:]):
            features[f"{left} {right}"] += weight * 0.5
        return features

    def embed_article(self, article: dict) -> np.ndarray:
        features = self._features(article["title"], 2.0) + self._features(article.get("excerpt", ""), 1.0)
        vector = np.zeros(self.dimension, dtype=np.float32)
        for feature, count in features.items():
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * (1.0 + math.log(count))
        norm = float(np.linalg.norm(vector))
        return vector if norm == 0 else vector / norm

    def embed(self, articles: list[dict]) -> np.ndarray:
        return np.vstack([self.embed_article(article) for article in articles])


def embed_articles(articles: list[dict], embedder: str, vectors_path: str | None = None,
                   device: str = "auto", batch_size: int = 4) -> np.ndarray:
    if embedder == "hashing":
        return HashingEmbedder().embed(articles)
    if embedder == "vectors":
        if not vectors_path:
            raise ValueError("--vectors is required with the vectors embedder")
        saved = np.load(vectors_path)
        missing = [a["id"] for a in articles if a["id"] not in saved.files]
        if missing:
            raise ValueError(f"Saved vectors lack {len(missing)} fixture articles, e.g. {missing[0]}")
        return np.vstack([saved[a["id"]] for a in articles]).astype(np.float32)
    if embedder == "jina":
        from embedding_service.embedding.jina_embedder import JinaEmbedder  # heavy, optional
        model = JinaEmbedder("jinaai/jina-embeddings-v3", max_length=512, device=device)
        return np.asarray(model.embed([article_text(a) for a in articles], batch_size), dtype=np.float32)
    raise ValueError(f"Unknown embedder: {embedder}")


def _pairs(groups: dict[str, list[str]]) -> set[tuple[str, str]]:
    return {tuple(sorted(pair)) for members in groups.values() for pair in combinations(members, 2)}


def score(fixture: dict, assignment: dict[str, str]) -> dict:
    articles = fixture_articles(fixture)
    by_id = {a["id"]: a for a in articles}
    gold_groups: dict[str, list[str]] = defaultdict(list)
    predicted_groups: dict[str, list[str]] = defaultdict(list)
    for article in articles:
        gold_groups[article["gold"]].append(article["id"])
        predicted_groups[assignment[article["id"]]].append(article["id"])

    gold_pairs, predicted_pairs = _pairs(gold_groups), _pairs(predicted_groups)
    true_pairs = gold_pairs & predicted_pairs
    merge_pairs = predicted_pairs - gold_pairs
    split_pairs = gold_pairs - predicted_pairs
    precision = len(true_pairs) / len(predicted_pairs) if predicted_pairs else 1.0
    recall = len(true_pairs) / len(gold_pairs) if gold_pairs else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    false_merges = []
    for event_id, members in sorted(predicted_groups.items()):
        keys = sorted({by_id[m]["gold"] for m in members})
        if len(keys) > 1:
            false_merges.append({"predictedEvent": event_id, "goldEvents": keys,
                                 "titles": [f"[{by_id[m]['gold']}] {by_id[m]['title']}" for m in members]})

    false_splits = []
    id_mismatches = []
    events = {event["key"]: event for event in fixture["events"]}
    for key, members in sorted(gold_groups.items()):
        parts: dict[str, list[str]] = defaultdict(list)
        for member in members:
            parts[assignment[member]].append(by_id[member]["title"])
        if len(parts) > 1:
            false_splits.append({"goldEvent": key, "tags": events[key]["tags"],
                                 "parts": [titles for _, titles in sorted(parts.items())]})
        expected = stable_event_id(members[0])  # members are in publication order
        if assignment[members[0]] != expected:
            id_mismatches.append({"goldEvent": key, "expectedId": expected, "actualId": assignment[members[0]]})

    by_tag: dict[str, dict] = {}
    for tag in sorted({t for e in fixture["events"] for t in e["tags"]}):
        tagged = {a["id"] for a in articles if tag in a["tags"]}
        involved = lambda pair: pair[0] in tagged or pair[1] in tagged  # noqa: E731
        by_tag[tag] = {
            "goldEvents": sum(tag in e["tags"] for e in fixture["events"]),
            "falseMergePairs": sum(map(involved, merge_pairs)),
            "falseSplitPairs": sum(map(involved, split_pairs)),
        }

    return {
        "articles": len(articles),
        "goldEvents": len(gold_groups),
        "predictedEvents": len(predicted_groups),
        "pairs": {"gold": len(gold_pairs), "predicted": len(predicted_pairs), "correct": len(true_pairs),
                  "falseMerge": len(merge_pairs), "falseSplit": len(split_pairs)},
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "falseMerges": false_merges,
        "falseSplits": false_splits,
        "stableIdMismatches": id_mismatches,
        "byTag": by_tag,
    }


def run_benchmark(fixture_path: str | Path = DEFAULT_FIXTURE, *, embedder: str = "hashing",
                  vectors_path: str | None = None, save_vectors: str | None = None,
                  threshold: float = 0.82, device: str = "auto") -> dict:
    fixture = load_fixture(fixture_path)
    articles = fixture_articles(fixture)
    started = time.perf_counter()
    vectors = embed_articles(articles, embedder, vectors_path, device)
    embed_seconds = time.perf_counter() - started
    if save_vectors:
        np.savez_compressed(save_vectors, **{a["id"]: v for a, v in zip(articles, vectors, strict=True)})

    with tempfile.TemporaryDirectory() as directory:
        h5_path = str(Path(directory) / "articles.h5")
        save_embeddings_h5(h5_path, [
            Article(body="", article_id=a["id"], title=a["title"], source=a["source"],
                    metadata={"publishTime": a["publishedAt"], "excerpt": a.get("excerpt", ""),
                              "url": f"https://{a['source']}/{a['id']}"})
            for a in articles
        ], vectors)
        started = time.perf_counter()
        summary = run_event_pipeline(input_h5=h5_path, state_db=str(Path(directory) / "events.db"),
                                     output_json=str(Path(directory) / "events.json"), threshold=threshold)
        match_seconds = time.perf_counter() - started
        projection = json.loads((Path(directory) / "events.json").read_text(encoding="utf-8"))

    assignment = {article["articleId"]: event["id"] for event in projection["events"] for article in event["articles"]}
    report = score(fixture, assignment)
    label = f"saved vectors {Path(vectors_path).stem}" if embedder == "vectors" else embedder
    report["run"] = {"embedder": label, "threshold": threshold, "dimensions": int(vectors.shape[1]),
                     "embedSeconds": round(embed_seconds, 3), "matchSeconds": round(match_seconds, 3),
                     "detailedComparisons": summary["detailedComparisons"]}
    return report


def to_markdown(report: dict) -> str:
    run, pairs = report["run"], report["pairs"]
    lines = [
        f"# Event matching benchmark ({run['embedder']}, threshold {run['threshold']})", "",
        f"{report['articles']} articles, {report['goldEvents']} labeled events, {report['predictedEvents']} predicted events.", "",
        "| Metric | Value |", "| --- | --- |",
        f"| Pair precision | {report['precision']} |", f"| Pair recall | {report['recall']} |", f"| Pair F1 | {report['f1']} |",
        f"| False merge pairs | {pairs['falseMerge']} |", f"| False split pairs | {pairs['falseSplit']} |",
        f"| Events with a false merge | {len(report['falseMerges'])} |", f"| Events split apart | {len(report['falseSplits'])} |",
        f"| Stable ID mismatches | {len(report['stableIdMismatches'])} |", "",
        "## By scenario", "", "| Tag | Events | False merge pairs | False split pairs |", "| --- | --- | --- | --- |",
    ]
    lines += [f"| {tag} | {v['goldEvents']} | {v['falseMergePairs']} | {v['falseSplitPairs']} |" for tag, v in report["byTag"].items()]
    lines += ["", "## False merges", ""]
    lines += [f"- {', '.join(m['goldEvents'])}: " + " / ".join(m["titles"]) for m in report["falseMerges"]] or ["None."]
    lines += ["", "## False splits", ""]
    lines += [f"- {s['goldEvent']} ({', '.join(s['tags'])}): " + " | ".join(" / ".join(p) for p in s["parts"]) for s in report["falseSplits"]] or ["None."]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    parser.add_argument("--embedder", choices=["hashing", "jina", "vectors"], default="hashing")
    parser.add_argument("--vectors", help="Saved .npz vectors for --embedder vectors")
    parser.add_argument("--save-vectors", help="Write the computed vectors to this .npz for later replay")
    parser.add_argument("--threshold", type=float, default=0.82)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--output-json")
    parser.add_argument("--output-md")
    args = parser.parse_args()
    report = run_benchmark(args.fixture, embedder=args.embedder, vectors_path=args.vectors,
                           save_vectors=args.save_vectors, threshold=args.threshold, device=args.device)
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    markdown = to_markdown(report)
    if args.output_md:
        Path(args.output_md).write_text(markdown, encoding="utf-8")
    print(markdown)


if __name__ == "__main__":
    main()
