"""NM-015 (B2): event identity under replays, duplicate feeds, changed headlines and reopening.

Every scenario runs the production pipeline (`run_event_pipeline`) against a temporary
store with synthetic vectors, then inspects the exported projection the Java API reads.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from embedding_service.io.embeddings import save_embeddings_h5
from embedding_service.models import Article
from embedding_service.pipelines.event_pipeline import run_event_pipeline, stable_event_id

T0 = datetime(2026, 11, 2, 8, tzinfo=timezone.utc)
NOW = T0 + timedelta(days=30)
DIM = 8


def unit(*weights: float) -> np.ndarray:
    vector = np.zeros(DIM, dtype=np.float32)
    vector[: len(weights)] = weights
    return vector / np.linalg.norm(vector)


def near(base: np.ndarray, cosine: float, axis: int = DIM - 1) -> np.ndarray:
    """A unit vector with the requested cosine to `base` (base must be zero on `axis`)."""
    other = np.zeros(DIM, dtype=np.float32)
    other[axis] = 1.0
    return (cosine * base + np.sqrt(1 - cosine**2) * other).astype(np.float32)


FLOOD = unit(1.0)
SUMMIT = unit(0.0, 1.0)


def article(article_id: str, title: str, source: str, hours: float, vector: np.ndarray, url: str | None = None):
    return (
        Article(
            body="synthetic body",
            article_id=article_id,
            title=title,
            source=source,
            metadata={
                "publishTime": (T0 + timedelta(hours=hours)).isoformat(),
                "url": url or f"https://{source}/{article_id}",
            },
        ),
        vector,
    )


class Replay:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.batches = 0

    def run(self, *items) -> dict:
        self.batches += 1
        path = self.root / f"batch-{self.batches}.h5"
        save_embeddings_h5(str(path), [item[0] for item in items], np.vstack([item[1] for item in items]))
        return self.rerun(path)

    def rerun(self, path: Path) -> dict:
        return run_event_pipeline(
            input_h5=str(path),
            state_db=str(self.root / "events.db"),
            output_json=str(self.root / "events.json"),
            now=NOW,
        )

    def events(self) -> dict[str, dict]:
        projection = json.loads((self.root / "events.json").read_text())
        return {event["id"]: event for event in projection["events"]}

    def updates(self) -> list[tuple[str, str, str | None]]:
        return [
            (event_id, update["type"], update["articleId"])
            for event_id, event in self.events().items()
            for update in event["updates"]
        ]


class ReplayCase(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.replay = Replay(Path(self._directory.name))

    def tearDown(self) -> None:
        self._directory.cleanup()


class RetryTest(ReplayCase):
    def test_naive_clock_is_treated_as_utc(self) -> None:
        item = article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD)
        save_embeddings_h5(str(self.replay.root / "naive.h5"), [item[0]], np.vstack([item[1]]))
        run_event_pipeline(input_h5=str(self.replay.root / "naive.h5"), state_db=str(self.replay.root / "events.db"),
                           output_json=str(self.replay.root / "events.json"), now=NOW.replace(tzinfo=None))
        self.assertEqual(len(self.replay.events()), 1)

    def test_retrying_a_committed_batch_changes_nothing(self) -> None:
        first = self.replay.run(
            article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD),
            article("f2", "Valencia floods force evacuations", "beta.test", 2, near(FLOOD, 0.97)),
        )
        before = self.replay.updates()
        retry = self.replay.rerun(self.replay.root / "batch-1.h5")
        self.assertEqual((first["created"], first["matched"]), (1, 1))
        self.assertEqual((retry["created"], retry["matched"], retry["skipped"]), (0, 0, 2))
        self.assertEqual(before, self.replay.updates())
        self.assertEqual(list(self.replay.events()), [stable_event_id("f1")])

    def test_replaying_an_older_batch_does_not_flip_lifecycle(self) -> None:
        # Batch 1 is old news; batch 2 arrives four days later and makes event 1 dormant.
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("s1", "Leaders open climate summit in Nairobi", "alpha.test", 96, SUMMIT))
        flood = stable_event_id("f1")
        self.assertEqual(self.replay.events()[flood]["status"], "DORMANT")
        before = self.replay.updates()

        # A crashed worker retries batch 1 after batch 2 was committed.
        self.replay.rerun(self.replay.root / "batch-1.h5")

        self.assertEqual(self.replay.events()[flood]["status"], "DORMANT")
        self.assertEqual(before, self.replay.updates(), "retry must not emit STATUS_CHANGED churn")

    def test_future_dated_article_does_not_age_out_current_events(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        clock = T0 + timedelta(hours=2)
        bad = article("s1", "Leaders open climate summit in Nairobi", "alpha.test", 24 * 365, SUMMIT)
        save_embeddings_h5(str(self.replay.root / "bad.h5"), [bad[0]], np.vstack([bad[1]]))
        run_event_pipeline(
            input_h5=str(self.replay.root / "bad.h5"),
            state_db=str(self.replay.root / "events.db"),
            output_json=str(self.replay.root / "events.json"),
            now=clock,
        )
        events = self.replay.events()
        self.assertEqual(events[stable_event_id("f1")]["status"], "ACTIVE")
        # The bad article itself is dated at the capped clock, so it can still age out.
        self.assertLessEqual(events[stable_event_id("s1")]["lastPublishedAt"], (clock + timedelta(hours=1)).isoformat())


class DuplicateFeedTest(ReplayCase):
    def test_same_article_in_two_feed_files_is_counted_once(self) -> None:
        item = article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD)
        self.replay.run(item)
        self.replay.run(item)  # the same canonical article delivered by a second feed
        event = self.replay.events()[stable_event_id("f1")]
        self.assertEqual(event["articleCount"], 1)

    def test_same_source_repeat_under_new_url_keeps_event_and_is_not_a_new_report(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        # The outlet's world feed and top-stories feed link the same story under different paths.
        self.replay.run(article("f1-copy", "Floods hit Valencia region", "alpha.test", 1, near(FLOOD, 0.999),
                                url="https://alpha.test/top/f1"))
        events = self.replay.events()
        self.assertEqual(list(events), [stable_event_id("f1")])
        counts = Counter(kind for _, kind, _ in self.replay.updates())
        self.assertEqual(counts["REPORT_ADDED"], 0, "an identical same-source copy is not a new report")
        self.assertEqual(counts["REPORT_REPEATED"], 1)
        self.assertEqual(events[stable_event_id("f1")]["articleCount"], 2)

    def test_same_source_repeat_does_not_reopen_a_dormant_event(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("s1", "Leaders open climate summit in Nairobi", "alpha.test", 96, SUMMIT))
        self.replay.run(article("f1-copy", "Floods hit Valencia region", "alpha.test", 95, near(FLOOD, 0.999)))
        event = self.replay.events()[stable_event_id("f1")]
        kinds = [u["type"] for u in event["updates"]]
        self.assertEqual(event["status"], "DORMANT")
        self.assertNotIn("REOPENED", kinds)
        self.assertIn("REPORT_REPEATED", kinds)

    def test_generic_or_rewritten_same_source_reports_are_not_repeats(self) -> None:
        self.replay.run(article("f1", "Untitled article", "alpha.test", 0, FLOOD))
        self.replay.run(article("f2", "Untitled article", "alpha.test", 1, near(FLOOD, 0.999)))
        self.replay.run(article("f3", "Untitled article", "alpha.test", 2, near(FLOOD, 0.95, axis=DIM - 2)))
        kinds = Counter(kind for _, kind, _ in self.replay.updates())
        self.assertEqual(kinds["REPORT_REPEATED"], 0)
        self.assertEqual(kinds["REPORT_ADDED"], 2)

    def test_same_headline_with_different_body_is_a_new_report(self) -> None:
        self.replay.run(article("f1", "Live updates: Valencia floods", "alpha.test", 0, FLOOD))
        self.replay.run(article("f2", "Live updates: Valencia floods", "alpha.test", 6, near(FLOOD, 0.93)))
        kinds = Counter(kind for _, kind, _ in self.replay.updates())
        self.assertEqual((kinds["REPORT_ADDED"], kinds["REPORT_REPEATED"]), (1, 0))

    def test_other_source_with_same_headline_is_still_a_new_source(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("f2", "Floods hit Valencia region", "beta.test", 1, near(FLOOD, 0.999)))
        report = [u for u in self.replay.events()[stable_event_id("f1")]["updates"] if u["type"] == "REPORT_ADDED"]
        self.assertEqual(len(report), 1)
        self.assertTrue(report[0]["metadata"]["sourceAdded"])


class ChangedHeadlineTest(ReplayCase):
    def test_updated_headline_with_same_body_stays_on_event(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("f1-v2", "Death toll rises to 12 after Spanish flash floods", "alpha.test", 5,
                                near(FLOOD, 0.985)))
        events = self.replay.events()
        self.assertEqual(list(events), [stable_event_id("f1")])
        self.assertEqual(events[stable_event_id("f1")]["title"], "Floods hit Valencia region")
        kinds = [u["type"] for u in events[stable_event_id("f1")]["updates"]]
        self.assertEqual(kinds.count("REPORT_ADDED"), 1, "a changed headline is a real update, not a repeat")

    def test_rewritten_story_from_same_source_splits_at_production_threshold(self) -> None:
        """Finding, not a fix: a heavy same-source rewrite (cosine 0.90, new wording) opens a second event."""
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("f1-v3", "Spain declares emergency as rivers burst banks", "alpha.test", 5,
                                near(FLOOD, 0.90)))
        self.assertEqual(len(self.replay.events()), 2)


class ReopenTest(ReplayCase):
    def test_new_report_after_dormancy_reopens_once_with_same_id(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("s1", "Leaders open climate summit in Nairobi", "alpha.test", 96, SUMMIT))
        flood = stable_event_id("f1")
        self.assertEqual(self.replay.events()[flood]["status"], "DORMANT")
        self.replay.run(article("f2", "Valencia flood inquiry opens", "beta.test", 100, near(FLOOD, 0.97)))
        event = self.replay.events()[flood]
        self.assertEqual(event["status"], "ACTIVE")
        kinds = [u["type"] for u in event["updates"]]
        self.assertEqual(kinds.count("REOPENED"), 1)
        self.assertEqual(kinds.count("CREATED"), 1)

    def test_late_backfilled_report_does_not_reopen_a_dormant_event(self) -> None:
        self.replay.run(article("f1", "Floods hit Valencia region", "alpha.test", 0, FLOOD))
        self.replay.run(article("s1", "Leaders open climate summit in Nairobi", "alpha.test", 96, SUMMIT))
        flood = stable_event_id("f1")
        # Crawled now, but published long ago (an archive page or a slow feed).
        self.replay.run(article("f-late", "Valencia floods force evacuations", "beta.test", 3, near(FLOOD, 0.97)))
        event = self.replay.events()[flood]
        kinds = [u["type"] for u in event["updates"]]
        self.assertEqual(event["status"], "DORMANT")
        self.assertNotIn("REOPENED", kinds)
        self.assertNotIn("REPORT_ADDED", kinds, "a late new source must not raise a HIGH new-source alert")
        self.assertIn("REPORT_BACKFILLED", kinds)
        self.assertEqual(event["articleCount"], 2, "the late report is still kept on the event")
        self.assertEqual(kinds.count("STATUS_CHANGED"), 1, "no ACTIVE→DORMANT bounce")


class LookalikeTest(ReplayCase):
    def test_same_template_different_place_stays_apart_when_vectors_differ(self) -> None:
        self.replay.run(article("q1", "Magnitude 6.1 earthquake strikes northern Chile", "alpha.test", 0, FLOOD))
        self.replay.run(article("q2", "Magnitude 6.1 earthquake strikes eastern Turkey", "beta.test", 2,
                                near(FLOOD, 0.85)))
        self.assertEqual(len(self.replay.events()), 2)

    def test_same_template_different_place_merges_when_embedding_is_close(self) -> None:
        """Finding, not a fix: title templates plus cosine ≥ 0.89 pass the strong-paraphrase rule."""
        self.replay.run(article("q1", "Magnitude 6.1 earthquake strikes northern Chile", "alpha.test", 0, FLOOD))
        self.replay.run(article("q2", "Magnitude 6.1 earthquake strikes eastern Turkey", "beta.test", 2,
                                near(FLOOD, 0.90)))
        self.assertEqual(len(self.replay.events()), 1)


if __name__ == "__main__":
    unittest.main()
