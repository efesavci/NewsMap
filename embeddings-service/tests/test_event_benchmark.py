"""NM-011 labeled event matching benchmark: fixture checks, scoring checks and regression guard."""
from __future__ import annotations

import hashlib
import json
import unittest
from datetime import datetime
from pathlib import Path

from embedding_service.benchmarks.event_matching import (
    DEFAULT_FIXTURE, fixture_articles, load_fixture, run_benchmark, score,
)
from embedding_service.pipelines.event_pipeline import stable_event_id

BENCHMARK_DIR = DEFAULT_FIXTURE.parent
JINA_VECTORS = BENCHMARK_DIR / "vectors-jina-v3.npz"
JINA_META = BENCHMARK_DIR / "vectors-jina-v3.json"
BASELINE = BENCHMARK_DIR / "matching-baseline.json"


def jina_vectors_current() -> bool:
    if not (JINA_VECTORS.exists() and JINA_META.exists()):
        return False
    stored = json.loads(JINA_META.read_text(encoding="utf-8"))["fixtureSha256"]
    return stored == hashlib.sha256(DEFAULT_FIXTURE.read_bytes()).hexdigest()


class FixtureTest(unittest.TestCase):
    def test_fixture_is_well_formed(self) -> None:
        fixture = load_fixture()
        keys = [event["key"] for event in fixture["events"]]
        self.assertEqual(len(keys), len(set(keys)))
        for event in fixture["events"]:
            self.assertGreaterEqual(len(event["articles"]), 2, event["key"])
            self.assertTrue(event["tags"], event["key"])
            location = event["location"]
            if location is not None:
                self.assertTrue(-90 <= location["lat"] <= 90 and -180 <= location["lon"] <= 180, event["key"])
                self.assertGreater(location["toleranceKm"], 0)
            for article in event["articles"]:
                datetime.fromisoformat(article["publishedAt"].replace("Z", "+00:00"))
                self.assertTrue(article["source"].endswith(".example"), "Fixture sources use reserved domains")

    def test_fixture_covers_required_scenarios(self) -> None:
        tags = {tag for event in load_fixture()["events"] for tag in event["tags"]}
        for required in ("paraphrase", "same-people-different-incident", "same-place-different-event",
                         "recurring-event-type", "ambiguous-place", "follow-up", "no-single-location"):
            self.assertIn(required, tags)


class ScoringTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = load_fixture()
        self.articles = fixture_articles(self.fixture)
        first = {}
        for article in self.articles:
            first.setdefault(article["gold"], article["id"])
        self.perfect = {a["id"]: stable_event_id(first[a["gold"]]) for a in self.articles}

    def test_perfect_assignment_scores_one(self) -> None:
        report = score(self.fixture, self.perfect)
        self.assertEqual((1.0, 1.0), (report["precision"], report["recall"]))
        self.assertEqual([], report["falseMerges"] + report["falseSplits"] + report["stableIdMismatches"])

    def test_merge_and_split_are_named(self) -> None:
        assignment = dict(self.perfect)
        for article in self.articles:
            if article["gold"] == "E08":
                assignment[article["id"]] = self.perfect["e07-1"]  # merge the two ferry disasters
        assignment["e01-4"] = "evt_split"  # split one flood report off
        report = score(self.fixture, assignment)
        self.assertEqual([["E07", "E08"]], [m["goldEvents"] for m in report["falseMerges"]])
        self.assertEqual(["E01"], [s["goldEvent"] for s in report["falseSplits"]])
        self.assertEqual(["E08"], [m["goldEvent"] for m in report["stableIdMismatches"]])
        self.assertEqual(4, report["pairs"]["falseMerge"])
        self.assertEqual(3, report["pairs"]["falseSplit"])


class BenchmarkReplayTest(unittest.TestCase):
    def test_lexical_baseline_runs_without_a_model(self) -> None:
        report = run_benchmark(embedder="hashing")
        self.assertEqual(55, report["articles"])
        # Bag-of-words cosine never reaches the matcher's 0.78 floor: every report stays separate.
        self.assertEqual(0, report["pairs"]["falseMerge"])

    @unittest.skipUnless(jina_vectors_current(), "Jina vectors for the current fixture are not committed yet")
    def test_production_vectors_meet_baseline(self) -> None:
        report = run_benchmark(embedder="vectors", vectors_path=str(JINA_VECTORS))
        baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
        self.assertLessEqual(report["pairs"]["falseMerge"], baseline["maxFalseMergePairs"], report["falseMerges"])
        self.assertLessEqual(report["pairs"]["falseSplit"], baseline["maxFalseSplitPairs"], report["falseSplits"])
        self.assertLessEqual(len(report["stableIdMismatches"]), baseline["maxStableIdMismatches"])


if __name__ == "__main__":
    unittest.main()
