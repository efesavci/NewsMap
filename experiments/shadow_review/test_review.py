from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import review


def event(key, v=(1, 0), title="Report"):
    return dict(id=key, vector=np.array(v), tokens=set(), entities=set(),
                report=dict(title=title, published='2026-12-29T00:00:00Z', excerpt='Test'))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'pairs.db'
        self.events = [event('a'), event('b')]

    def test_symmetric_and_fingerprint(self):
        self.assertEqual(len(review.candidates(self.events)), 1)
        self.assertEqual(review.candidates(self.events), review.candidates(self.events[::-1]))
        self.assertFalse(review.candidates(self.events[:1]))

    def test_lexical_support(self):
        a,b = event('x'),event('y', (.8,.6))
        self.assertFalse(review.candidates([a,b]))
        a['tokens'] = b['tokens'] = {'election','result'}
        self.assertEqual(len(review.candidates([a,b])), 1)

    @patch('review.classify', return_value='next-step')
    def test_cache_and_refresh(self, model):
        self.assertEqual(review.audit(self.events,self.path)['pending'],1)
        model.assert_not_called()
        self.assertEqual(review.audit(self.events,self.path,1)['reviewed'],1)
        self.assertEqual(review.audit(self.events[::-1],self.path,1)['pending'],0)
        self.events[0]['report']['excerpt']='Updated'
        self.assertEqual(review.audit(self.events,self.path,1)['reviewed'],1)
        self.assertEqual(model.call_count,2)

    @patch('review.classify', side_effect=TimeoutError)
    def test_outage_and_limit(self, model):
        result=review.audit(self.events+[event('c')],self.path,2)
        self.assertEqual(result['errors'],1)
        self.assertEqual(result['pending'],3)
        model.assert_called_once()

    @patch('review.http.client.HTTPConnection')
    def test_reject_invalid_prediction(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=b'{"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}'
        result=review.audit(self.events,self.path,1)
        conn.assert_called_once_with('127.0.0.1',11449,timeout=90)
        self.assertEqual(result['pending'],1)
        self.assertEqual(result['errors'],1)

    def test_readonly_and_window(self):
        db=sqlite3.connect(self.path)
        db.executescript("""
        CREATE TABLE events(event_id, updated_at, centroid, entities, title_tokens, last_published_at);
        CREATE TABLE event_articles(event_id, title, publish_time, excerpt, article_id);
        """)
        for day in (25,27,28,30):
            stamp=f'2026-12-{day}T00:00:00+00:00'
            db.execute("INSERT INTO events VALUES(?,?,?,'[]','[]',?)",
                       (str(day),stamp,np.array([1,0],dtype='float32').tobytes(),stamp))
            db.execute("INSERT INTO event_articles VALUES(?, 'A', ?, 'Text', 1)",(str(day),stamp))
        db.commit()
        db.close()
        before=self.path.read_bytes()
        rows=review.recent(self.path,datetime(2026,12,29,tzinfo=timezone.utc))
        self.assertEqual([r['id'] for r in rows],['28','27'])
        self.assertEqual(before,self.path.read_bytes())

    def test_refuse_unrelated_database(self):
        db = sqlite3.connect(self.path)
        db.execute("create table accounts(id)")
        db.close()
        with self.assertRaises(ValueError):
            review.audit(self.events, self.path)

    def test_conflicting_decisions(self):
        edges = [('a','b','same'), ('c','b','same'), ('c','d','same'),
                 ('a','d','different'), ('a','c','next-step'), ('a','e','different'),
                 ('b','d','unclear'), ('a','b',None)]
        self.assertEqual(review.contradictions(edges), [('a','d'),('a','c')])


class GroupTests(unittest.TestCase):
    def test_incomplete_even_with_reversed_duplicate(self):
        for label in (None, 'unclear'):
            edges = [('a','b','same'), ('b','a','same'), ('b','c','same'), ('a','c',label)]
            self.assertEqual(review.group_audit(edges)[1],
                             [dict(ids=list('abc'), status='incomplete', unsupported=1)])

    def test_isolate_conflict_from_complete_group(self):
        edges = [('a','b','same'), ('b','c','same'), ('c','d','same'),
                 ('a','d','next-step'), ('d','e','different'), ('e','f','same')]
        groups = review.group_audit(edges)[1]
        self.assertEqual([g['status'] for g in groups], ['conflict', 'consistent'])
        self.assertEqual(groups, review.group_audit(edges[::-1])[1])
