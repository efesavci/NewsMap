from datetime import datetime, timezone
from pathlib import Path
import json
import random
import sqlite3
import tempfile
import unittest

import numpy as np

import evaluate

REVIEWER = Path(__file__).parents[1] / 'shadow_review' / 'review.py'
NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)


def code(story, *occurrences):
    return dict(story=story, occurrences=list(occurrences))


class EvaluateTests(unittest.TestCase):
    def test_coded_labels(self):
        self.assertEqual(evaluate.coded_label(code('a', 'x'), code('b', 'x')), 'different')
        self.assertEqual(evaluate.coded_label(code('a', 'x'), code('a', 'x')), 'same')
        self.assertEqual(evaluate.coded_label(code('a', 'x'), code('a', 'y')), 'next-step')
        self.assertEqual(evaluate.coded_label(code('a', 'x', 'y'), code('a', 'y')), 'unclear')
        self.assertEqual(evaluate.coded_label(code('a', 'x', 'y'), code('a', 'x', 'y')), 'unclear')

    def test_scores_leave_unclear_truth_out(self):
        rows = [dict(truth=t, predicted=p) for t, p in
                [('same', 'same'), ('same', 'unclear'), ('next-step', 'same'), ('different', 'different'), ('unclear', 'same')]]
        result = evaluate.classifier_scores(rows)
        self.assertEqual(result['pairs'], 4)
        self.assertEqual(result['same_precision'], dict(hits=1, of=2, rate=.5))
        self.assertEqual(result['same_recall'], dict(hits=1, of=2, rate=.5))
        self.assertEqual(result['false_merges'], {'next-step': 1, 'different': 0})
        self.assertEqual(result['confusion']['unclear']['same'], 1)
        self.assertIsNone(evaluate.classifier_scores([])['same_recall']['rate'])

    def test_one_story_fills_at_most_half(self):
        rows = [dict(story='big', coded='same', n=n) for n in range(50)] + [dict(story='s', coded='different', n=n) for n in range(50)]
        taken = evaluate.capped(random.Random(1), rows, 20)
        self.assertEqual(sum(r['story'] == 'big' for r in taken), 10)

    def test_estimate_weights_by_story_group(self):
        pairs = [dict(reason='shortlisted', story='big', coded='same') for _ in range(10)] + [dict(reason='shortlisted', story='s', coded='different')] * 4
        rows = [dict(stratum='shortlisted', story='big', coded='same', truth='same', predicted='same'),
                dict(stratum='shortlisted', story='s', coded='different', truth='different', predicted='different')]
        self.assertEqual(evaluate.shortlist_estimate(pairs, rows, 'big'), {'different answered different': 4.0, 'same answered same': 10.0})

    def database(self, folder):
        """Four events: a and b alike, c close without shared words, d far away."""
        path = Path(folder) / 'events.db'
        with sqlite3.connect(path) as db:
            db.executescript("""
            CREATE TABLE events(event_id, centroid, entities, title_tokens, last_published_at);
            CREATE TABLE event_articles(article_id, event_id, source, publish_time, matched_at, title, excerpt);""")
            for key, vector in dict(a=(1, 0), b=(1, .1), c=(.8, .6), d=(-1, 0)).items():
                stamp = '2026-01-01T12:00:00+00:00'
                db.execute("INSERT INTO events VALUES(?,?,'[]','[]',?)", (key, np.array(vector, dtype='float32').tobytes(), stamp))
                for part, when in (('old', '2026-01-01T01:00:00+00:00'), ('new', stamp)):
                    db.execute('INSERT INTO event_articles VALUES(?,?,?,?,?,?,?)', (key + part, key, 's', when, when, key, 'text'))
        db.close()
        return path

    def test_pairs_use_the_latest_report_and_give_reasons(self):
        reviewer = evaluate.load_reviewer(REVIEWER)
        with tempfile.TemporaryDirectory() as folder:
            path = self.database(folder)
            before = path.read_bytes()
            codes = {k + part: code('x', 'x') for k in 'abcd' for part in ('old', 'new')}
            pairs, population = evaluate.event_pairs(reviewer, path, NOW, codes)
            reasons = {(p['a'], p['b']): p['reason'] for p in pairs}
            self.assertEqual(reasons[('anew', 'bnew')], 'shortlisted')
            self.assertEqual(reasons[('anew', 'cnew')], 'no shared words')
            self.assertEqual(reasons[('anew', 'dnew')], 'cosine below 0.75')
            self.assertEqual(population, dict(events=4, events_in_scope=4, shortlisted=1))
            sheet = evaluate.draw(pairs, evaluate.reports(path), codes)
            keys = [frozenset((r['a'], r['b'])) for r in sheet]
            self.assertEqual(len(keys), len(set(keys)))
            self.assertEqual(before, path.read_bytes())
            json.dumps(sheet)


if __name__ == '__main__':
    unittest.main()
