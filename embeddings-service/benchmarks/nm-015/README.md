# NM-015 · B2 event identity replay

Synthetic replays of the production pipeline (`run_event_pipeline`, threshold 0.82, 336 h window) and of alert generation (`NotificationService`). No model or network access is needed. Tests: `embeddings-service/tests/test_nm015_event_identity.py` and `tests/java/main/newsmap/web/NotificationServiceTest.java`.

## Scenarios

| Scenario | Before | After |
| --- | --- | --- |
| Retry a committed batch | Stable ID, no new updates | Unchanged |
| Retry an older batch after a newer one | Dormant event flipped to ACTIVE with a `STATUS_CHANGED` update, then back on the next run. Event followers got two alerts per flap | Lifecycle clock never moves backwards. No update |
| Article dated a year ahead (bad feed time zone or year) | Every current event was ARCHIVED and dropped from matching | Article times and the lifecycle clock are capped at wall clock plus 1 h |
| Same canonical URL from two feeds | Counted once | Unchanged |
| Same source, same headline, near-identical body (cosine ≥ 0.97), new URL (two feeds of one outlet, re-slugged link) | `REPORT_ADDED` and an alert for event followers. Could also reopen a dormant event | Kept on the event as `REPORT_REPEATED`, which never alerts, reopens or extends the event |
| Same source, same generic headline ("Untitled article", "Live updates") with a different body | New report | Unchanged, still a new report |
| Other outlet with an identical headline | New source, HIGH alert | Unchanged. Syndication is B4 |
| Same source, changed headline, near-identical body | Same event, one `REPORT_ADDED` | Unchanged. Alert now says "new report" instead of "new source" |
| Same source, heavy rewrite (cosine 0.90, new wording) | Opens a second event | Unchanged. Finding below |
| New report after dormancy | Same ID, `REOPENED` | Unchanged |
| Late backfill of an old report into a dormant event | `REOPENED` HIGH alert (plus a HIGH new-source alert), then lifecycle used the old time as "now" | Kept as `REPORT_BACKFILLED`, event stays DORMANT, no alert |
| A report that reopens an event | Two alerts for one article (`REPORT_ADDED` new source and `REOPENED`) | One `REOPENED` alert |
| Same headline template, different country, cosine 0.85 | Separate events | Unchanged |
| Same headline template, different country, cosine 0.90 | Merged | Unchanged. Finding below |

## Findings left for review

These change matching, so production thresholds stay as they are.

1. **Look-alike merge.** "Magnitude 6.1 earthquake strikes northern Chile" and "… eastern Turkey" share enough title tokens (Jaccard 0.5) to pass the strong-paraphrase rule once cosine reaches 0.89. The NM-013 hybrid's country conflict check would block this. Whether real Jina vectors reach 0.89 for such pairs needs the RTX or 447-article run.
2. **Same-source rewrite split.** A rewritten story from the same outlet at cosine 0.90 with new wording opens a new event, which sends a second `CREATED` alert to category and location followers. A same-source continuation rule would need tuning on real data.
3. **Seed-dependent IDs.** Event IDs derive from the first article seen. A full rebuild over different batch boundaries can pick another seed, so IDs are stable for a live store but not across rebuilds from scratch. NM-013 hybrid aliases are the planned answer.
