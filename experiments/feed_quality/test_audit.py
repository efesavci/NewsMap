import json
from pathlib import Path
import tempfile
import unittest
from audit import compare, read


class AuditTest(unittest.TestCase):
    def export(self, *rows):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'articles.jsonl'
            path.write_text('\n'.join(map(json.dumps, rows)), encoding='utf8')
            return read(Path(tmp))

    def test_paired(self):
        article = dict(url='https://a.example/x?id=1', title='Story', body=' STORY ',
                       publishTime='2026-01-01T10:00:00Z', crawledAt='2026-01-01T11:00:00Z')
        earlier = dict(article, url=article['url']+'&utm_source=rss#abc',
                       crawledAt='2026-01-01T11:03:00+01:00')
        old = self.export(article, dict(url='https://a.example/x?id=2'))
        data = compare(old, self.export(article, earlier))['a.example']
        self.assertEqual((data['retained_pct'], data['headline_only'], data['feed_duplicates'],
                          data['median_minutes']), (50, 1, 1, 3))

    def test_missing_sources_and_future_dates(self):
        data = compare(self.export(dict(url='https://a.example/')),
                       self.export(dict(url='https://b.example/', publishTime='2026-01-02T00:00Z',
                                        crawledAt='2026-01-01T00:00Z')))
        self.assertEqual(data['a.example']['baseline_only'], 1)
        self.assertIsNone(data['b.example']['retained_pct'])
        self.assertIsNone(data['b.example']['median_minutes'])

    def test_bad_url(self):
        with self.assertRaises(ValueError):
            self.export(dict(url='/relative'))

    def test_java_utc_and_retention_window(self):
        from audit import instant
        rows = [dict(url=f'https://a.example/{i}', publishTime=t)
                for i, t in enumerate(['2026-01-01 00:00:00', '2026-01-01 23:59:59',
                                       '2026-01-02 00:00:00', None])]
        old = self.export(*rows)
        feed = self.export(dict(rows[0], publishTime='2025-12-31 23:59:00',
                                crawledAt='2026-01-01T01:02:00+01:00'), rows[2])
        start, end = instant('2026-01-01T00:00:00Z'), instant('2026-01-02')
        data = compare(old, feed, start, end)['a.example']
        self.assertEqual((data['baseline'], data['shared'], data['retained_pct']), (2, 1, 50))
        self.assertEqual((data['feed_only'], data['median_minutes']), (0, 3))
        self.assertEqual(compare(old, feed)['a.example']['baseline'], 4)
        for limits in [(None, end), (start, None), (end, start), (start, start)]:
            with self.assertRaises(ValueError):
                compare(old, feed, *limits)
