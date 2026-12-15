"""NM-016 benchmark: syndicated copies versus independent reporting.

Scores every article pair in the synthetic fixture with each method in
``detector.METHODS``. Predictions are closed transitively (if A copies B and B copies C,
all three share an origin), because what NewsMap needs is the number of independent
reports per event. Reports pairwise precision and recall of "shares an origin", every
false positive and miss by name, and the independent-report count per event.

    python -m embedding_service.syndication.benchmark [--fixture PATH] [--json OUT]
"""

from __future__ import annotations

import argparse
import json
from itertools import combinations
from pathlib import Path

from embedding_service.syndication.detector import METHODS, Doc, origin_groups, pair_signals

DEFAULT_FIXTURE = Path(__file__).resolve().parents[3] / "benchmarks" / "nm-016" / "articles.json"


def load_fixture(path: str | Path = DEFAULT_FIXTURE) -> tuple[list[dict], list[Doc]]:
    fixture = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = sorted(fixture["articles"], key=lambda row: (row["publishedAt"], row["id"]))
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate article id in fixture")
    known = set(ids)
    for row in rows:
        if row["origin"] not in known:
            raise ValueError(f"{row['id']} names unknown origin {row['origin']}")
        if row["source"] not in fixture["outlets"]:
            raise ValueError(f"{row['id']} uses source {row['source']} missing from outlets")
    docs = [
        Doc(row["id"], row["source"], fixture["outlets"][row["source"]], row["title"], row["body"], row["event"])
        for row in rows
    ]
    return rows, docs


def pair_kind(left: dict, right: dict) -> str:
    if left["origin"] == right["origin"]:
        return "same-origin"
    return "independent" if left["event"] == right["event"] else "unrelated"


def evaluate(path: str | Path = DEFAULT_FIXTURE) -> dict:
    rows, docs = load_fixture(path)
    by_id = {row["id"]: row for row in rows}
    results = {"fixture": Path(path).name, "articles": len(rows), "pairs": len(rows) * (len(rows) - 1) // 2, "methods": {}}
    for name, decide in METHODS.items():
        groups = origin_groups(docs, decide)
        tp = fp = fn = 0
        false_positives, misses = [], []
        for left, right in combinations(rows, 2):
            gold = left["origin"] == right["origin"]
            predicted = groups[left["id"]] == groups[right["id"]]
            if gold and predicted:
                tp += 1
            elif predicted:
                fp += 1
                false_positives.append(_pair_report(left, right, docs, by_id))
            elif gold:
                fn += 1
                misses.append(_pair_report(left, right, docs, by_id))
        results["methods"][name] = {
            "truePositives": tp,
            "falsePositives": fp,
            "misses": fn,
            "precision": round(tp / (tp + fp), 3) if tp + fp else 1.0,
            "recall": round(tp / (tp + fn), 3) if tp + fn else 1.0,
            "independentReports": _independent_counts(rows, groups),
            "falsePositivePairs": false_positives,
            "missedPairs": misses,
        }
    return results


def _independent_counts(rows: list[dict], groups: dict[str, str]) -> dict[str, dict[str, int]]:
    counts = {}
    for event in sorted({row["event"] for row in rows}):
        members = [row for row in rows if row["event"] == event]
        counts[event] = {
            "articles": len(members),
            "outlets": len({row["source"] for row in members}),
            "gold": len({row["origin"] for row in members}),
            "predicted": len({groups[row["id"]] for row in members}),
        }
    return counts


def _pair_report(left: dict, right: dict, docs: list[Doc], by_id: dict) -> dict:
    lookup = {doc.id: doc for doc in docs}
    signals = pair_signals(lookup[left["id"]], lookup[right["id"]])
    return {
        "pair": [left["id"], right["id"]],
        "kind": pair_kind(left, right),
        "relations": [by_id[left["id"]]["relation"], by_id[right["id"]]["relation"]],
        "headline": round(signals.headline, 3),
        "containment": round(signals.containment, 3),
        "credits": signals.credits,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", default=str(DEFAULT_FIXTURE))
    parser.add_argument("--json", help="Write the full results here")
    args = parser.parse_args(argv)
    results = evaluate(args.fixture)
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    for name, method in results["methods"].items():
        print(f"{name:15} precision {method['precision']:.3f} recall {method['recall']:.3f} "
              f"FP {method['falsePositives']:3} misses {method['misses']:3}")
        for pair in method["falsePositivePairs"]:
            print(f"    FP   {pair['kind']:11} {pair['pair'][0]} ~ {pair['pair'][1]}")
        for pair in method["missedPairs"]:
            print(f"    MISS {'/'.join(pair['relations']):18} {pair['pair'][0]} ~ {pair['pair'][1]}")


if __name__ == "__main__":
    main()
