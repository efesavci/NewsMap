"""NM-013 experiment harness: fixture separation, frozen NM-011 guard and method sanity checks."""
from __future__ import annotations

import hashlib
import unittest
from collections import Counter

import numpy as np

from embedding_service.benchmarks.event_matching import (
    DEFAULT_FIXTURE, HashingEmbedder, embed_articles, fixture_articles, load_fixture, score,
)
from embedding_service.experiments import methods
from embedding_service.experiments.nm013 import FIXTURES
from embedding_service.pipelines.event_pipeline import stable_event_id

# NM-011 is the frozen evaluation set. Changing it invalidates every NM-013 comparison.
NM011_SHA256 = "7ed8268e0b19f8d2fef4865c44225e22a450340748c6719e7b441dd1ce804bf6"


def article(article_id: str, title: str, when: str, excerpt: str = "") -> dict:
    return {"id": article_id, "title": title, "publishedAt": when, "source": "test.example", "excerpt": excerpt}


class FixtureSeparationTest(unittest.TestCase):
    def test_nm011_is_frozen(self) -> None:
        self.assertEqual(hashlib.sha256(DEFAULT_FIXTURE.read_bytes()).hexdigest(), NM011_SHA256)

    def test_tuning_set_is_separate_from_evaluation_set(self) -> None:
        tuning = fixture_articles(load_fixture(FIXTURES["nm-013"]))
        evaluation = fixture_articles(load_fixture(FIXTURES["nm-011"]))
        self.assertFalse({a["id"] for a in tuning} & {a["id"] for a in evaluation})
        self.assertFalse({a["title"].lower() for a in tuning} & {a["title"].lower() for a in evaluation})
        for row in tuning:
            self.assertTrue(row["source"].endswith(".example"))

    def test_tuning_set_covers_scenarios_and_distractors(self) -> None:
        fixture = load_fixture(FIXTURES["nm-013"])
        tags = Counter(tag for event in fixture["events"] for tag in event["tags"])
        for required in ("paraphrase", "same-people-different-incident", "same-place-different-event",
                         "recurring-event-type", "ambiguous-place", "follow-up", "singleton"):
            self.assertIn(required, tags)
        self.assertGreaterEqual(tags["singleton"], 5)


class MethodTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = load_fixture(FIXTURES["nm-013"])
        self.articles = fixture_articles(self.fixture)
        self.vectors = HashingEmbedder().embed(self.articles)

    def assert_valid_assignment(self, assignment: dict[str, str]) -> None:
        self.assertEqual(set(assignment), {a["id"] for a in self.articles})
        groups: dict[str, list[str]] = {}
        for row in self.articles:
            groups.setdefault(assignment[row["id"]], []).append(row["id"])
        for event_id, members in groups.items():
            self.assertEqual(event_id, stable_event_id(members[0]), "event ID comes from the earliest article")

    def test_every_method_returns_stable_ids(self) -> None:
        self.assert_valid_assignment(methods.run_persistent(self.articles, self.vectors))
        self.assert_valid_assignment(methods.run_hdbscan(self.articles, self.vectors, epsilon=0.2))
        self.assert_valid_assignment(methods.run_contextual(self.articles, self.vectors, methods.ContextualParams(0.3, 0.5)))

    def test_hdbscan_time_gate_keeps_distant_duplicates_apart(self) -> None:
        rows = [article("a", "Dam bursts in valley town", "2026-01-01T00:00:00Z"),
                article("b", "Dam bursts in valley town", "2026-01-01T02:00:00Z"),
                article("c", "Dam bursts in valley town", "2026-03-01T00:00:00Z"),
                article("d", "Unrelated football result", "2026-03-01T05:00:00Z")]
        vectors = np.array([[1, 0], [1, 0], [1, 0], [0, 1]], dtype=np.float32)
        assignment = methods.run_hdbscan(rows, vectors, window_hours=72)
        self.assertEqual(assignment["a"], assignment["b"])
        self.assertNotEqual(assignment["a"], assignment["c"])

    def test_contextual_type_conflict_needs_more_similarity(self) -> None:
        rows = [article("a", "Acme recalls 10,000 cars over brake defect", "2026-01-01T00:00:00Z"),
                article("b", "Acme posts quarterly profit", "2026-01-01T10:00:00Z")]
        vectors = np.array([[1.0, 0.0], [0.9, np.sqrt(1 - 0.81)]], dtype=np.float32)  # cosine 0.9
        merged = methods.run_contextual(rows, vectors, methods.ContextualParams(floor=0.8, accept=0.85, conflict_margin=0.0))
        blocked = methods.run_contextual(rows, vectors, methods.ContextualParams(floor=0.8, accept=0.85, conflict_margin=1.0))
        self.assertEqual(merged["a"], merged["b"])
        self.assertNotEqual(blocked["a"], blocked["b"])

    def test_contextual_follow_up_needs_corroboration(self) -> None:
        rows = [article("a", "Bridge collapses in river city", "2026-01-01T00:00:00Z", "Commuters hurt in Abuja."),
                article("b", "Storm warning for coastal towns", "2026-01-04T00:00:00Z", "Forecasters expect gales.")]
        vectors = np.array([[1.0, 0.0], [0.95, np.sqrt(1 - 0.95 ** 2)]], dtype=np.float32)
        params = methods.ContextualParams(floor=0.8, accept=0.9, followup_hours=36)
        assignment = methods.run_contextual(rows, vectors, params)
        self.assertNotEqual(assignment["a"], assignment["b"])

    def test_harness_reproduces_nm011_jina_baseline(self) -> None:
        fixture = load_fixture()
        rows = fixture_articles(fixture)
        vectors_path = DEFAULT_FIXTURE.parent / "vectors-jina-v3.npz"
        report = score(fixture, methods.run_persistent(rows, embed_articles(rows, "vectors", str(vectors_path))))
        self.assertEqual((report["precision"], report["recall"]), (0.95, 0.5278))


if __name__ == "__main__":
    unittest.main()
