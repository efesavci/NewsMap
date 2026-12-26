"""NM-026: the fresh set stays frozen, only candidate generation varies, and the choice rule does what PROTOCOL.md says."""
import hashlib
import json
import unittest
from collections import Counter
from unittest import mock

import numpy as np

from embedding_service.experiments import nm017, nm021, nm026
from embedding_service.experiments.nm026 import Data, Generator

FRESH_SHA256 = "ffa51d3171954b5a4909099b12b9fca15a43ce612c09d72d4d9131c4bf847173"


class FreshFixtureTest(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(nm026.FRESH.read_text(encoding="utf-8"))
        self.articles = [a for e in self.raw["events"] for a in e["articles"]]

    def test_unchanged_since_freeze(self):
        self.assertEqual(hashlib.sha256(nm026.FRESH.read_bytes()).hexdigest(), FRESH_SHA256)

    def test_well_formed(self):
        keys = {e["key"] for e in self.raw["events"]}
        self.assertEqual(len(keys), len(self.raw["events"]))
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

    def test_repeated_places_have_several_events(self):
        families = Counter(e["family"] for e in self.raw["events"] if e.get("repeatedPlace"))
        self.assertGreaterEqual(len(families), 5)
        self.assertGreaterEqual(min(families.values()), 2)

    def test_no_report_shared_with_older_real_sets(self):
        urls = {a["url"] for a in self.articles}
        for path in ("nm-020/real.json", "nm-021/fresh.json"):
            old = json.loads((nm026.ROOT / "benchmarks" / path).read_text(encoding="utf-8"))
            self.assertFalse(urls & {a["url"] for e in old["events"] for a in e["articles"]})


def small() -> Data:
    """Four Peru quake reports, the last far from the others in cosine, and an unrelated strike."""
    titles = ["Quake kills 12 in Arequipa, Peru", "Peru quake kills 12 people in Arequipa", "Arequipa quake: 12 dead in Peru",
              "Peru mourns Arequipa quake dead", "Strike closes Lisbon port"]
    articles = [{"id": str(k), "title": t, "excerpt": "", "publishedAt": f"2026-01-01T0{k}:00:00Z", "gold": "strike" if k == 4 else "quake"}
                for k, t in enumerate(titles)]
    v = np.array([[1, 0.1, 0], [1, 0.15, 0], [1, 0.3, 0], [1, 1.2, 0], [0, 0, 1.0]])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    links = {r: np.zeros((5, 5), dtype=np.int16) for r in nm026.ROUTES}
    links["place"][:4, :4] = 1
    links["headline"][0, 3] = links["headline"][3, 0] = 1
    return Data(nm017.Fixture("small", {}, articles, [], None, []), v, np.full((5, 5), 0.9), links)


class CandidateHybridTest(unittest.TestCase):
    def test_nm019_floor_gives_nm019_decisions(self):
        d = small()
        _, params, gate = nm026.matcher()
        assignment, _ = nm026.replay(d, Generator(params.merge_floor))
        self.assertEqual(assignment, nm017.AspectGatedHybrid(d.fixture.articles, d.general, params, d.same, gate).run())
        self.assertEqual(len(set(assignment.values())), 3)

    def test_a_lower_floor_and_a_route_both_reach_the_far_report(self):
        for g in (Generator(0.7), Generator(0.847, ("place",)), Generator(0.847, ("headline",), terms=1)):
            self.assertEqual(len(set(nm026.replay(small(), g)[0].values())), 2, g.label())

    def test_route_floor_and_term_count_hold_a_link_back(self):
        for g in (Generator(0.847, ("place",), 0.9), Generator(0.847, ("headline",), terms=2)):
            self.assertEqual(len(set(nm026.replay(small(), g)[0].values())), 3, g.label())

    def test_the_gate_still_decides(self):
        d = small()
        d.same[3, :] = d.same[:, 3] = 0.1
        assignment, run = nm026.replay(d, Generator(-1.0))
        self.assertEqual(len(set(assignment.values())), 3)
        self.assertEqual(nm026.fate(run.history[0, 3]), ("proposed, rejected", "aspect"))

    def test_distinctive_terms_skip_event_words_countries_and_numbers(self):
        self.assertEqual(nm026.distinctive_terms("Earthquake kills 12 in Moquegua, Peru"), {"moquegua"})


class FreezeTest(unittest.TestCase):
    def rows(self, *values):
        return [{"meanF1": f, "falseMergePairs": m, "candidateRecall": c, "eventPairsPerArticle": e} for f, m, c, e in values]

    def test_limit_then_f1_then_candidate_recall_then_cost(self):
        rows = self.rows((0.9, 8, 1.0, 1), (0.7, 7, 0.8, 1), (0.7, 7, 0.9, 3), (0.7, 7, 0.9, 2))
        self.assertIs(nm026.choose(rows, 7), rows[3])

    def test_scoring_needs_the_freeze(self):
        with mock.patch.object(nm026, "FROZEN", nm026.DIR / "missing.json"), self.assertRaises(SystemExit):
            nm026.require_frozen()

    @unittest.skipUnless(nm026.FROZEN.exists(), "not frozen yet")
    def test_frozen_matcher_is_nm019(self):
        frozen = nm026.require_frozen()
        entry = json.loads(nm021.FROZEN.read_text(encoding="utf-8"))["rows"][nm021.BASELINE]
        self.assertEqual((frozen["matcher"], frozen["gate"]), (entry["params"], entry["gate"]))
        self.assertIn(frozen["candidate"], ("lower threshold", "extra routes"))


if __name__ == "__main__":
    unittest.main()
