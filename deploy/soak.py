"""Read-only 72-hour assessment. Run in the backend container."""
import math
import sqlite3
import sys
from datetime import datetime, timedelta, timezone


def assess(connection, now):
    # Allow ten minutes for the most recent scheduled slot to finish.
    cutoff = now - timedelta(minutes=10)
    end = cutoff.replace(minute=cutoff.minute // 30 * 30, second=0, microsecond=0)
    start = end - timedelta(minutes=30 * 143)
    slots = {}
    for timestamp, status, duration, count in connection.execute(
        """SELECT started_at, status, duration_ms, new_articles FROM pipeline_runs
           WHERE trigger_type='SCHEDULED' AND started_at >= ? ORDER BY started_at""",
        (start.strftime('%Y-%m-%dT%H:%M:%S'),)
    ):
        when = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
        slot = when.replace(minute=when.minute // 30 * 30, second=0, microsecond=0)
        if start <= slot <= end and status in ('SUCCEEDED', 'NO_CHANGES'):
            slots[slot] = (duration, count)
    times = sorted(duration for duration, _ in slots.values())
    p95 = times[math.ceil(len(times) * .95) - 1] / 1000 if times else None
    articles = sum(count for _, count in slots.values())
    print('UTC slots:', start, 'through', end)
    print('Successful slots:', len(slots), '/ 144 | p95 seconds:', p95, '| new articles:', articles)
    return len(slots) >= 143 and p95 < 600 and articles > 0


if __name__ == '__main__':
    with sqlite3.connect('file:data/pipeline-runs.db?mode=ro', uri=True) as db:
        sys.exit(0 if assess(db, datetime.now(timezone.utc)) else 2)
