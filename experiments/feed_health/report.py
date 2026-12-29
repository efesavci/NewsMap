"""Per-publisher reliability figures from the worker's own records. Reads the databases, never writes or uses the network.

python3 experiments/feed_health/report.py [--root PROJECT] [--since 2026-12-28T14:01Z] [--json]
"""
import argparse
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from statistics import median
import sys
from urllib.parse import urlsplit

# The worker reads every 30 minutes. A longer break means the computer slept or the feed was waiting after a failure.
REGULAR = timedelta(minutes=45)
LATE = timedelta(hours=1)
QUIET = timedelta(hours=24)


def instant(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)


def open_readonly(path):
    if not path.is_file():
        raise SystemExit(f'Not found: {path}')
    return sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro', uri=True)


def load_reads(database):
    """One row per publisher and run. The crawler's runs name section pages, so a run with a path is not a feed run."""
    runs = defaultdict(list)
    for run, started, source, candidates, new, known, failed, reasons in database.execute("""
            SELECT r.run_id, r.started_at, s.source, s.candidates, s.new_articles, s.known_skipped, s.failed_articles, s.reasons
            FROM pipeline_source_runs s JOIN pipeline_runs r USING (run_id)"""):
        url = urlsplit(source)
        runs[run].append((bool(url.path.strip('/')), url.hostname, dict(at=instant(started), candidates=candidates, new=new,
                          known=known, failed=failed, reasons=json.loads(reasons or '{}'))))
    reads = defaultdict(list)
    for rows in runs.values():
        if any(section for section, _, _ in rows):
            continue
        for _, host, read in rows:
            reads[host].append(read)
    for rows in reads.values():
        rows.sort(key=lambda read: read['at'])
    return reads


def load_articles(database):
    articles = defaultdict(list)
    for source, fetched, published in database.execute(
            'SELECT source, first_fetched_at, published_at FROM fetched_articles'):
        try:
            published = instant(published)
        except (AttributeError, TypeError, ValueError):
            published = None
        articles[source].append((instant(fetched), published))
    for rows in articles.values():
        rows.sort(key=lambda row: row[0])
    return articles


def answered(read):
    """True when at least one of the publisher's feeds gave an answer, changed or not."""
    return read['candidates'] > 0 or 'feed_not_modified' in read['reasons'] or (
        not read['failed'] and 'feed_waiting_retry' not in read['reasons'])


def summarize(reads, articles):
    good = [read for read in reads if answered(read)]
    result = dict(reads=len(reads), answered=len(good), failures={}, first_read=None, last_read=None)
    for read in reads:
        for reason, count in read['reasons'].items():
            if reason.startswith('feed_') and reason != 'feed_not_modified' or reason == 'io_error':
                result['failures'][reason] = result['failures'].get(reason, 0) + count
    if not good:
        return result
    first, last = good[0]['at'], good[-1]['at']
    result.update(first_read=first.isoformat(), last_read=last.isoformat())

    # Which read brought each article, by time.
    backfill, regular, catch_up, late, delays, undated, future = 0, 0, 0, 0, [], 0, 0
    for fetched, published in articles:
        if fetched < first:
            continue
        index = max(i for i, read in enumerate(good) if read['at'] <= fetched)
        if published is None:
            undated += 1
        elif abs((fetched - published).total_seconds()) < 60:
            # The worker writes its own clock when a time is missing, unreadable or in the future.
            future += 1
        if index == 0:
            backfill += 1
            continue
        previous = good[index - 1]['at']
        on_time = good[index]['at'] - previous <= REGULAR
        regular += on_time
        catch_up += not on_time
        if published is not None:
            if previous - published > LATE:
                late += 1
            if on_time:
                delays.append((fetched - published).total_seconds() / 60)
    hours = (last - first).total_seconds() / 3600
    arrivals = regular + catch_up
    result.update(
        hours=round(hours, 1), backfill=backfill, arrivals=arrivals, arrivals_regular=regular, arrivals_catch_up=catch_up,
        per_day_estimate=round(arrivals / hours * 24, 1) if hours >= 6 else None,
        listed_late=late, delay_minutes=round(median(delays), 1) if delays else None,
        undated=undated, clock_as_time=future)

    dated = [published for _, published in articles if published is not None]
    newest = max(dated, default=None)
    result['newest_age_hours'] = round((last - newest).total_seconds() / 3600, 1) if newest else None

    breaks = [(b['at'] - a['at'], b) for a, b in zip(good, good[1:]) if b['at'] - a['at'] > REGULAR]
    result['breaks'] = len(breaks)
    result['longest_break_hours'] = round(max((gap.total_seconds() / 3600 for gap, _ in breaks), default=0), 1)
    # Nothing known in a feed that had been read before means that reports may have scrolled off in between.
    result['possible_losses'] = sum(1 for read in good[1:] if read['candidates'] and not read['known'])
    result['empty_answers'] = sum(1 for read in good if not read['candidates'] and not read['reasons'])
    result['full_downloads_without_news'] = sum(1 for read in good[1:] if read['candidates'] and not read['new'])
    result['unchanged_answers'] = sum(read['reasons'].get('feed_not_modified', 0) for read in good)
    for reason in ('no_date', 'headline_only', 'no_title', 'link_old', 'over_limit'):
        result[reason] = sum(read['reasons'].get(reason, 0) for read in good)

    flags = []
    if not answered(reads[-1]):
        flags.append('last read failed')
    if result['empty_answers']:
        flags.append('answered without any report')
    if result['possible_losses']:
        flags.append('reports may be missing')
    if newest and last - newest > QUIET:
        flags.append('no report for a day')
    result['flags'] = flags
    return result


def published_per_day(articles):
    days = defaultdict(int)
    for _, published in articles:
        if published:
            days[published.date().isoformat()] += 1
    return dict(sorted(days.items())[-4:])


def repeated_titles(database, since):
    """Reports of one publisher that share a headline but not an address."""
    seen, repeats, total = defaultdict(set), defaultdict(int), defaultdict(int)
    for source, title, url, matched in database.execute(
            'SELECT source, title, url, matched_at FROM event_articles ORDER BY matched_at'):
        if instant(matched) < since:
            continue
        key = ' '.join(title.casefold().split())
        total[source] += 1
        repeats[source] += key in seen[source]
        seen[source].add(key)
    return {source: [repeats[source], total[source]] for source in total}


def report(root, since=None):
    runs = open_readonly(root / 'data/pipeline-runs.db')
    ledger = open_readonly(root / 'data/crawl-ledger.db')
    try:
        reads, articles = load_reads(runs), load_articles(ledger)
        failing = {row[0]: row[1:] for row in ledger.execute(
            'SELECT feed_url, failures, last_failure, retry_at FROM feed_state WHERE failures > 0')}
    finally:
        runs.close()
        ledger.close()
    if since:
        reads = {host: [read for read in rows if read['at'] >= since] for host, rows in reads.items()}
    reads = {host: rows for host, rows in reads.items() if rows}
    result = dict(publishers={}, failing_feeds=failing)
    for host in sorted(reads):
        result['publishers'][host] = summarize(reads[host], articles.get(host, []))
        result['publishers'][host]['published_per_day'] = published_per_day(articles.get(host, []))
    events = root / 'embeddings-service/outputs/events.db'
    if reads and events.is_file():
        start = min(rows[0]['at'] for rows in reads.values())
        database = open_readonly(events)
        try:
            repeats = repeated_titles(database, start)
        finally:
            database.close()
        for host, publisher in result['publishers'].items():
            publisher['repeated_titles'] = repeats.get(host, [0, 0])
    return result


COLUMNS = [('Reads', 'reads'), ('Answered', 'answered'), ('Hours', 'hours'), ('First-read backlog', 'backfill'),
           ('New since', 'arrivals'), ('Per day, estimate', 'per_day_estimate'), ('Listed late', 'listed_late'),
           ('Median delay, min', 'delay_minutes'), ('Newest, h', 'newest_age_hours'),
           ('Longest break, h', 'longest_break_hours'), ('Flags', 'flags')]


def table(result):
    lines = ['| Publisher | ' + ' | '.join(name for name, _ in COLUMNS) + ' |', '| --- ' * (len(COLUMNS) + 1) + '|']
    for host, row in result['publishers'].items():
        cells = []
        for _, key in COLUMNS:
            value = row.get(key)
            cells.append(', '.join(value) or 'none' if isinstance(value, list) else '' if value is None else str(value))
        lines.append(f'| {host} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=Path('.'))
    parser.add_argument('--since', type=instant)
    parser.add_argument('--json', action='store_true')
    options = parser.parse_args(argv)
    result = report(options.root, options.since)
    print(json.dumps(result, indent=1) if options.json else table(result))


if __name__ == '__main__':
    sys.exit(main())
