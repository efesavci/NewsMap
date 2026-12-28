"""Compare saved publisher feeds with articles the crawler captured earlier. Makes no network requests."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import sqlite3
from statistics import median
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

# Paused publishers and France 24, whose terms are under review, are never read into the comparison.
HOSTS = {"guardian": "www.theguardian.com", "euronews": "www.euronews.com",
         "independent": "www.independent.co.uk", "un": "news.un.org"}
CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
WINDOWS = {"24h": 24, "72h": 72}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.link = [], []

    def handle_starttag(self, tag, attrs):
        if tag in ("p", "li", "br", "div"):
            self.parts.append(" ")
        if tag == "a":
            self.link = [len(self.parts)]

    def handle_endtag(self, tag):
        if tag == "a" and self.link:
            text = "".join(self.parts[self.link.pop():]).strip().casefold()
            if text.startswith("continue reading"):
                self.parts.pop()

    def handle_data(self, data):
        self.parts.append(data)


def plain(markup):
    parser = _Text()
    parser.feed(unescape(markup or "") if "&lt;" in (markup or "") else markup or "")
    parser.close()
    return " ".join("".join(parser.parts).split())


def when(value):
    """Capture times carry no zone. The crawler and event matcher both treat them as UTC."""
    if not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
    return stamp.replace(tzinfo=stamp.tzinfo or timezone.utc).astimezone(timezone.utc)


def key(url):
    parts = urlsplit(url)
    return parts.hostname, parts.path.rstrip("/")


def norm(text):
    return " ".join((text or "").casefold().split())


def read_feed(path, host):
    text = path.read_text(encoding="utf-8", errors="replace")
    if "<!ENTITY" in text:
        raise ValueError(f"{path}: entity declarations are not accepted")
    items = []
    for item in ET.fromstring(text.encode()).iterfind("./channel/item"):
        url = (item.findtext("link") or "").strip()
        summary, full = plain(item.findtext("description")), plain(item.findtext(CONTENT))
        items.append({"url": url, "title": plain(item.findtext("title")), "summary": summary, "content": full,
                      "published": when(item.findtext("pubDate")), "onHost": urlsplit(url).hostname == host})
    return items


def read_captures(folders, host):
    rows = {}
    for folder in folders:
        for file in sorted(folder.glob("*.jsonl")):
            for line in file.read_text(encoding="utf-8").splitlines():
                row = json.loads(line) if line.strip() else {}
                if row and urlsplit(row["url"]).hostname == host:
                    rows.setdefault(key(row["url"]), row)
    return rows


def spread(values):
    values = sorted(values)
    if not values:
        return None
    return {"n": len(values), "min": round(values[0], 1), "median": round(median(values), 1),
            "p90": round(values[int(0.9 * (len(values) - 1))], 1), "max": round(values[-1], 1)}


def compare(items, capture, older, ledger, captured_at, fetched_at):
    """capture is the paired run, older adds text from an earlier run, ledger is every URL the worker kept."""
    feed = {key(item["url"]): item for item in reversed(items)}
    titles = {norm(row["title"]): k for k, row in capture.items()}
    # A publisher can use a different address in its feed, so an identical headline also counts as shared.
    pairs = {k: k if k in capture else titles.get(norm(item["title"])) for k, item in feed.items()}
    pairs = {k: v for k, v in pairs.items() if v}
    published = {k: when(row["publishTime"]) for k, row in capture.items()}
    dated = [item for item in feed.values() if item["published"]]
    bodies = [item["content"] or item["summary"] for item in feed.values()]
    thin = [body for item, body in zip(feed.values(), bodies) if not body or norm(body) == norm(item["title"])]
    result = {
        "feedItems": len(items), "duplicateUrls": len(items) - len(feed),
        "duplicateTitles": sum(n - 1 for n in Counter(norm(i["title"]) for i in feed.values()).values()),
        "offHost": sum(not i["onHost"] for i in feed.values()),
        "undated": len(feed) - len(dated),
        "midnightOrNoonTimes": sum(i["published"].strftime("%M%S") == "0000" and i["published"].hour in (0, 12)
                                   for i in dated),
        "headlineOnly": len(thin), "fullContent": sum(bool(i["content"]) for i in feed.values()),
        "feedChars": spread(map(len, bodies)),
        "captureChars": spread(len(row["body"]) for row in capture.values()),
        "newestAgeMinutes": round(min((fetched_at - i["published"]).total_seconds() for i in dated) / 60),
        "itemAgeHours": spread((fetched_at - i["published"]).total_seconds() / 3600 for i in dated),
        "captured": len(capture), "sharedByUrl": sum(k in capture for k in feed), "shared": len(pairs),
        "publishTimeGapMinutes": spread(abs((feed[k]["published"] - published[v]).total_seconds()) / 60
                                        for k, v in pairs.items() if feed[k]["published"] and published[v]),
        "windows": {},
    }
    for name, hours in WINDOWS.items():
        start = captured_at - timedelta(hours=hours)
        crawl = {k for k, stamp in published.items() if stamp and start <= stamp <= captured_at}
        fed = {k for k, i in feed.items() if i["published"] and start <= i["published"] <= captured_at}
        # Membership comes from the capture's own dates, so a differing feed date does not count as a loss.
        kept = crawl & set(pairs.values())
        result["windows"][name] = {"captured": len(crawl), "capturedAlsoInFeed": len(kept),
                                   "feed": len(fed), "feedNotCaptured": len(fed - pairs.keys()),
                                   "feedNeverSeenByWorker": len(fed - pairs.keys() - ledger)}
    text = {**older, **capture}
    texts = [(feed[k], text[pairs.get(k, k)]) for k in feed if pairs.get(k, k) in text]
    return result, texts


def article(row, title, body, published):
    return {"id": row["id"], "url": row["url"], "title": title, "body": body, "source": row["source"],
            "publishTime": published, "crawledAt": row["crawledAt"]}


def write(path, rows):
    path.mkdir(parents=True, exist_ok=True)
    (path / "articles.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feeds", type=Path, required=True, help="folder with <name>.xml files")
    parser.add_argument("--capture", type=Path, required=True, help="Article JSONL folder nearest to the feed fetch")
    parser.add_argument("--older", type=Path, nargs="*", default=[], help="earlier captures, used only for paired text")
    parser.add_argument("--ledger", type=Path, required=True, help="copy of crawl-ledger.db")
    parser.add_argument("--captured-at", type=when, required=True)
    parser.add_argument("--fetched-at", type=when, required=True)
    parser.add_argument("--out", type=Path, required=True, help="private folder for exports, never commit it")
    args = parser.parse_args()

    connection = sqlite3.connect(args.ledger)
    ledger = {key(url) for (url,) in connection.execute("SELECT canonical_url FROM fetched_articles")}
    connection.close()
    report, full, fed, headline, lead, exports, baseline = {}, [], [], [], [], [], []
    for name, host in HOSTS.items():
        items = read_feed(args.feeds / f"{name}.xml", host)
        capture = read_captures([args.capture], host)
        older = read_captures(args.older, host)
        report[name], texts = compare(items, capture, older, ledger, args.captured_at, args.fetched_at)
        report[name]["pairedTexts"] = len(texts)
        size = int(median(len(i["content"] or i["summary"]) for i in items))
        for item, row in texts:
            # Same id, date and headline in each version, so only the text differs.
            body = item["content"] or item["summary"]
            full.append(article(row, row["title"], row["body"], row["publishTime"]))
            fed.append(article(row, row["title"], body or row["title"], row["publishTime"]))
            headline.append(article(row, row["title"], row["title"], row["publishTime"]))
        for row in {**older, **capture}.values():
            baseline.append(row)
            lead.append(article(row, row["title"], row["body"][:max(size, 1)], row["publishTime"]))
        for item in items:
            exports.append({"id": hashlib.sha256(item["url"].encode()).hexdigest(), "url": item["url"],
                            "title": item["title"], "body": item["content"] or item["summary"], "source": host,
                            "publishTime": item["published"] and item["published"].isoformat(),
                            "crawledAt": args.fetched_at.isoformat()})
    for folder, rows in {"paired-full": full, "paired-feed": fed, "paired-headline": headline, "all-full": baseline,
                         "all-lead": lead, "audit-feed": exports}.items():
        write(args.out / folder, rows)
    captured = [row for host in HOSTS.values() for row in read_captures([args.capture], host).values()]
    write(args.out / "audit-baseline", captured)
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
