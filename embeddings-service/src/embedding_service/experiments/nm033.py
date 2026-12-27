"""NM-033: the live matcher and NM-019 side by side on freshly crawled news.

  run    Reads one or more crawler batches, embeds them, runs both matchers and writes a private
         folder: vectors, each matcher's events, and a blind labelling sheet of article pairs.
  score  Reads the labelled sheet and prints aggregates that are safe to share.

NM-019 is used exactly as frozen in benchmarks/nm-021/frozen.json; nothing is fitted here. The live
matcher runs twice: on the production vectors (title and full body, passed as --live-h5) and on the
same title-and-lead vectors NM-019 reads, so a difference can be traced to the matcher or the text.
The sheet pools every pair either matcher joined plus the closest pairs neither joined, in random
order without saying which matcher proposed it. Recall is therefore relative to that pool.

Article text never leaves the output folder. Nothing here is used by the production worker.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from unittest.mock import patch

import numpy as np

from embedding_service.experiments import aspects, nm013, nm017, nm018, nm019, nm021
from embedding_service.experiments.methods import run_persistent

LEAD_CHARS = 300                        # the NM-019 tuning excerpts are one or two sentences
NEAR_MISS_COSINE = 0.80                 # pairs this close that nobody joined are labelled as well
LABELS = ("same", "next-step", "different")
NM019, LIVE, LIVE_LEAD = "NM-019", "live", "live matcher, lead text"


# --- articles ------------------------------------------------------------------------------------------

def lead(text: str, limit: int = LEAD_CHARS) -> str:
    """Whole sentences from the start of the body, up to `limit` characters."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?][\"'”’)]*(?=\s)", cut)]
    return cut[:ends[-1]].strip() if ends else cut.rsplit(" ", 1)[0]


def load_batches(folders: list[Path]) -> list[dict]:
    """Articles of all batches, first copy kept, in publication order, with the batch that found them."""
    seen: dict[str, dict] = {}
    for number, folder in enumerate(folders, 1):
        for a in nm013.load_private(folder):
            seen.setdefault(a["id"], a | {"excerpt": lead(a["excerpt"]), "batch": number})
    return sorted(seen.values(), key=lambda a: (nm013.methods.parse_timestamp(a["publishedAt"]), a["id"]))


def as_fixture(articles: list[dict]) -> nm017.Fixture:
    """An unlabelled fixture: each article is its own event, so no label can leak into the matcher."""
    rows = [a | {"gold": a["id"], "tags": []} for a in articles]
    return nm017.Fixture("nm033", {"events": []}, rows, [aspects.extract(a) for a in rows], None, ["singleton"] * len(rows))


# --- matching -----------------------------------------------------------------------------------------

def embed(fixture: nm017.Fixture, device: str, batch_size: int) -> dict[str, np.ndarray]:
    from embedding_service.experiments.embedders import encode_all, load_encoder, resolve_device
    device = resolve_device(device)
    encoder = load_encoder(nm021.MODEL, device, False, 512)
    out = {}
    for kind, batch in nm017.texts(fixture).items():
        matrix = np.asarray(encode_all(encoder, batch, batch_size, device)[0], dtype=np.float32)
        out[kind] = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    return out


def match_nm019(fixture: nm017.Fixture, vectors: dict[str, np.ndarray]) -> dict[str, str]:
    frozen = json.loads(nm021.FROZEN.read_text(encoding="utf-8"))
    row, params, gate = nm021.frozen_rows(frozen, [nm021.BASELINE])[nm021.BASELINE]
    pairs, y, hard = nm017.pairs_and_labels(fixture)
    if not len(pairs):
        return {a["id"]: a["id"] for a in fixture.articles}
    extraction = nm018.extract(fixture, nm018.NM018_VARIANT)
    candidate = {"candidate": nm019.MATCH_VARIANTS["candidate"]}        # the ablations are not needed
    with patch.object(nm019, "MATCH_VARIANTS", candidate):
        table = nm019.feature_table(fixture, vectors, pairs, extraction)
    data = nm021.Data(fixture, vectors["general"], pairs, y, hard, table)
    return nm021.replay(row, params, gate, "nm033", data)[0]


def live_vectors(paths: list[Path], articles: list[dict]) -> np.ndarray:
    from embedding_service.io.embeddings import load_embeddings_h5
    found: dict[str, np.ndarray] = {}
    for path in paths:
        vectors, ids, _ = load_embeddings_h5(str(path))
        for i, v in zip(ids, vectors, strict=True):
            found.setdefault(i, v)
    missing = [a["id"] for a in articles if a["id"] not in found]
    if missing:
        raise ValueError(f"{len(missing)} articles have no production vector in --live-h5")
    return np.vstack([found[a["id"]] for a in articles])


# --- labelling sheet ------------------------------------------------------------------------------------

def joined(assignment: dict[str, str]) -> set[tuple[str, str]]:
    groups = defaultdict(list)
    for article, event in assignment.items():
        groups[event].append(article)
    return {tuple(sorted(p)) for members in groups.values() for p in combinations(members, 2)}


def pool(articles: list[dict], cosine: np.ndarray, assignments: dict[str, dict[str, str]]) -> set[tuple[str, str]]:
    ids = [a["id"] for a in articles]
    pairs = set().union(*(joined(a) for a in assignments.values()))
    close = np.argwhere(np.triu(cosine >= NEAR_MISS_COSINE, 1))
    return pairs | {tuple(sorted((ids[i], ids[j]))) for i, j in close}


def write_sheet(path: Path, articles: list[dict], pairs: set[tuple[str, str]], seed: int = 33) -> None:
    by_id = {a["id"]: a for a in articles}
    order = sorted(pairs)
    random.Random(seed).shuffle(order)
    with path.open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["a", "b", "label", "title_a", "source_a", "time_a", "lead_a", "title_b", "source_b", "time_b", "lead_b"])
        for a, b in order:
            cells = [by_id[x][k] for x in (a, b) for k in ("title", "source", "publishedAt", "excerpt")]
            out.writerow([a, b, "", *cells])


def pair_scores(labels: dict[tuple[str, str], str], assignment: dict[str, str]) -> dict:
    """Precision over the pairs a matcher joined and recall over the labelled pool."""
    kept = joined(assignment)
    unlabelled = kept - labels.keys()
    if unlabelled:
        raise ValueError(f"{len(unlabelled)} joined pairs have no label")
    counts = Counter(labels[p] for p in kept)
    same = sum(v == "same" for v in labels.values())
    tp = counts["same"]
    precision, recall = tp / len(kept) if kept else 1.0, tp / same if same else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 3), "poolRecall": round(recall, 3), "poolF1": round(f1, 3), "joinedPairs": len(kept),
            "falseNextStep": counts["next-step"], "falseDifferent": counts["different"]}


# --- commands -------------------------------------------------------------------------------------------

def shape(assignment: dict[str, str]) -> dict:
    sizes = Counter(assignment.values())
    return {"events": len(sizes), "multiArticle": sum(n > 1 for n in sizes.values()), "largest": max(sizes.values()),
            "articlesInMulti": sum(n for n in sizes.values() if n > 1)}


def run(args) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    articles = load_batches(args.batches)
    fixture, seconds = as_fixture(articles), {}
    started = time.perf_counter()
    vectors = embed(fixture, args.device, args.batch_size)
    seconds["embedThreeTexts"] = round(time.perf_counter() - started, 1)
    started = time.perf_counter()
    assignments = {NM019: match_nm019(fixture, vectors)}
    seconds["nm019Match"] = round(time.perf_counter() - started, 1)
    if args.live_h5:
        started = time.perf_counter()
        assignments[LIVE] = run_persistent(articles, live_vectors(args.live_h5, articles))
        seconds["liveMatch"] = round(time.perf_counter() - started, 1)
    assignments[LIVE_LEAD] = run_persistent(articles, vectors["general"])
    pairs = pool(articles, vectors["general"] @ vectors["general"].T, assignments)
    write_sheet(args.out / "sheet.csv", articles, pairs)
    np.savez_compressed(args.out / "vectors.npz", ids=np.array([a["id"] for a in articles]), **vectors)
    (args.out / "assignments.json").write_text(json.dumps(assignments, indent=1), encoding="utf-8")
    report = {"articles": len(articles), "byBatch": dict(Counter(a["batch"] for a in articles)),
              "bySource": dict(Counter(a["source"] for a in articles)), "pairsToLabel": len(pairs), "seconds": seconds,
              "matchers": {name: shape(a) for name, a in assignments.items()}}
    (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


def read_labels(path: Path) -> dict[tuple[str, str], str]:
    with path.open(newline="", encoding="utf-8") as handle:
        labels = {tuple(sorted((r["a"], r["b"]))): r["label"].strip() for r in csv.DictReader(handle)}
    bad = Counter(v for v in labels.values() if v not in LABELS)
    if bad:
        raise ValueError(f"Label every pair as one of {', '.join(LABELS)}; found {dict(bad)}")
    return labels


def score(args) -> None:
    labels = read_labels(args.out / "sheet.csv")
    assignments = json.loads((args.out / "assignments.json").read_text(encoding="utf-8"))
    print(json.dumps({"labels": dict(Counter(labels.values())),
                      "matchers": {name: pair_scores(labels, a) for name, a in assignments.items()}}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    r = commands.add_parser("run")
    r.add_argument("--batches", type=Path, nargs="+", required=True, help="crawler JSONL folders, oldest first")
    r.add_argument("--live-h5", type=Path, nargs="*", default=[], help="embed_articles output for the same batches")
    r.add_argument("--device", default="auto")
    r.add_argument("--batch-size", type=int, default=4)
    s = commands.add_parser("score")
    for p in (r, s):
        p.add_argument("--out", type=Path, required=True, help="private output folder")
    args = parser.parse_args()
    {"run": run, "score": score}[args.command](args)


if __name__ == "__main__":
    main()
