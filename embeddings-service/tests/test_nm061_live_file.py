"""The live file leaves out events archived a while ago. The database keeps them."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from embedding_service.cli.match_events import build_parser
from embedding_service.events.event_store import EventStore


class LiveFileTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.now = datetime.now(timezone.utc)
        self.store = EventStore(str(self.folder / "events.db"))
        self.addCleanup(self.store.close)
        for name, days in (("active", 0), ("dormant", 5), ("archived", 20)):
            published = (self.now - timedelta(days=days)).isoformat()
            self.store.create_event(event_id=name, vector=np.ones(4), article=dict(
                article_id=f"article-{name}", title=name, source="example.test", publish_time=published))
        self.store.refresh_lifecycle(reference_time=self.now)

    def export(self, **options):
        path = self.folder / "events.json"
        self.store.export_json(str(path), **options)
        return {event["id"]: event for event in json.loads(path.read_text())["events"]}

    def test_everything_is_exported_unless_asked(self):
        self.assertEqual(set(self.export()), {"active", "dormant", "archived"})

    def test_newly_archived_event_stays_long_enough_to_alert_its_followers(self):
        kept = self.export(archived_hours=48)
        self.assertEqual(kept["archived"]["updates"][-1]["type"], "STATUS_CHANGED")
        self.assertIn("archived", self.export(archived_hours=48, now=self.now + timedelta(hours=47)))

    def test_long_archived_event_leaves_the_file_but_not_the_database(self):
        later = self.now + timedelta(hours=49)
        self.assertEqual(set(self.export(archived_hours=48, now=later)), {"active", "dormant"})
        with closing(sqlite3.connect(self.folder / "events.db")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM event_articles").fetchone(), (3,))
        self.assertEqual(set(self.export()), {"active", "dormant", "archived"})  # Undone by leaving the option out.

    def test_any_event_a_new_report_can_join_is_in_the_file(self):
        exported = self.export(archived_hours=0, now=self.now + timedelta(days=400))
        self.assertEqual(set(exported), {event["event_id"] for event in self.store.matchable_events()})

    def test_worker_command_uses_48_hours(self):
        self.assertEqual(build_parser().parse_args([]).archived_hours, 48)


if __name__ == "__main__":
    unittest.main()
