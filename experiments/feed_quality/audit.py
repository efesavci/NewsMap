"""Compare two local Article JSONL exports from the same observation window."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit


def instant(value):
    try:
        stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return stamp.timestamp() if stamp.tzinfo else None
    except (AttributeError, ValueError, TypeError):
        return None


def read(path):
    files = sorted(path.glob('*.jsonl')) if path.is_dir() else [path]
    if not files:
        raise ValueError('Provide a JSONL file or directory containing JSONL files')
    by_host = defaultdict(list)
    for file in files:
        with file.open(encoding='utf8') as stream:
            for n, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                url = urlsplit(row.get('url') or '')
                if url.scheme not in ('http', 'https') or not url.hostname:
                    raise ValueError(f'{file}:{n}: missing or invalid article URL')
                # Keep identity-bearing query parameters, drop fragments and known trackers.
                query = tuple(q for q in url.query.split('&') if q and
                              not q.lower().startswith(('utm_', 'fbclid=', 'gclid=')))
                key = (url.path or '/', query)
                by_host[url.hostname].append((key, row))
    return by_host


def normalize(text):
    return ' '.join((text or '').casefold().split())


def compare(old, feed):
    result = {}
    for host in sorted(old.keys() | feed.keys()):
        baseline = {key for key, _ in old.get(host, [])}
        rows = feed.get(host, [])
        first = {}
        for key, row in rows:
            seen = instant(row.get('crawledAt'))
            if key not in first or (seen is not None and
                                    (first[key][0] is None or seen < first[key][0])):
                first[key] = (seen, row)
        shared = len(baseline.intersection(first))
        delays = []
        thin = 0
        for seen, row in first.values():
            body = normalize(row.get('body'))
            thin += not body or body == normalize(row.get('title'))
            published = instant(row.get('publishTime'))
            if published is not None and seen is not None and seen >= published:
                delays.append((seen - published) / 60)
        result[host] = dict(baseline=len(baseline), feed=len(first), shared=shared,
                            baseline_only=len(baseline)-shared, feed_only=len(first)-shared,
                            retained_pct=round(100*shared/len(baseline), 1) if baseline else None,
                            feed_duplicates=len(rows)-len(first), headline_only=thin,
                            usable_delays=len(delays),
                            median_minutes=round(median(delays), 1) if delays else None)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('feed', type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(read(args.baseline), read(args.feed)), indent=2))
