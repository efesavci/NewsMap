"""Dry run of event retention. It never changes the databases it is pointed at.

Sources are opened read-only and copied into memory. The rehearsal deletes only from
copies it wrote itself in a new temporary directory, so there is no option that could
make this script clean up a live database.
"""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile

LIVE_HOURS = 48     # EventWindow.java: what the map, the brief and My Radar show
MATCH_HOURS = 336   # PipelineScheduler.java and refresh_lifecycle: what a new report can still join
CHILD_TABLES = ('event_updates', 'event_articles')
TABLES = ('events', 'event_articles', 'event_updates')


class Refused(Exception):
    """The plan cannot prove that it is safe, so there is no plan."""


def snapshot(path):
    """An in-memory copy, taken through a read-only connection so the worker is not held up."""
    path = Path(path)
    if not path.is_file():
        raise Refused(f'{path.name} is missing, so its references cannot be checked')
    memory = sqlite3.connect(':memory:')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as source:
        source.backup(memory)
    return memory


def table_names(db):
    return {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def when(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc)


def references(personalization, quality):
    """Events that someone still points at, whatever their age: {event id: {reason}}."""
    for db, name, table in ((personalization, 'saved', 'saved_events'), (personalization, 'followed', 'follows'),
                            (quality, 'feedback', 'event_feedback')):
        if table not in table_names(db):
            raise Refused(f'No {table} table, so {name} events cannot be protected')
    held = {}
    for reason, db, query in (
            # Archiving a saved story only sets a flag, so archived rows count like any other.
            ('saved', personalization, 'SELECT DISTINCT event_id FROM saved_events'),
            ('followed', personalization, "SELECT DISTINCT value FROM follows WHERE upper(follow_type) = 'EVENT'"),
            ('feedback', quality, 'SELECT DISTINCT event_id FROM event_feedback')):
        for event_id, in db.execute(query):
            held.setdefault(event_id, set()).add(reason)
    return held


def reference_clock(events, now):
    """The earlier of the wall clock and the newest news the engine has seen.

    The Mac worker has been off for weeks at a time. Without this, the first run after such a
    gap would expire everything before fresh reports arrive.
    """
    row = events.execute("SELECT value FROM engine_state WHERE key = 'lifecycle_reference_time'").fetchone()
    if row is None:
        raise Refused('The event engine has no lifecycle clock yet')
    return min(now, when(row[0]))


def make_plan(events, personalization, quality, now, match_hours=MATCH_HOURS):
    """Sort whole events into live, matching, held and expired. Reports are never split off their event."""
    held = references(personalization, quality)
    clock = reference_clock(events, now)
    newest, on_map = {}, set()
    for event_id, *times in events.execute("""
            SELECT e.event_id, e.last_published_at, a.publish_time, a.matched_at
            FROM events e LEFT JOIN event_articles a USING (event_id)"""):
        for column, value in enumerate(times):
            if value is None:
                continue
            try:
                stamp = when(value)
            except ValueError:
                stamp = datetime.max.replace(tzinfo=timezone.utc)  # Unreadable, so never old enough.
            newest[event_id] = max(newest.get(event_id, stamp), stamp)
            # The map goes by publication. Keeping goes by arrival too, so a late backfill gets a full window.
            if column < 2 and stamp >= clock - timedelta(hours=LIVE_HOURS):
                on_map.add(event_id)
    groups = {'live': set(), 'matching': set(), 'held': set(), 'expired': set()}
    for event_id, stamp in newest.items():
        if event_id in on_map:
            groups['live'].add(event_id)
        elif stamp >= clock - timedelta(hours=match_hours):
            groups['matching'].add(event_id)
        else:
            groups['held' if event_id in held else 'expired'].add(event_id)
    return {'clock': clock.isoformat(), 'match_hours': match_hours, 'groups': groups,
            'held_reasons': {event_id: held[event_id] for event_id in groups['held']}}


def alert_links(personalization, expired):
    """Alerts keep their own title and text, but opening one asks for the live event."""
    rows = personalization.execute('SELECT event_id, read_at IS NULL FROM notifications').fetchall()
    waiting = personalization.execute(
        "SELECT event_id FROM notification_outbox WHERE status = 'PENDING'").fetchall()
    return {'alerts': sum(event_id in expired for event_id, _ in rows),
            'unread_alerts': sum(bool(unread) and event_id in expired for event_id, unread in rows),
            'queued_deliveries': sum(event_id in expired for event_id, in waiting)}


def late_matches(events, hours):
    """Replay arrivals: how many reports joined an event that this window would have retired before they came?

    `published_after_window` compares publication times alone. A bulk import brings old and new
    reports at once, so it hides losses that a worker running all day would have.
    """
    rows = [(when(matched), when(published), event_id) for event_id, published, matched in events.execute(
        'SELECT event_id, publish_time, matched_at FROM event_articles')]
    activity, newest, clock, previous = {}, {}, None, None
    retired, late, joined, distant = set(), 0, 0, 0
    for matched, published, event_id in sorted(rows):
        # Reports of one run are stored seconds apart. Retention would run between runs.
        if previous is not None and matched - previous > timedelta(minutes=5):
            cutoff = clock - timedelta(hours=hours)
            retired = {known for known, stamp in activity.items() if stamp < cutoff}
        if event_id in activity:
            joined += 1
            late += event_id in retired
            distant += published - newest[event_id] > timedelta(hours=hours)
        newest[event_id] = max(newest.get(event_id, published), published)
        activity[event_id] = max(activity.get(event_id, matched), matched, published)
        clock = published if clock is None else max(clock, published)
        previous = matched
    return {'joined_reports': joined, 'joined_after_window': late, 'published_after_window': distant}


def columns(db, table, schema='main'):
    return [row[1] for row in db.execute(f'PRAGMA {schema}.table_info("{table}")')]


def move_out(copy, retired, expired):
    """Copy whole events to `retired`, check them there, then delete them from `copy`.

    A stop between the two steps leaves rows in both files. Running it again finishes the job.
    """
    with closing(sqlite3.connect(copy)) as db:
        db.execute('ATTACH ? AS retired', (str(retired),))
        db.execute('CREATE TEMP TABLE leaving (event_id TEXT PRIMARY KEY)')
        db.executemany('INSERT INTO leaving VALUES (?)', [(event_id,) for event_id in sorted(expired)])
        db.commit()
        for table in TABLES:
            if not columns(db, table, 'retired'):
                sql, = db.execute("SELECT sql FROM main.sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
                db.execute(sql.replace('CREATE TABLE ', 'CREATE TABLE retired.', 1))
        with db:
            for table in TABLES:
                names = ', '.join(f'"{name}"' for name in columns(db, table))
                db.execute(f'INSERT OR IGNORE INTO retired.{table} ({names}) SELECT {names} FROM main.{table} '
                           'WHERE event_id IN (SELECT event_id FROM leaving)')
        for table in TABLES:
            names = ', '.join(f'"{name}"' for name in columns(db, table))
            missing, = db.execute(
                f'SELECT count(*) FROM (SELECT {names} FROM main.{table} WHERE event_id IN (SELECT event_id FROM leaving) '
                f'EXCEPT SELECT {names} FROM retired.{table})').fetchone()
            if missing:
                raise Refused(f'{missing} {table} rows were not copied intact, so nothing was removed')
        with db:
            for table in (*CHILD_TABLES, 'events'):
                db.execute(f'DELETE FROM main.{table} WHERE event_id IN (SELECT event_id FROM leaving)')


def put_back(copy, retired):
    """Restore retired events whole. One that is back already, or whose reports are, is left out."""
    with closing(sqlite3.connect(copy)) as db:
        db.execute('ATTACH ? AS retired', (str(retired),))
        db.execute("""CREATE TEMP TABLE returning_events AS SELECT event_id FROM retired.events
            WHERE event_id NOT IN (SELECT event_id FROM main.events)
              AND event_id NOT IN (SELECT r.event_id FROM retired.event_articles r
                                   JOIN main.event_articles m USING (article_id))""")
        with db:
            for table in TABLES:
                names = ', '.join(f'"{name}"' for name in columns(db, table, 'retired'))
                db.execute(f'INSERT INTO main.{table} ({names}) SELECT {names} FROM retired.{table} '
                           'WHERE event_id IN (SELECT event_id FROM returning_events)')
        return (db.execute('SELECT count(*) FROM returning_events').fetchone()[0],
                db.execute('SELECT count(*) FROM retired.events').fetchone()[0])


def check(copy, plan):
    """Problems found after a rehearsal. An empty list means the copy is sound."""
    problems = []
    with closing(sqlite3.connect(copy)) as db:
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            problems.append('integrity check failed')
        if db.execute('PRAGMA foreign_key_check').fetchall():
            problems.append('reports or updates without their event')
        left = {event_id for event_id, in db.execute('SELECT event_id FROM events')}
        kept = set().union(*(ids for name, ids in plan['groups'].items() if name != 'expired'))
        if left != kept:
            problems.append(f'{len(kept - left)} events lost, {len(left - kept)} not removed')
        if db.execute("""SELECT 1 FROM events e WHERE article_count !=
                (SELECT count(*) FROM event_articles a WHERE a.event_id = e.event_id) LIMIT 1""").fetchone():
            problems.append('an event lost some of its reports')
    return problems


def rehearse(events, plan):
    """Carry the plan out on a throwaway copy and measure it."""
    folder = Path(tempfile.mkdtemp(prefix='newsmap-retention-'))
    try:
        copy, retired = folder / 'events.db', folder / 'retired.db'
        with closing(sqlite3.connect(copy)) as db:
            events.backup(db)
        before = copy.stat().st_size
        move_out(copy, retired, plan['groups']['expired'])
        problems = check(copy, plan)
        unvacuumed = copy.stat().st_size
        with closing(sqlite3.connect(copy)) as db:
            db.execute('VACUUM')
        result = {'bytes_before': before, 'bytes_after_delete': unvacuumed,
                  'bytes_after_vacuum': copy.stat().st_size, 'bytes_retired': retired.stat().st_size}
        put_back(copy, retired)
        with closing(sqlite3.connect(copy)) as db:
            for table in TABLES:
                order = 'SELECT * FROM ' + table + ' ORDER BY 1'
                if db.execute(order).fetchall() != events.execute(order).fetchall():
                    problems.append(f'{table} differs after putting retired events back')
        return {**result, 'problems': problems}
    finally:
        shutil.rmtree(folder)


def report(events, personalization, quality, now, match_hours=MATCH_HOURS):
    """Counts and sizes only: no titles, addresses, event ids or user ids."""
    plan = make_plan(events, personalization, quality, now, match_hours)
    return {'dry_run': True, 'clock': plan['clock'], 'match_hours': match_hours,
            'events': {name: len(ids) for name, ids in plan['groups'].items()},
            'held_by': dict(Counter(reason for reasons in plan['held_reasons'].values() for reason in reasons)),
            'links_lost': alert_links(personalization, plan['groups']['expired']),
            'late_matches': late_matches(events, match_hours),
            'rehearsal': rehearse(events, plan)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--events', type=Path, default=Path('embeddings-service/outputs/events.db'))
    parser.add_argument('--personalization', type=Path, default=Path('data/personalization.db'))
    parser.add_argument('--quality', type=Path, default=Path('data/event-quality.db'))
    parser.add_argument('--match-hours', type=int, default=MATCH_HOURS,
                        help='how long an event stays joinable; 48 shows what a hard cut would cost')
    args = parser.parse_args()
    if args.match_hours < LIVE_HOURS:
        parser.error(f'Events are on the map for {LIVE_HOURS} hours')
    try:
        with closing(snapshot(args.events)) as events, closing(snapshot(args.personalization)) as personal, \
                closing(snapshot(args.quality)) as quality:
            print(json.dumps(report(events, personal, quality, datetime.now(timezone.utc), args.match_hours), indent=2))
    except Refused as reason:
        parser.exit(2, f'No plan: {reason}\n')


if __name__ == '__main__':
    main()
