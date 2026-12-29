import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

import report

START = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        (self.root / 'data').mkdir()
        self.runs = sqlite3.connect(self.root / 'data/pipeline-runs.db')
        self.runs.executescript("""
            CREATE TABLE pipeline_runs (run_id TEXT, started_at TEXT);
            CREATE TABLE pipeline_source_runs (run_id TEXT, source TEXT, candidates INT, new_articles INT,
                known_skipped INT, empty_articles INT, failed_articles INT, duration_ms INT, reasons TEXT);""")
        self.ledger = sqlite3.connect(self.root / 'data/crawl-ledger.db')
        self.ledger.executescript("""
            CREATE TABLE fetched_articles (canonical_url TEXT, source TEXT, published_at TEXT, first_fetched_at TEXT);
            CREATE TABLE feed_state (feed_url TEXT, failures INT, last_failure TEXT, retry_at TEXT);""")
        self.addCleanup(self.runs.close)
        self.addCleanup(self.ledger.close)
        self.count = 0

    def read(self, minutes, candidates=0, new=0, known=0, failed=0, source='https://a.example', **reasons):
        self.count += 1
        run = f'run{self.count}'
        at = (START + timedelta(minutes=minutes)).isoformat().replace('+00:00', 'Z')
        self.runs.execute('INSERT INTO pipeline_runs VALUES (?, ?)', (run, at))
        self.runs.execute('INSERT INTO pipeline_source_runs VALUES (?, ?, ?, ?, ?, 0, ?, 0, ?)',
                          (run, source, candidates, new, known, failed, json.dumps(reasons)))

    def article(self, fetched, published, source='a.example'):
        """Minutes after the start. Publication times are stored like NewsMap does, in UTC without an offset."""
        stamp = lambda m: START + timedelta(minutes=m)
        text = published if isinstance(published, str) else stamp(published).strftime('%Y-%m-%d %H:%M:%S')
        self.count += 1
        self.ledger.execute('INSERT INTO fetched_articles VALUES (?, ?, ?, ?)',
                            (f'u{self.count}', source, text, (stamp(fetched) + timedelta(seconds=3)).isoformat().replace('+00:00', 'Z')))

    def result(self, **options):
        self.runs.commit()
        self.ledger.commit()
        return report.report(self.root, **options)['publishers']

    def test_first_read_is_backlog_and_later_reads_are_split_by_break(self):
        self.article(-600, -700)  # From before feeds were read.
        self.read(0, candidates=3, new=2, known=1)
        self.article(0, -300)
        self.article(0, -10)
        self.read(30, candidates=3, new=1, known=2)
        self.article(30, 20)
        self.read(390, candidates=4, new=2, known=2)
        self.article(390, 300)
        self.article(390, -90)  # Older than the read before, by more than an hour.
        row = self.result()['a.example']
        self.assertEqual((2, 3, 1, 2), (row['backfill'], row['arrivals'], row['arrivals_regular'], row['arrivals_catch_up']))
        self.assertEqual(1, row['listed_late'])
        self.assertEqual(10.1, row['delay_minutes'])
        self.assertEqual((1, 6.0), (row['breaks'], row['longest_break_hours']))
        self.assertEqual(11.1, row['per_day_estimate'])
        self.assertEqual([], row['flags'])

    def test_too_short_a_window_gives_no_daily_rate(self):
        self.read(0, candidates=1, new=1)
        self.read(30, candidates=1, known=1)
        self.assertIsNone(self.result()['a.example']['per_day_estimate'])

    def test_section_crawls_are_not_feed_reads(self):
        self.read(-60, candidates=9, new=9, source='https://a.example/world')
        self.read(0, candidates=1, new=1)
        self.assertEqual(1, self.result()['a.example']['reads'])

    def test_unchanged_feed_is_healthy(self):
        self.read(0, candidates=1, new=1)
        self.article(0, -10)
        self.read(30, feed_not_modified=1)
        row = self.result()['a.example']
        self.assertEqual((2, 1, 0), (row['answered'], row['unchanged_answers'], row['empty_answers']))
        self.assertEqual([], row['flags'])

    def test_silent_problems_are_flagged(self):
        self.read(0, candidates=2, new=2)
        self.article(0, -10)
        self.read(30)  # A valid feed that holds nothing.
        self.read(1500, candidates=2, new=2)  # Nothing in it was known.
        self.read(1530, failed=1, feed_http_403=1)
        row = self.result()['a.example']
        self.assertEqual(['last read failed', 'answered without any report', 'reports may be missing', 'no report for a day'],
                         row['flags'])
        self.assertEqual({'feed_http_403': 1}, row['failures'])

    def test_waiting_after_a_failure_is_not_an_answer(self):
        self.read(0, failed=1, feed_http_503=1)
        self.read(30, feed_waiting_retry=1)
        row = self.result()['a.example']
        self.assertEqual((2, 0), (row['reads'], row['answered']))

    def test_one_of_two_feeds_answering_counts(self):
        self.read(0, failed=1, feed_not_modified=1, feed_http_503=1)
        self.assertEqual(1, self.result()['a.example']['answered'])

    def test_a_time_equal_to_the_fetch_is_noticed(self):
        self.read(0, candidates=2, new=2)
        self.article(0, 0)
        self.article(0, 'soon')
        row = self.result()['a.example']
        self.assertEqual((1, 1), (row['clock_as_time'], row['undated']))

    def test_since_and_output(self):
        self.read(0, candidates=1, new=1)
        self.read(30, candidates=1, known=1)
        self.assertEqual(1, self.result(since=START + timedelta(minutes=10))['a.example']['reads'])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            report.main(['--root', str(self.root)])
        self.assertIn('| a.example | 2 | 2 |', out.getvalue())

    def test_databases_cannot_be_written(self):
        self.runs.commit()
        with self.assertRaises(sqlite3.OperationalError):
            report.open_readonly(self.root / 'data/pipeline-runs.db').execute('DELETE FROM pipeline_runs')


if __name__ == '__main__':
    unittest.main()
