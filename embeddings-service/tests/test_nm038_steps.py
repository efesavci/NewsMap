"""NM-038: the replay equals the live pipeline, each signal reads what it says, and frozen files stay frozen."""
import hashlib
import json
import unittest
from pathlib import Path

from embedding_service.experiments import nm033, nm038, steps
from embedding_service.experiments.methods import run_persistent
from embedding_service.experiments.steps import SIGNALS, Settings, read, refuses, step_reason

ALL = Settings(phase=0, repeat=6, day=1, toll=0.6, wave=36)


def reason(first: tuple[str, str], later: tuple[str, str], settings: Settings = ALL, leads=("", "")) -> str | None:
    return step_reason(read(first[0], leads[0], first[1]), read(later[0], leads[1], later[1]), settings)


class ReplayTest(unittest.TestCase):
    def test_same_groups_as_the_live_pipeline(self):
        for name in ("nm-020", "nm-026", "nm-017 tuning"):
            articles, vectors = nm038.load_public(*(nm038.BENCH / p for p in nm038.SEEN[name]))
            self.assertEqual(nm033.joined(nm038.replay(articles, vectors)), nm033.joined(run_persistent(articles, vectors)), name)

    def test_a_check_with_every_signal_off_changes_nothing(self):
        articles, vectors = nm038.load_public(*(nm038.BENCH / p for p in nm038.SEEN["nm-020"]))
        off = Settings(**{s: None for s in SIGNALS})
        self.assertEqual(nm038.replay(articles, vectors, off), nm038.replay(articles, vectors))


class SignalTest(unittest.TestCase):
    def test_illness_then_death_then_funeral(self):
        ill, dead, buried = (("King Aldo in critical condition", "2026-05-01T08:00:00Z"), ("King Aldo dies at 84", "2026-05-02T08:00:00Z"),
                             ("Thousands line streets for King Aldo's funeral", "2026-05-09T08:00:00Z"))
        self.assertEqual(reason(ill, dead), "phase")
        self.assertEqual(reason(dead, buried), "phase")
        self.assertIsNone(reason(dead, ("Former king Aldo has died", "2026-05-02T09:00:00Z")))

    def test_plan_then_start(self):
        self.assertEqual(reason(("Lisbon to ban diesel cars", "2026-05-01T08:00:00Z"), ("Lisbon diesel car ban takes effect", "2026-05-04T08:00:00Z")), "phase")

    def test_attack_then_arrest_but_background_is_ignored(self):
        attack = ("Gunmen kill four at Quito market", "2026-05-01T08:00:00Z")
        self.assertEqual(reason(attack, ("Quito police arrest two suspects", "2026-05-01T20:00:00Z")), "phase")
        self.assertIsNone(reason(attack, ("Four killed in Quito following arrest of gang leader", "2026-05-01T09:00:00Z")))

    def test_second_attack_and_far_apart_attacks(self):
        first = ("Missile strike hits Odesa port", "2026-05-01T08:00:00Z")
        self.assertEqual(reason(first, ("Odesa port hit again", "2026-05-02T08:00:00Z")), "repeat")
        self.assertEqual(reason(first, ("Drones strike Odesa port", "2026-05-04T08:00:00Z")), "wave")
        self.assertIsNone(reason(first, ("Drones strike Odesa port", "2026-05-01T12:00:00Z")))
        self.assertIsNone(reason(first, ("Death toll of Odesa strike rises to nine", "2026-05-04T08:00:00Z")))

    def test_stated_days_and_falling_toll(self):
        a, b = ("Blast at Lima depot", "2026-05-05T08:00:00Z"), ("Explosion at Lima depot", "2026-05-07T08:00:00Z")
        self.assertEqual(reason(a, b, leads=("A blast hit a depot on Monday.", "A blast hit a depot on Wednesday.")), "day")
        self.assertIsNone(reason(a, b, leads=("A blast hit a depot on Monday.", "A blast hit a depot on Monday.")))
        self.assertEqual(reason(("Flood kills 40 in Hue", "2026-05-01T08:00:00Z"), ("Flood kills 5 in Hue", "2026-05-02T08:00:00Z")), "toll")
        self.assertIsNone(reason(("Flood kills 5 in Hue", "2026-05-01T08:00:00Z"), ("Flood kills 40 in Hue", "2026-05-02T08:00:00Z")))

    def test_share_of_conflicting_reports(self):
        old = [read("King Aldo in critical condition", "", "2026-05-01T08:00:00Z")] * 1 + [read("King Aldo dies at 84", "", "2026-05-02T08:00:00Z")] * 2
        new = read("King Aldo has died", "", "2026-05-02T09:00:00Z")
        self.assertFalse(refuses(new, old, ALL))
        self.assertTrue(refuses(new, old[:1], ALL))


class ScoreTest(unittest.TestCase):
    def test_counts_and_unclear_pairs(self):
        labels = {("a", "b"): "same", ("a", "c"): "next-step", ("b", "c"): "unclear", ("c", "d"): "same"}
        together = {"a": "1", "b": "1", "c": "1", "d": "2"}
        c = nm038.counts(together, nm038.resolve(labels, None))
        self.assertEqual((c["tp"], c["nextStep"], c["same"], c["unlabelled"]), (1, 1, 2, 1))
        self.assertEqual(nm038.rates(c)["precision"], 0.5)
        self.assertEqual(nm038.counts(together, nm038.resolve(labels, "same"))["tp"], 2)
        self.assertEqual(nm038.mixed_events(together, labels), 1)

    def test_kappa(self):
        one = {(str(i), "x"): v for i, v in enumerate(["same", "same", "next-step", "next-step"])}
        self.assertEqual(nm038.kappa(one, one)["kappa"], 1.0)
        self.assertEqual(nm038.kappa(one, one | {("0", "x"): "next-step"})["agreement"], 0.75)


@unittest.skipUnless(nm038.FROZEN.exists(), "not frozen yet")
class FrozenTest(unittest.TestCase):
    def test_code_and_settings_unchanged_since_freeze(self):
        pinned = json.loads((nm038.HERE / "hashes.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(nm038.FROZEN.read_text(encoding="utf-8"))["stepsSha256"], hashlib.sha256(Path(steps.__file__).read_bytes()).hexdigest())
        for name, digest in pinned.items():
            self.assertEqual(hashlib.sha256((nm038.HERE / name).read_bytes()).hexdigest(), digest, name)


@unittest.skipUnless(nm038.FRESH.exists(), "targeted set not collected yet")
class TargetedSetTest(unittest.TestCase):
    def setUp(self):
        self.events = json.loads(nm038.FRESH.read_text(encoding="utf-8"))["events"]

    def test_well_formed(self):
        articles = [a for e in self.events for a in e["articles"]]
        self.assertEqual(len({a["id"] for a in articles}), len(articles))
        self.assertEqual(len({a["url"] for a in articles}), len(articles))
        self.assertEqual(len({e["key"] for e in self.events}), len(self.events))

    def test_six_stories_with_two_steps_per_case(self):
        stories: dict[str, dict[str, int]] = {}
        for e in self.events:
            stories.setdefault(e["case"], {}).setdefault(e["family"], 0)
            stories[e["case"]][e["family"]] += 1
        self.assertEqual(set(stories), {"conflict", "decision", "illness-death", "same-place"})
        for case, families in stories.items():
            self.assertGreaterEqual(len(families), 6, case)
            self.assertGreaterEqual(min(families.values()), 2, case)

    def test_no_report_from_an_earlier_set(self):
        urls = {a["url"] for e in self.events for a in e["articles"]}
        for path in ("nm-020/real.json", "nm-021/fresh.json", "nm-026/fresh.json", "nm-030/fresh.json"):
            if (nm038.BENCH / path).exists():
                old = json.loads((nm038.BENCH / path).read_text(encoding="utf-8"))
                self.assertFalse(urls & {a.get("url") for e in old["events"] for a in e["articles"]}, path)


if __name__ == "__main__":
    unittest.main()
