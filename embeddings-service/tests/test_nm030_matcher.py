"""NM-030: the fresh set stays frozen, candidate generation is NM-019's, and only the publication gap in the gate changes."""
import hashlib
import json
import unittest
from collections import Counter
from unittest import mock

import numpy as np

from embedding_service.experiments import nm017, nm021, nm026, nm030
from embedding_service.experiments.nm030 import Setting

FRESH_SHA256 = "e968c1bb5fb09bcf04b434b1165e86f2205cd46a4cf41259e07b5f694bdc89d8"


class FreshFixtureTest(unittest.TestCase):
    def setUp(self):
        self.raw = json.loads(nm030.FRESH.read_text(encoding="utf-8"))
        self.articles = [a for e in self.raw["events"] for a in e["articles"]]

    def test_unchanged_since_freeze(self):
        self.assertEqual(hashlib.sha256(nm030.FRESH.read_bytes()).hexdigest(), FRESH_SHA256)

    def test_well_formed(self):
        keys = {e["key"] for e in self.raw["events"]}
        self.assertEqual((len(keys), len(self.articles)), (72, 226))
        self.assertEqual(max(Counter(a["id"] for a in self.articles).values()), 1)
        self.assertEqual(max(Counter(a["url"] for a in self.articles).values()), 1)
        self.assertTrue(all(r["a"] in keys and r["b"] in keys for r in self.raw["related"]))
        for e in self.raw["events"]:
            self.assertTrue(e["labelSource"].startswith("https://en.wikipedia.org/wiki/"))
            self.assertLessEqual(len(e["articles"]), 8)
            self.assertFalse(e.get("repeated") and e.get("followUp"))
            for a in e["articles"]:
                self.assertEqual(a["leadKind"] == "none", not a["excerpt"])
                self.assertIn((np.datetime64(a["publishedAt"][:10]) - np.datetime64(e["startDate"])).astype(int), range(4), a["id"])

    def test_repeated_events_and_follow_ups_belong_to_a_story_with_several_events(self):
        stories = Counter(e["family"] for e in self.raw["events"])
        marked = [e for e in self.raw["events"] if e.get("repeated") or e.get("followUp")]
        self.assertEqual(Counter("repeated" if e.get("repeated") else "followUp" for e in marked), {"repeated": 40, "followUp": 20})
        self.assertTrue(all(stories[e["family"]] > 1 for e in marked))

    def test_no_report_shared_with_older_real_sets(self):
        urls = {a["url"] for a in self.articles}
        for path in ("nm-020/real.json", "nm-021/fresh.json", "nm-026/fresh.json"):
            old = json.loads((nm030.ROOT / "benchmarks" / path).read_text(encoding="utf-8"))
            self.assertFalse(urls & {a["url"] for e in old["events"] for a in e["articles"]})


def small() -> nm030.Data:
    """Three reports of one quake: 0, 20 and 40 hours in. The last pair shares nothing specific."""
    titles = ["Quake kills 12 in Arequipa, Peru", "Peru quake kills 12 people in Arequipa", "Arequipa hit by quake again"]
    times = ("2026-01-01T00:00:00Z", "2026-01-01T20:00:00Z", "2026-01-02T16:00:00Z")
    articles = [{"id": str(k), "title": t, "excerpt": "", "publishedAt": w, "gold": "quake"} for k, (t, w) in enumerate(zip(titles, times))]
    pairs = np.array([(0, 1), (0, 2), (1, 2)])
    table = {c: np.zeros(3) for c in nm030.BASE_COLUMNS} | {"log_hours_apart18": np.log1p([20.0, 40.0, 20.0])}
    table[nm030.GAP] = table["log_hours_apart18"].copy()
    v = np.array([[1, 0.1], [1, 0.15], [1, 0.2]])
    links = {r: np.zeros((3, 3), dtype=np.int16) for r in nm026.ROUTES}
    return nm030.Data(nm017.Fixture("small", {}, articles, [], None, []), v / np.linalg.norm(v, axis=1, keepdims=True), pairs, np.full(3, 2), table, links,
                      np.array([True, True, False]), np.array([False, True, True]), np.zeros(3, dtype=bool))


class GapTest(unittest.TestCase):
    def gap(self, s, d=None):
        return nm030.matrix(d or small(), s)[:, nm030.BASE_COLUMNS.index(nm030.GAP)] == 0

    def test_nm019_reads_every_gap(self):
        self.assertFalse(self.gap(Setting()).any())

    def test_limit_and_guards(self):
        self.assertEqual(self.gap(Setting(limit=24)).tolist(), [True, False, True])
        self.assertEqual(self.gap(Setting(limit=48)).tolist(), [True, True, True])
        self.assertEqual(self.gap(Setting(limit=48, shared=True)).tolist(), [True, True, False])
        self.assertEqual(self.gap(Setting(limit=48, repeats=True)).tolist(), [True, False, False])

    def test_two_firm_days_are_never_forgiven(self):
        d = small()
        d.conflict[0] = True
        self.assertFalse(self.gap(Setting(limit=48), d)[0])

    def test_only_the_gap_column_changes(self):
        d = small()
        changed = np.flatnonzero((nm030.matrix(d, Setting()) != nm030.matrix(d, Setting(limit=48))).any(axis=0))
        self.assertEqual([nm030.BASE_COLUMNS[k] for k in changed], [nm030.GAP])
        self.assertEqual(nm030.matrix(d, Setting(column=False)).shape[1], len(nm030.BASE_COLUMNS) - 1)

    def test_repeat_words(self):
        for title in ("Crimea bridge has been attacked again", "Third school attack in a week", "Strong aftershock hits Malatya"):
            self.assertTrue(nm030.REPEAT.search(title), title)
        self.assertFalse(nm030.REPEAT.search("Quake kills 12 in Arequipa"))


class MatcherTest(unittest.TestCase):
    def test_nm019_setting_gives_nm019_decisions(self):
        d = small()
        row, params, gate = nm026.matcher()
        self.assertEqual((Setting().gate, tuple(row.columns)), (gate, nm030.BASE_COLUMNS))
        p = nm030.nm019_weights().proba(nm030.matrix(d, Setting()))
        np.testing.assert_allclose(p, row.proba("small", d))
        p_same = nm030.same(d, p)
        self.assertEqual(nm030.replay(d, p_same, gate)[0], nm017.AspectGatedHybrid(d.fixture.articles, d.general, params, p_same, gate).run())

    def test_the_gate_decides_and_candidates_stay_at_nm019s_floor(self):
        d = small()
        d.general = np.array([[1.0, 0.0], [0.8, 0.6], [0.6, 0.8]])      # first pair: cosine 0.80, below the merge floor
        everyone = np.ones((3, 3))
        self.assertEqual(len(set(nm030.replay(d, everyone, 0.5)[0].values())), 2)
        self.assertEqual(len(set(nm030.replay(d, np.eye(3), 0.5)[0].values())), 3)


class FreezeTest(unittest.TestCase):
    def test_limit_then_f1_then_false_merges(self):
        rows = [{"meanF1": f, "falseMergePairs": m} for f, m in ((0.9, 23), (0.7, 22), (0.7, 20), (0.6, 0))]
        self.assertIs(nm030.choose(rows, 22), rows[2])
        self.assertIs(nm030.choose(rows[:1], 22), rows[0])

    def test_scoring_needs_the_freeze(self):
        with mock.patch.object(nm030, "FROZEN", nm030.DIR / "missing.json"), self.assertRaises(SystemExit):
            nm030.require_frozen()

    @unittest.skipUnless(nm030.FROZEN.exists(), "not frozen yet")
    def test_frozen_file_keeps_candidates_and_the_baseline(self):
        frozen = nm030.require_frozen()
        entry = json.loads(nm021.FROZEN.read_text(encoding="utf-8"))["rows"][nm021.BASELINE]
        self.assertEqual(frozen["matcher"], entry["params"])
        self.assertEqual(nm030.setting(frozen["arms"]["NM-019"]), Setting())
        self.assertEqual(frozen["arms"]["NM-019"]["weights"], nm030.nm019_weights().dump())
        self.assertNotEqual(frozen["candidate"], "NM-019")


if __name__ == "__main__":
    unittest.main()
