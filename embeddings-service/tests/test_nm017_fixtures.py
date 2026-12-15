"""NM-017 fixtures: frozen held-out set, no leakage between sets, consistent labels and dates."""
from __future__ import annotations

import hashlib
import json
import re
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NM017 = ROOT / "benchmarks" / "nm-017"
HOLDOUT_SHA256 = "ea7f234363c2ab5aa68a78eb18fe3c4146abb1995b2bacbd6c8422e9d56406fd"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def articles(fixture: dict) -> list[dict]:
    return [a for event in fixture["events"] for a in event["articles"]]


class FixtureTest(unittest.TestCase):
    def test_holdout_is_frozen(self) -> None:
        digest = hashlib.sha256((NM017 / "holdout.json").read_bytes()).hexdigest()
        self.assertEqual(digest, HOLDOUT_SHA256, "holdout.json is frozen; tune on tuning.json instead")

    def test_no_shared_ids_or_headlines_across_sets(self) -> None:
        sets = {"tuning": load(NM017 / "tuning.json"), "holdout": load(NM017 / "holdout.json"),
                "nm-011": load(ROOT / "benchmarks" / "nm-011" / "events.json"),
                "nm-013": load(ROOT / "benchmarks" / "nm-013" / "tuning.json")}
        seen_ids, seen_titles = {}, {}
        for name, fixture in sets.items():
            for article in articles(fixture):
                self.assertNotIn(article["id"], seen_ids, f"{article['id']} in {name} and {seen_ids.get(article['id'])}")
                self.assertNotIn(article["title"].lower(), seen_titles, article["title"])
                seen_ids[article["id"]] = name
                seen_titles[article["title"].lower()] = name

    def test_labels_and_annotations(self) -> None:
        for name in ("tuning", "holdout"):
            fixture = load(NM017 / f"{name}.json")
            keys = {e["key"] for e in fixture["events"]}
            for relation in fixture["related"]:
                self.assertIn(relation["a"], keys)
                self.assertIn(relation["b"], keys)
            for event in fixture["events"]:
                self.assertEqual(set(event["gold"]), {"action", "agents", "targets", "countries", "date"})
                if event["family"] == "singleton":
                    self.assertEqual(len(event["articles"]), 1)
            hard = [e for e in fixture["events"] if e["family"] != "singleton"]
            families = {e["family"] for e in hard}
            self.assertGreaterEqual(len(families), 10, "each set needs many look-alike families")

    def test_weekday_mentions_point_back_at_most_six_days(self) -> None:
        for name in ("tuning", "holdout"):
            for article in articles(load(NM017 / f"{name}.json")):
                published = datetime.fromisoformat(article["publishedAt"].replace("Z", "+00:00"))
                for day in re.findall("|".join(WEEKDAYS), article["title"] + " " + article["excerpt"]):
                    back = (published.weekday() - WEEKDAYS.index(day)) % 7
                    self.assertLessEqual(back, 6, article["id"])


if __name__ == "__main__":
    unittest.main()
