"""Retention rehearsals on disposable databases, driven by the real event store and pipeline."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from embedding_service.events.event_store import EventStore
from embedding_service.io.embeddings import save_embeddings_h5
from embedding_service.models import Article
from embedding_service.pipelines.event_pipeline import run_event_pipeline, stable_event_id

SCRIPT = Path(__file__).resolve().parents[2] / "experiments" / "retention" / "retention.py"
spec = importlib.util.spec_from_file_location("retention", SCRIPT)
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)

NOW = datetime(2026, 12, 20, 12, tzinfo=timezone.utc)
# The columns retention reads, as PersonalizationStore, SavedEventStore and EventQualityStore create them.
PERSONAL = """
CREATE TABLE saved_events (user_id TEXT NOT NULL, event_id TEXT NOT NULL, saved_at TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0, event_json TEXT NOT NULL, PRIMARY KEY (user_id, event_id));
CREATE TABLE follows (user_id TEXT NOT NULL, follow_type TEXT NOT NULL, value TEXT NOT NULL COLLATE NOCASE);
CREATE TABLE notifications (user_id TEXT, event_id TEXT, update_id TEXT, read_at TEXT);
CREATE TABLE notification_outbox (event_id TEXT, status TEXT);
"""
QUALITY = "CREATE TABLE event_feedback (user_id TEXT, event_id TEXT NOT NULL, article_id TEXT, verdict TEXT);"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class RetentionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.events = self.folder / "events.db"
        self.personal = self.folder / "personalization.db"
        self.quality = self.folder / "event-quality.db"
        for path, schema in ((self.personal, PERSONAL), (self.quality, QUALITY)):
            with closing(sqlite3.connect(path)) as db:
                db.executescript(schema)

    def ingest(self, reports, now=NOW, name="batch"):
        """reports: (article id, axis, age in hours). Reports on one axis share an event."""
        articles, vectors = [], []
        for article_id, axis, age in reports:
            articles.append(Article(article_id=article_id, title=f"Harbour fire number {axis} spreads", body="",
                                    source="example.test", metadata={
                                        "publishTime": (now - timedelta(hours=age)).isoformat(),
                                        "url": f"https://example.test/{article_id}", "excerpt": "Short summary."}))
            vectors.append(np.eye(16, dtype="float32")[axis])
        batch = self.folder / f"{name}.h5"
        save_embeddings_h5(str(batch), articles, np.array(vectors))
        return self.match(batch, now)

    def match(self, batch, now=NOW):
        return run_event_pipeline(input_h5=str(batch), state_db=str(self.events),
                                  output_json=str(self.folder / "events.json"), now=now)

    def age_arrivals(self):
        """Pretend every report arrived when it was published, since the store stamps the real time."""
        self.sql(self.events, "UPDATE event_articles SET matched_at = publish_time")

    def sql(self, path, statement, *values):
        with closing(sqlite3.connect(path)) as db, db:
            return db.execute(statement, values).fetchall()

    def plan(self, now=NOW, **options):
        with closing(retention.snapshot(self.events)) as events, closing(retention.snapshot(self.personal)) as personal, \
                closing(retention.snapshot(self.quality)) as quality:
            return retention.make_plan(events, personal, quality, now, **options)

    def save(self, user, article_id):
        self.sql(self.personal, "INSERT INTO saved_events VALUES (?, ?, 'then', 0, '{}')", user, stable_event_id(article_id))

    def groups(self, **options):
        return {name: ids for name, ids in self.plan(**options)["groups"].items()}

    def three_ages(self):
        self.ingest([("old", 0, 400), ("middle", 1, 100), ("fresh", 2, 1)])
        self.age_arrivals()

    def test_groups_follow_the_map_window_and_the_matching_window(self):
        self.three_ages()
        groups = self.groups()
        self.assertEqual(groups["live"], {stable_event_id("fresh")})
        self.assertEqual(groups["matching"], {stable_event_id("middle")})
        self.assertEqual(groups["expired"], {stable_event_id("old")})
        self.assertEqual(self.groups(match_hours=48)["expired"], {stable_event_id("old"), stable_event_id("middle")})

    def test_window_edges_are_kept(self):
        self.ingest([("fresh", 0, 0), ("edge48", 1, 48), ("past48", 2, 48.01), ("edge336", 3, 336), ("past336", 4, 336.01)])
        self.age_arrivals()
        groups = self.groups()
        self.assertIn(stable_event_id("edge48"), groups["live"])
        self.assertIn(stable_event_id("past48"), groups["matching"])
        self.assertIn(stable_event_id("edge336"), groups["matching"])
        self.assertEqual(groups["expired"], {stable_event_id("past336")})

    def test_event_is_held_until_the_last_of_two_savers_lets_go(self):
        self.three_ages()
        old = stable_event_id("old")
        self.save("alice", "old")
        self.save("bob", "old")
        self.assertEqual(self.groups()["held"], {old})
        self.sql(self.personal, "DELETE FROM saved_events WHERE user_id = 'alice'")
        self.assertEqual(self.groups()["held"], {old})
        self.sql(self.personal, "UPDATE saved_events SET archived = 1")
        self.assertEqual(self.groups()["held"], {old})
        self.sql(self.personal, "DELETE FROM saved_events WHERE user_id = 'bob'")
        self.assertEqual(self.groups()["expired"], {old})

    def test_followed_and_reviewed_events_are_held(self):
        self.ingest([("followed", 0, 400), ("reviewed", 1, 400), ("fresh", 2, 1)])
        self.age_arrivals()
        self.sql(self.personal, "INSERT INTO follows VALUES ('alice', 'EVENT', ?)", stable_event_id("followed"))
        self.sql(self.personal, "INSERT INTO follows VALUES ('alice', 'CATEGORY', 'DISASTER')")
        self.sql(self.quality, "INSERT INTO event_feedback VALUES ('bob', ?, 'reviewed', 'SAME_EVENT')", stable_event_id("reviewed"))
        plan = self.plan()
        self.assertEqual(plan["held_reasons"], {stable_event_id("followed"): {"followed"}, stable_event_id("reviewed"): {"feedback"}})
        self.assertEqual(plan["groups"]["expired"], set())

    def test_worker_that_was_off_for_weeks_expires_nothing(self):
        self.three_ages()
        groups = self.groups(now=NOW + timedelta(days=35))
        self.assertEqual(groups["live"], {stable_event_id("fresh")})
        self.assertEqual(groups["matching"], {stable_event_id("middle")})

    def test_late_backfill_gets_a_full_window_after_arrival(self):
        self.three_ages()
        self.sql(self.events, "UPDATE event_articles SET matched_at = ? WHERE article_id = 'old'", NOW.isoformat())
        groups = self.groups()
        self.assertEqual(groups["expired"], set())
        self.assertEqual(groups["matching"], {stable_event_id("old"), stable_event_id("middle")})  # Kept, yet off the map.

    def test_unreadable_time_is_never_old_enough(self):
        self.three_ages()
        self.sql(self.events, "UPDATE event_articles SET publish_time = 'yesterday' WHERE article_id = 'old'")
        self.assertEqual(self.groups()["expired"], set())

    def test_no_plan_when_references_cannot_be_checked(self):
        self.three_ages()
        for path, table in ((self.personal, "saved_events"), (self.personal, "follows"), (self.quality, "event_feedback")):
            self.sql(path, f"ALTER TABLE {table} RENAME TO hidden")
            with self.assertRaises(retention.Refused):
                self.plan()
            self.sql(path, f"ALTER TABLE hidden RENAME TO {table}")
        self.personal.unlink()
        with self.assertRaises(retention.Refused):
            self.plan()
        self.assertFalse(self.personal.exists())

    def test_report_leaves_the_sources_untouched_and_names_nothing(self):
        self.three_ages()
        self.save("alice", "old")
        paths = [self.events, self.personal, self.quality]
        before = [digest(path) for path in paths]
        files = sorted(self.folder.iterdir())
        with closing(retention.snapshot(self.events)) as events, closing(retention.snapshot(self.personal)) as personal, \
                closing(retention.snapshot(self.quality)) as quality:
            result = retention.report(events, personal, quality, NOW, match_hours=48)
        self.assertEqual([digest(path) for path in paths], before)
        self.assertEqual(sorted(self.folder.iterdir()), files)
        self.assertEqual(result["events"], {"live": 1, "matching": 0, "held": 1, "expired": 1})
        self.assertEqual(result["rehearsal"]["problems"], [])
        for private in ("alice", "Harbour", "example.test", "evt_"):
            self.assertNotIn(private, json.dumps(result))

    def test_source_connection_cannot_write(self):
        self.three_ages()
        before = digest(self.events)
        with closing(retention.snapshot(self.events)) as copy:
            copy.execute("DELETE FROM event_articles")
            copy.commit()
        self.assertEqual(digest(self.events), before)

    def test_alerts_that_would_open_nothing_are_counted(self):
        self.three_ages()
        old, fresh = stable_event_id("old"), stable_event_id("fresh")
        self.sql(self.personal, "INSERT INTO notifications VALUES ('a', ?, 'u1', NULL), ('a', ?, 'u2', 'then'), ('a', ?, 'u3', NULL)",
                 old, old, fresh)
        self.sql(self.personal, "INSERT INTO notification_outbox VALUES (?, 'PENDING'), (?, 'DELIVERED')", old, old)
        with closing(retention.snapshot(self.personal)) as personal:
            self.assertEqual(retention.alert_links(personal, {old}), {"alerts": 2, "unread_alerts": 1, "queued_deliveries": 1})

    def retire(self):
        plan = self.plan()
        retired = self.folder / "retired.db"
        retention.move_out(self.events, retired, plan["groups"]["expired"])
        self.assertEqual(retention.check(self.events, plan), [])
        return retired

    def dump(self):
        return {table: self.sql(self.events, f"SELECT * FROM {table} ORDER BY 1") for table in retention.TABLES}

    def test_retired_events_come_back_exactly(self):
        self.three_ages()
        before = self.dump()
        retired = self.retire()
        self.assertNotEqual(self.dump(), before)
        self.assertEqual(retention.put_back(self.events, retired), (1, 1))
        self.assertEqual(self.dump(), before)
        self.assertEqual(retention.put_back(self.events, retired), (0, 1))
        self.assertEqual(self.dump(), before)

    def test_new_columns_travel_with_the_row(self):
        self.three_ages()
        self.sql(self.events, "ALTER TABLE event_articles ADD COLUMN added_later TEXT NOT NULL DEFAULT ''")
        self.sql(self.events, "UPDATE event_articles SET added_later = 'A. Writer' WHERE article_id = 'old'")
        retired = self.retire()
        self.assertEqual(self.sql(retired, "SELECT added_later FROM event_articles"), [("A. Writer",)])
        retention.put_back(self.events, retired)
        self.assertEqual(self.sql(self.events, "SELECT added_later FROM event_articles WHERE article_id = 'old'"), [("A. Writer",)])

    def test_stop_between_copy_and_delete_loses_nothing(self):
        self.three_ages()
        before = self.dump()
        # Fails on the last delete, after both child tables were emptied in the same transaction.
        self.sql(self.events, "CREATE TRIGGER stop BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'power cut'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.retire()
        self.assertEqual(self.dump(), before)
        self.sql(self.events, "DROP TRIGGER stop")
        self.retire()
        self.assertEqual(len(self.dump()["events"]), 2)

    def test_replayed_batch_is_skipped_while_its_event_is_kept(self):
        self.three_ages()
        result = self.match(self.folder / "batch.h5")
        self.assertEqual((result["created"], result["matched"], result["skipped"]), (0, 0, 3))

    def test_known_gap_replay_after_retirement_imports_the_report_again(self):
        """Why the URL ledger must outlive the events, and why alerts would repeat without it."""
        self.three_ages()
        first = self.sql(self.events, "SELECT update_id FROM event_updates WHERE article_id = 'old'")
        retired = self.retire()
        result = self.match(self.folder / "batch.h5")
        self.assertEqual((result["created"], result["skipped"]), (1, 2))
        # The event returns under its old id, but as a new row with new update ids.
        self.assertEqual(self.sql(self.events, "SELECT status FROM events WHERE event_id = ?", stable_event_id("old")), [("ARCHIVED",)])
        self.assertNotEqual(self.sql(self.events, "SELECT update_id FROM event_updates WHERE article_id = 'old'"), first)
        # Putting the retired copy back must not double it.
        self.assertEqual(retention.put_back(self.events, retired), (0, 1))
        self.assertEqual(self.sql(self.events, "SELECT count(*) FROM event_articles WHERE article_id = 'old'"), [(1,)])

    def test_follow_up_joins_within_the_matching_window_only(self):
        self.ingest([("start", 0, 100), ("fresh", 1, 1)])
        self.age_arrivals()
        with closing(retention.snapshot(self.events)) as kept:
            hard_cut = self.folder / "hard-cut.db"
            with closing(sqlite3.connect(hard_cut)) as db:
                kept.backup(db)
        retention.move_out(hard_cut, self.folder / "cut.db", self.groups(match_hours=48)["expired"])
        self.assertEqual(self.ingest([("follow-up", 0, 0)], name="next")["matched"], 1)
        self.events = hard_cut
        self.assertEqual(self.ingest([("follow-up", 0, 0)], name="next")["matched"], 0)

    def test_replay_counts_joins_a_shorter_window_would_lose(self):
        self.ingest([("start", 0, 100)], now=NOW - timedelta(hours=1))
        self.ingest([("clock", 1, 0)], now=NOW - timedelta(hours=1), name="clock")
        self.age_arrivals()
        self.ingest([("follow-up", 0, 0)], name="next")
        with closing(retention.snapshot(self.events)) as events:
            self.assertEqual(retention.late_matches(events, 48), {"joined_reports": 1, "joined_after_window": 1, "published_after_window": 1})
            self.assertEqual(retention.late_matches(events, 336), {"joined_reports": 1, "joined_after_window": 0, "published_after_window": 0})


if __name__ == "__main__":
    unittest.main()
