"""NM-019 fixtures: frozen held-out set, independent of every other set."""
from __future__ import annotations

import hashlib
import json
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NM019 = ROOT / "benchmarks" / "nm-019"
HOLDOUT_SHA256 = "27e7fbac0694d1d975f349eb57a624910fc062b544af2bb5b905557cb2053b5c"
OTHER_SETS = {"nm018-dev": ROOT / "benchmarks" / "nm-018" / "dev.json",
              "nm018-holdout": ROOT / "benchmarks" / "nm-018" / "holdout.json",
              "nm017-tuning": ROOT / "benchmarks" / "nm-017" / "tuning.json",
              "nm017-holdout": ROOT / "benchmarks" / "nm-017" / "holdout.json",
              "nm-011": ROOT / "benchmarks" / "nm-011" / "events.json",
              "nm-013": ROOT / "benchmarks" / "nm-013" / "tuning.json"}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def articles(fixture: dict) -> list[dict]:
    return [a for event in fixture["events"] for a in event["articles"]]


class FixtureTest(unittest.TestCase):
    def test_holdout_is_frozen(self) -> None:
        digest = hashlib.sha256((NM019 / "holdout.json").read_bytes()).hexdigest()
        self.assertEqual(digest, HOLDOUT_SHA256, "holdout.json is frozen; add tuning data to tuning.json instead")

    def test_no_shared_ids_or_headlines_with_any_other_set(self) -> None:
        sets = {"nm019-tuning": load(NM019 / "tuning.json"), "nm019-holdout": load(NM019 / "holdout.json")}
        sets |= {name: load(path) for name, path in OTHER_SETS.items()}
        seen_ids, seen_titles = {}, {}
        for name, fixture in sets.items():
            for article in articles(fixture):
                self.assertNotIn(article["id"], seen_ids, f"{article['id']} in {name} and {seen_ids.get(article['id'])}")
                self.assertNotIn(article["title"].lower(), seen_titles, article["title"])
                seen_ids[article["id"]] = name
                seen_titles[article["title"].lower()] = name

    def test_holdout_shares_no_month_or_family_with_any_training_set(self) -> None:
        hold = load(NM019 / "holdout.json")
        months = {a["publishedAt"][:7] for a in articles(hold)}
        families = {e["family"] for e in hold["events"]} - {"singleton"}
        for path in [NM019 / "tuning.json", *OTHER_SETS.values()]:
            other = load(path)
            self.assertFalse(months & {a["publishedAt"][:7] for a in articles(other)}, path.name)
            self.assertFalse(families & {e.get("family") for e in other["events"]}, path.name)

    def test_annotations(self) -> None:
        for name in ("tuning", "holdout"):
            fixture = load(NM019 / f"{name}.json")
            keys = {e["key"] for e in fixture["events"]}
            for relation in fixture["related"]:
                self.assertIn(relation["a"], keys)
                self.assertIn(relation["b"], keys)
            for event in fixture["events"]:
                gold = event["gold"]
                self.assertEqual(set(gold), {"action", "agents", "targets", "countries", "date"})
                day = date.fromisoformat(gold["date"])
                for article in event["articles"]:
                    published = date.fromisoformat(article["publishedAt"][:10])
                    # previews up to five days ahead, reports up to seven days late
                    self.assertLessEqual(abs((published - day).days), 7, article["id"])
                    self.assertTrue(article["source"].endswith(".example"), article["id"])


if __name__ == "__main__":
    unittest.main()
