"""NM-021: the fresh set stays frozen, the choice rule and the pair metrics do what PROTOCOL.md says."""
import hashlib
import json
import unittest
from collections import Counter
from unittest import mock

import numpy as np

from embedding_service.experiments import nm017, nm021
from embedding_service.experiments.hybrid import HybridParams

FRESH_SHA256 = "8900e1d5b1da8de3a2612a420ed7b20e8a9a81c129eac0b1efb867d32cd78ebe"


class FreshFixtureTest(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(nm021.FRESH.read_text(encoding="utf-8"))
        self.articles = [a for e in self.raw["events"] for a in e["articles"]]

    def test_unchanged_since_freeze(self):
        self.assertEqual(hashlib.sha256(nm021.FRESH.read_bytes()).hexdigest(), FRESH_SHA256)

    def test_well_formed(self):
        keys = {e["key"] for e in self.raw["events"]}
        self.assertEqual(max(Counter(a["id"] for a in self.articles).values()), 1)
        self.assertEqual(max(Counter(a["url"] for a in self.articles).values()), 1)
        self.assertTrue(all(r["a"] in keys and r["b"] in keys for r in self.raw["related"]))
        for e in self.raw["events"]:
            self.assertTrue(e["labelSource"].startswith("https://en.wikipedia.org/wiki/"))
            self.assertLessEqual(len(e["articles"]), 8)
            for a in e["articles"]:
                self.assertEqual(a["leadKind"] == "none", not a["excerpt"])
                days = (np.datetime64(a["publishedAt"][:10]) - np.datetime64(e["startDate"])).astype(int)
                self.assertTrue(0 <= days <= 3 or (days == -1 and a["timeKnown"]), a["id"])

    def test_no_story_shared_with_the_older_real_set(self):
        old = json.loads((nm021.ROOT / "benchmarks/nm-020/real.json").read_text(encoding="utf-8"))
        old_articles = [a for e in old["events"] for a in e["articles"]]
        self.assertFalse({a["url"] for a in old_articles} & {a["url"] for a in self.articles})
        self.assertLess(max(a["publishedAt"] for a in old_articles), min(a["publishedAt"] for a in self.articles))


class ChoiceTest(unittest.TestCase):
    def test_false_merge_limit_comes_before_f1(self):
        rows = {nm021.BASELINE: {"meanF1": 0.7, "falseMergePairs": 3}, "fixtures | none": {"meanF1": 0.99, "falseMergePairs": 0},
                "nm019 | NLI": {"meanF1": 0.9, "falseMergePairs": 4}, "nm019 | MiniLM": {"meanF1": 0.8, "falseMergePairs": 3}}
        self.assertEqual(nm021.choose(rows)[0], "nm019 | MiniLM")

    def test_fewest_false_merges_when_none_qualifies(self):
        rows = {nm021.BASELINE: {"meanF1": 0.7, "falseMergePairs": 0},
                "nm019 | NLI": {"meanF1": 0.9, "falseMergePairs": 4}, "nm019 | MiniLM": {"meanF1": 0.8, "falseMergePairs": 2}}
        self.assertEqual(nm021.choose(rows)[0], "nm019 | MiniLM")

    def test_held_out_sets_need_the_freeze(self):
        with mock.patch.object(nm021, "FROZEN", nm021.DIR / "missing.json"), self.assertRaises(SystemExit):
            nm021.require_frozen()


class FrozenRowTest(unittest.TestCase):
    def test_frozen_weights_give_the_classifier_probabilities(self):
        rng = np.random.default_rng(1)
        names = nm021.row_columns("NLI")
        x, y = rng.normal(size=(90, len(names))), np.arange(90) % 3
        model = nm017.make_classifier(0.1).fit(x, y)
        row = nm021.Row("nm019 | NLI", names, model, 0.1, {})
        data = nm021.Data(None, None, None, y, y, {c: x[:, k] for k, c in enumerate(names)})
        frozen = nm021.FrozenRow(row.name, row.weights())
        np.testing.assert_allclose(frozen.proba("x", data), row.proba("x", data), atol=1e-3)


class MetricsTest(unittest.TestCase):
    articles = [{"id": i, "gold": g} for i, g in (("a", "x"), ("b", "x"), ("c", "x"), ("d", "y"), ("e", "y"))]

    def test_pair_metrics(self):
        m = nm021.pair_metrics(self.articles, {"a": "1", "b": "1", "c": "2", "d": "1", "e": "3"})
        self.assertEqual((m["falseMergePairs"], m["falseSplitPairs"], m["eventsJoined"]), (2, 3, ["x+y"]))
        self.assertAlmostEqual(m["precision"], 1 / 3, places=3)
        self.assertAlmostEqual(m["recall"], 1 / 4, places=3)

    def test_bootstrap_of_equal_assignments_is_zero(self):
        same = {a["id"]: a["gold"] for a in self.articles}
        self.assertEqual(nm021.bootstrap(self.articles, same, same, 50)["f1"], [0.0, 0.0])

    def test_bootstrap_sees_a_split(self):
        good = {a["id"]: a["gold"] for a in self.articles}
        self.assertLess(nm021.bootstrap(self.articles, {a["id"]: a["id"] for a in self.articles}, good, 50)["f1"][1], 0)


class CountingHybridTest(unittest.TestCase):
    def test_same_decisions_as_the_nm019_gate(self):
        texts = [("Quake kills 12 in Peru", 0), ("Peru quake kills 12 people", 1), ("Peru quake: 12 dead in Lima", 2), ("Strike closes Lisbon port", 3)]
        articles = [{"id": str(k), "title": t, "excerpt": "", "publishedAt": f"2026-01-01T0{h}:00:00Z"} for k, (t, h) in enumerate(texts)]
        v = np.array([[1, 0.1, 0], [1, 0.15, 0], [1, 0.3, 0], [0, 0, 1.0]])
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        p = np.full((4, 4), 0.9)
        p[2, :] = p[:, 2] = 0.1
        args = (articles, v, HybridParams(0.85), p, 0.5)
        counting = nm021.CountingHybrid(*args)
        self.assertEqual(counting.run(), nm017.AspectGatedHybrid(*args).run())
        self.assertIn((0, 1), counting.read)
        self.assertNotIn((0, 3), counting.read)


if __name__ == "__main__":
    unittest.main()
