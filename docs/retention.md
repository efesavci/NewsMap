# Keeping 48 hours of news without losing saved stories

NM-054, measured on the Mac on 2026-12-29 at 02:25 UTC. Nothing was deleted, changed or scheduled.
"Measured" and "estimated" are kept apart below.

## Findings

1. **Saved and archived stories are safe.** Saving copies the whole event into `personalization.db`. Reading it never touches the live event.
2. **The map already shows 48 hours only.** Old events are hidden, not removed: 289 of 2,529 stored events are inside the window.
3. **Events should not be deleted at 48 hours.** New reports can join an event for 14 days, and 48 of the 536 reports that joined one (9%) were published more than 48 hours after the report before them.
4. **Disk space is not the pressing problem. `events.json` is.** It holds every event ever seen, is rewritten after each run with new reports, and is read in full for each request to the events API.

Proposed rule: show 48 hours, keep events joinable for 14 days, then move them out unless somebody still points at them.

## What is stored (measured)

| File | Size | Rows | Share or cost |
| --- | --- | --- | --- |
| `outputs/events.db` | 15.7 MB | 2,529 events, 3,065 reports, 5,897 updates | 5.1 KB per report |
| `outputs/events.json` | 7.0 MB | the same events | 51% is events older than 14 days |
| `outputs/events-pending.json` | 7.5 MB | the same events, before places are filled in | working copy, left behind after each run |
| `data/personalization.db` | 2.3 MB | 2,209 alerts, 1,934 queued deliveries, 0 saved stories | 0.7 KB per report with today's follows |
| `data/crawl-ledger.db` | 1.4 MB | 2,782 known links | 0.5 KB per report |
| `data/pipeline-runs.db` | 0.1 MB | 66 runs | 1.6 KB per run |
| `data/macos-worker.log` | 2.5 MB | | about 33 KB per run on 28 December, never rotated |

- All six databases pass SQLite's integrity check. No report or update lacks its event.
- Embeddings are not kept per report. The batch files are deleted once processed. Each event keeps one 2 KB average vector.
- That vector makes most event rows fill a whole 4 KB page. Rebuilding a copy with 8 KB pages took it from 15.6 to 12.0 MB.
- 134 links in the ledger have no stored report. They will not be fetched again.
- No real user has a saved story yet, so the saved-story results come from tests, not from real saves.

Not part of the live app: `data/geo-lab` 243 MB, `data/experiment-1000` 49 MB, and the old `outputs/events-0*` and `events-v*` files, 11 MB. The first belongs to NM-014, which is still open. None were touched.

## Who depends on an event

| Reader | What happens when the live event is gone |
| --- | --- |
| Saved and archived stories | Nothing. They are full copies, one per user. |
| Saving a story | Fails with "not found". Only possible for an event that is still live. |
| Matching | A follow-up starts a new event. The vector, title words and names live only in the event row. |
| Followed event | Can never become active again, so followed events are held. |
| Match feedback | Loses the reports it judged, so reviewed events are held. |
| Alerts | Title and text stay. Opening one asks for the live event and shows nothing if it is gone. |
| Alert de-duplication | Keyed on the update id, which is random. An event imported twice alerts twice. |
| Link ledger | Independent, and the only thing that stops a feed report from being imported again. |
| Places set by a model | Carried over from the previous `events.json`, so they go with the event. |

Two orders matter. Alerts must not be removed while their event is still in `events.json`, or the next run creates them again. Ledger rows must outlive the event: feeds skip reports older than 7 days, but a report without a date always counts as new.

## The dry run

    python3 experiments/retention/retention.py

It opens the three databases read-only, copies them into memory and sorts whole events into live, matching, held and expired. It then carries the plan out on a temporary copy, checks it, puts everything back, compares every row and deletes the copy. It has no option to clean up a real database. It prints counts only.

Safeguards:

- An event is held while any user has it saved or archived, follows it or has reviewed it. Holding saved events is a second layer, since the copies do not need it.
- Age counts from the last report's publication or arrival, whichever is later. An unreadable date is never old.
- The clock is the newest news seen, not the wall clock. The worker was off from 22 November to 27 December, and a wall clock would have expired everything on its return.
- If a database or table with references is missing, there is no plan.
- Events are copied and compared before they are removed, in separate transactions. Stopping halfway loses nothing.

Result on the Mac's data (measured):

| | |
| --- | --- |
| On the map now | 289 events |
| Kept for matching | 544 |
| Held (one followed, one reviewed) | 2 |
| Would move out | 1,694 |
| `events.db` before, after | 15.7 MB, 5.6 MB |
| Moved-out file | 9.6 MB |
| Rows that differ after putting them back | 0 |
| Alerts that would open nothing | 1,321, of which 1,277 unread |

Deleting alone frees nothing: the file stayed at 15.7 MB until it was compacted.

Today a 48-hour, 7-day and 14-day window all give the same 1,694, because everything newer arrived within the last two days. The cost of a shorter window shows in the publication gaps instead:

| Window | Joined reports published later than that |
| --- | --- |
| 48 hours | 48 of 536 (9%) |
| 72 hours | 34 (6%) |
| 7 days | 5 (1%) |
| 14 days | 0, by the matcher's own limit |

This is an indication, not a loss rate. Much of the data came from bulk imports, when old and new reports arrive together.

## Growth (estimated)

Straight-line from the measured sizes per report and 48 runs a day. Doubling a copy of `events.db` doubled its size (5.13 KB per report both times). The middle row is what the five live feeds published on 28 December. That one weekday includes some older reports from two feeds added that day.

| Reports a day | | One week | One month | One year |
| --- | --- | --- | --- | --- |
| 100 | `events.db` | 4 MB | 15 MB | 187 MB |
| | `events.json` | 2 MB | 7 MB | 83 MB |
| **171** | `events.db` | 6 MB | 26 MB | 320 MB |
| | `events.json` | 3 MB | 12 MB | 142 MB |
| 400 | `events.db` | 14 MB | 62 MB | 750 MB |
| | `events.json` | 6 MB | 27 MB | 331 MB |

These are additions to today's sizes. The worker log adds about 1.6 MB a day, 0.6 GB a year. With 171 reports a day, everything together adds about 1.3 GB a year, and the Mac has 551 GB free.

With the 14-day rule, `events.db` settles near 12 MB and `events.json` near 5 MB at 171 reports a day, plus held events. The moved-out file still grows by roughly 0.3 GB a year if it is kept.

One saved story takes 2.3 KB on average, 21 KB at most. A thousand saves are about 2 MB, so they need no limit.

## Tests

`embeddings-service/tests/test_nm054_retention.py` (18) drives the real event store and pipeline. `SavedRetentionTest.java` (4) drives the real saved-story, alert, account and ledger stores. All use temporary databases.

- Two users save one event, one unsaves it: the other's copy is unchanged, archived or not, and the event stays held until the last one lets go. Deleting one account leaves the other's copy.
- Recovery: retired events come back row for row, a failure during deletion rolls back, and running it again finishes.
- Re-import: a repeated batch is skipped while its event is kept. Restoring over a re-imported event does not double it.
- Known gap, recorded by a test: once an event is gone, repeating its batch imports it again with new alerts. A list of retired report ids, checked by `has_article`, would close it.

## Proposed order

1. Leave old events out of `events.json`. Efe approved this on 2026-12-29, see below.
2. Rotate the worker log.
3. Add the list of retired report ids, then move old events to a separate file, with a backup first and by hand.
4. Only then decide whether moved-out files are ever deleted.

Steps 2 to 4 are not started.

## The smaller live file (NM-061)

The matching command now leaves an event out of `events.json` once it has been archived for 48 hours. An event is archived 14 days after its last report, so every event a new report can join stays in. The 48 hours let its followers still get the alert that it was archived.

- Nothing is deleted. All events and reports stay in `events.db`.
- Opening an old alert, or saving the story from it, reads the event from `events.db`. It has no map position there, because that was only in `events.json`. Credit rules apply as usual.
- Expected effect on the data above, worked out from the measured shares: 1,737 fewer events and about 60% less, from 7.0 MB to roughly 2.7 MB. To be measured on the Mac after rollout.
- The run history counts events in the live file, so it shows one large drop on the first run.
- To undo it, set the default of `--archived-hours` in `match_events.py` to a very large number. The next run with new reports writes all events again. Positions made by a model for old events come back only from a copy of the earlier `events.json`, so keep one before rollout.
- Update the jar and Python together. Python alone would leave old alerts with nothing to open.
