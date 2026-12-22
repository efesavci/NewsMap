"""NM-020 second pass: first pass equals production, vetoes hold, and nothing else changes."""
import logging
import unittest

import numpy as np

from embedding_service.benchmarks.event_matching import fixture_articles, load_fixture
from embedding_service.events.event_matcher import EventMatcher
from embedding_service.experiments import nm017, secondpass
from embedding_service.experiments.methods import run_persistent
from embedding_service.experiments.secondpass import SecondPassReplay, contradictions, matcher_signals, part_text

logging.getLogger("embedding_service.pipelines.event_pipeline").setLevel(logging.WARNING)


def article(key, title, hour, excerpt=""):
    return {"id": key, "title": title, "excerpt": excerpt, "source": "s", "publishedAt": f"2026-05-01T{hour:02d}:00:00Z"}


def unit(*cosines):
    """Vectors with the given cosine to the first axis, each spread on its own other axis."""
    out = np.zeros((len(cosines), len(cosines) + 1), dtype=np.float32)
    for k, c in enumerate(cosines):
        out[k, 0], out[k, k + 1] = c, np.sqrt(1 - c * c)
    return out


ARTICLES = [article("a", "Dam bursts above Lerida", 1), article("b", "Thousands flee as reservoir wall gives way", 2)]
VECTORS = unit(0.96, 0.96)      # cosine 0.92 between the two


class FirstPassTest(unittest.TestCase):
    def test_replay_without_second_pass_is_production(self):
        for name in ("nm-011", "nm017-tuning"):
            # Read articles and vectors directly: nm017.load also parses aspects, which needs spaCy.
            articles = fixture_articles(load_fixture(nm017.FIXTURES[name]))
            saved = np.load(nm017.VECTORS_DIR / f"{name}-jina-v3.npz")
            general = np.vstack([saved[f"general|{a['id']}"] for a in articles]).astype(np.float32)
            general /= np.linalg.norm(general, axis=1, keepdims=True)
            self.assertEqual(SecondPassReplay(articles, general).run(), run_persistent(articles, general))

    def test_production_defaults_are_unchanged(self):
        self.assertEqual((EventMatcher().threshold, EventMatcher().active_window_hours), (0.82, 336))

    def test_similar_articles_without_shared_headline_words_are_rejected(self):
        s = matcher_signals(*ARTICLES, 0.92)
        self.assertEqual((s["first_pass"], s["lex_title"], s["ent_title"]), (0.0, 0.0, 0.0))
        self.assertLess(s["score"], 0.82)
        self.assertEqual(matcher_signals(*ARTICLES, 0.95)["first_pass"], 0.0)


class SecondPassTest(unittest.TestCase):
    def run_pair(self, p, veto=False, mode="nearest", vectors=VECTORS):
        m = np.array([[1.0, p], [p, 1.0]])
        v = np.array([[False, veto], [veto, False]])
        out = SecondPassReplay(ARTICLES, vectors, m, 0.8, v, mode).run()
        return out["a"] == out["b"]

    def test_attaches_above_threshold_only(self):
        for mode in ("nearest", "best", "mean", "centroid"):
            self.assertTrue(self.run_pair(0.9, mode=mode))
            self.assertFalse(self.run_pair(0.7, mode=mode))

    def test_contradiction_beats_probability(self):
        for mode in ("nearest", "best", "mean", "centroid"):
            self.assertFalse(self.run_pair(0.99, veto=True, mode=mode))

    def test_pairs_below_the_floor_are_never_read(self):
        self.assertFalse(self.run_pair(0.99, vectors=unit(0.8, 0.8)))

    def test_contradictions(self):
        table = {"t_firm_conflict": np.array([1.0, 0, 0, 0]), "country_match": np.array([0.0, -1, 1, 0])}
        out = contradictions(table, [(set(), set()), (set(), set()), ({7.0}, {5.4}), ({7.0}, {7.1})])
        self.assertEqual(out["day"].tolist(), [True, False, False, False])
        self.assertEqual(out["country"].tolist(), [False, True, False, False])
        self.assertEqual(out["magnitude"].tolist(), [False, False, True, False])

    def test_missing_lead_falls_back_to_headline(self):
        self.assertEqual(part_text(ARTICLES[0], "lead"), ARTICLES[0]["title"])
        self.assertEqual(part_text(article("c", "T", 1, "L"), "full"), "T. L")
        self.assertEqual(len(secondpass.rerank_columns()), 12)


if __name__ == "__main__":
    unittest.main()
