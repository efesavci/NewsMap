"""NM-013 hybrid clusterer: persistent parity, identity preservation and consistency checks."""
from __future__ import annotations

import unittest

import numpy as np

from embedding_service.benchmarks.event_matching import DEFAULT_FIXTURE, embed_articles, fixture_articles, load_fixture
from embedding_service.experiments import methods
from embedding_service.experiments.hybrid import HybridClusterer, HybridParams, run_hybrid
from embedding_service.experiments.places import countries
from embedding_service.pipelines.event_pipeline import stable_event_id


def article(article_id: str, title: str, when: str, excerpt: str = "") -> dict:
    return {"id": article_id, "title": title, "publishedAt": when, "source": "test.example", "excerpt": excerpt}


SAME = np.array([[1.0, 0.0]] * 2, dtype=np.float32)


class HybridTest(unittest.TestCase):
    def test_attach_step_alone_equals_production(self) -> None:
        rows = fixture_articles(load_fixture())
        vectors = embed_articles(rows, "vectors", str(DEFAULT_FIXTURE.parent / "vectors-jina-v3.npz"))
        params = HybridParams(merge_floor=1.01, proposer="none", guard_attach=False)
        self.assertEqual(run_hybrid(rows, vectors, params), methods.run_persistent(rows, vectors))

    def test_place_conflict_blocks_lookalike_merge(self) -> None:
        rows = [article("a", "Military helicopter crashes in Somalia", "2026-01-01T00:00:00Z", "Crew killed near Mogadishu."),
                article("b", "Helicopter crashes in Indonesia's Papua", "2026-01-02T00:00:00Z", "Six on board.")]
        clusterer = HybridClusterer(rows, SAME, HybridParams(merge_floor=0.5, strong_cosine=0.9))
        assignment = clusterer.run()
        self.assertNotEqual(assignment["a"], assignment["b"])
        self.assertIn("place", {entry.get("check") for entry in clusterer.log})

    def test_span_limit_blocks_long_chains(self) -> None:
        rows = [article("a", "Dam bursts in valley town", "2026-01-01T00:00:00Z"),
                article("b", "Dam bursts in valley town", "2026-01-05T00:00:00Z")]
        assignment = run_hybrid(rows, SAME, HybridParams(merge_floor=0.5, strong_cosine=0.9, max_span_hours=72))
        self.assertNotEqual(assignment["a"], assignment["b"])

    def test_event_type_conflict_blocks_merge(self) -> None:
        rows = [article("a", "Acme recalls 10,000 cars over brake defect", "2026-01-01T00:00:00Z"),
                article("b", "Acme posts quarterly profit", "2026-01-01T10:00:00Z")]
        assignment = run_hybrid(rows, SAME, HybridParams(merge_floor=0.5, strong_cosine=0.9))
        self.assertNotEqual(assignment["a"], assignment["b"])

    def test_merge_keeps_earliest_id_and_records_alias(self) -> None:
        rows = [article("a", "Flood hits Valencia", "2026-01-01T00:00:00Z", "Spain's east coast under water."),
                article("b", "Valencia flooding closes schools", "2026-01-01T05:00:00Z", "Spain's east coast under water.")]
        vectors = np.array([[1.0, 0.0], [0.7, np.sqrt(0.51)]], dtype=np.float32)  # below the production 0.78 floor
        clusterer = HybridClusterer(rows, vectors, HybridParams(merge_floor=0.6))
        assignment = clusterer.run()
        self.assertEqual(assignment, {"a": stable_event_id("a"), "b": stable_event_id("a")})
        self.assertEqual(clusterer.events[stable_event_id("a")].aliases, [stable_event_id("b")])

    def test_country_mentions(self) -> None:
        self.assertEqual(countries("Somali army helicopter crash"), {"Somalia"})
        self.assertEqual(countries("Rescuers reach Indonesian wreck"), {"Indonesia"})
        self.assertEqual(countries("Cyclone over Indian Ocean"), set())
        self.assertEqual(countries("Tornado damages homes in Paris, Texas"), set())


if __name__ == "__main__":
    unittest.main()
