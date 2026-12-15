"""NM-018 fixtures: frozen held-out set, no overlap with other sets, consistent annotations."""
from __future__ import annotations

import hashlib
import json
import re
import unittest
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NM018 = ROOT / "benchmarks" / "nm-018"
HOLDOUT_SHA256 = "cc574f0ae07bb7b972f486553c25e49d18c354363b63fddac1c86923a803a891"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def articles(fixture: dict) -> list[dict]:
    return [a for event in fixture["events"] for a in event["articles"]]


class FixtureTest(unittest.TestCase):
    def test_holdout_is_frozen(self) -> None:
        digest = hashlib.sha256((NM018 / "holdout.json").read_bytes()).hexdigest()
        self.assertEqual(digest, HOLDOUT_SHA256, "holdout.json is frozen; develop on dev.json instead")

    def test_no_shared_ids_or_headlines_with_any_other_set(self) -> None:
        sets = {"nm018-dev": load(NM018 / "dev.json"), "nm018-holdout": load(NM018 / "holdout.json"),
                "nm017-tuning": load(ROOT / "benchmarks" / "nm-017" / "tuning.json"),
                "nm017-holdout": load(ROOT / "benchmarks" / "nm-017" / "holdout.json"),
                "nm-011": load(ROOT / "benchmarks" / "nm-011" / "events.json"),
                "nm-013": load(ROOT / "benchmarks" / "nm-013" / "tuning.json")}
        seen_ids, seen_titles = {}, {}
        for name, fixture in sets.items():
            for article in articles(fixture):
                self.assertNotIn(article["id"], seen_ids, f"{article['id']} in {name} and {seen_ids.get(article['id'])}")
                self.assertNotIn(article["title"].lower(), seen_titles, article["title"])
                seen_ids[article["id"]] = name
                seen_titles[article["title"].lower()] = name

    def test_holdout_shares_no_family_or_month_with_development_sets(self) -> None:
        hold = load(NM018 / "holdout.json")
        months = {a["publishedAt"][:7] for a in articles(hold)}
        families = {e["family"] for e in hold["events"]} - {"singleton"}
        for path in (NM018 / "dev.json", ROOT / "benchmarks" / "nm-017" / "tuning.json"):
            other = load(path)
            self.assertFalse(months & {a["publishedAt"][:7] for a in articles(other)}, path.name)
            self.assertFalse(families & {e["family"] for e in other["events"]}, path.name)

    def test_annotations(self) -> None:
        for name in ("dev", "holdout"):
            fixture = load(NM018 / f"{name}.json")
            keys = {e["key"] for e in fixture["events"]}
            for relation in fixture["related"]:
                self.assertIn(relation["a"], keys)
                self.assertIn(relation["b"], keys)
            for event in fixture["events"]:
                self.assertEqual(set(event["gold"]), {"action", "agents", "targets", "countries", "date"})
                date.fromisoformat(event["gold"]["date"])
                for article in event["articles"]:
                    ann = article["annotation"]
                    self.assertEqual(set(ann), {"agents", "targets", "references"})
                    for role in ("agents", "targets"):
                        for entry in ann[role]:
                            self.assertTrue(entry and all(isinstance(x, str) and x for x in entry))
                    for ref in ann["references"]:
                        self.assertRegex(ref, r"^\d{4}(-\d{2}(-\d{2})?)?$")
                        self.assertNotEqual(ref, event["gold"]["date"], "the event's own date is not a reference")

    def test_weekdays_agree_with_gold_dates(self) -> None:
        """A weekday named next to "on" must be the gold day's weekday, the day after (a rescue or
        recovery of the same incident), the publication day ("said on Tuesday") or a referenced date."""
        for name in ("dev", "holdout"):
            for event in load(NM018 / f"{name}.json")["events"]:
                gold = date.fromisoformat(event["gold"]["date"])
                for article in event["articles"]:
                    text = article["title"] + " " + article["excerpt"]
                    refs = {date.fromisoformat(r) for r in article["annotation"]["references"] if len(r) == 10}
                    published = datetime.fromisoformat(article["publishedAt"].replace("Z", "+00:00")).date()
                    for match in re.finditer(r"\bon (" + "|".join(WEEKDAYS) + r")\b", text):
                        weekdays = {gold.weekday(), (gold.weekday() + 1) % 7, published.weekday()} | {
                            r.weekday() for r in refs}
                        self.assertIn(WEEKDAYS.index(match.group(1)), weekdays, f"{article['id']}: {match.group(0)}")
                    self.assertLessEqual(abs((published - gold).days), 6, article["id"])


if __name__ == "__main__":
    unittest.main()
