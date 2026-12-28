from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from compare import compare, key, plain, read_feed, when

NOW = datetime(2026, 1, 2, 12, tzinfo=timezone.utc)


def item(url, title, summary, hour):
    return {"url": url, "title": title, "summary": summary, "content": "", "onHost": True,
            "published": datetime(2026, 1, 2, hour, tzinfo=timezone.utc)}


def row(title, hour):
    return {"title": title, "body": "Long body text", "publishTime": f"2026-01-02 {hour:02}:00:00"}


class CompareTest(unittest.TestCase):
    def test_coverage_duplicates_and_headline_only(self):
        items = [item("https://a.example/1", "One", "A summary", 9), item("https://a.example/1?x=1", "One", "A summary", 9),
                 item("https://a.example/new-address", "Two", "two", 10), item("https://a.example/3", "Three", "", 11)]
        capture = {key("https://a.example/1"): row("One", 9), key("https://a.example/2"): row("Two", 10),
                   key("https://a.example/4"): row("Four", 8)}
        result, texts = compare(items, capture, {}, {key("https://a.example/3")}, NOW, NOW)
        self.assertEqual((result["duplicateUrls"], result["sharedByUrl"], result["shared"], result["headlineOnly"]),
                         (1, 1, 2, 2))
        self.assertEqual(result["windows"]["24h"], {"captured": 3, "capturedAlsoInFeed": 2, "feed": 3,
                                                    "feedNotCaptured": 1, "feedNeverSeenByWorker": 0})
        self.assertEqual((len(texts), result["newestAgeMinutes"]), (2, 60))

    def test_feed_text_and_dates(self):
        xml = """<rss><channel><item><title>A &amp; B</title><link>https://a.example/1</link>
          <description>&lt;p&gt;First.&lt;/p&gt;&lt;p&gt;Second.&lt;/p&gt; &lt;a href="x"&gt;Continue reading...&lt;/a&gt;</description>
          <pubDate>Fri, 02 Jan 2026 13:00:00 +0100</pubDate></item></channel></rss>"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.xml"
            path.write_text(xml, encoding="utf-8")
            [found] = read_feed(path, "a.example")
        self.assertEqual((found["title"], found["summary"], found["published"]), ("A & B", "First. Second.", NOW))
        self.assertEqual(when("2026-01-02 12:00:00"), NOW)
        self.assertIsNone(when("yesterday"))
        self.assertEqual(plain(None), "")


if __name__ == "__main__":
    unittest.main()
