# Feed reliability

NM-055. First reading, 29 December 2026, 02:01 UTC. All five live feeds work, and no report is known to have been lost. The figures cover 12 hours for three publishers and a single read for the other two, so daily rates are not settled yet.

The figures come from the worker's own databases on the Mac. No extra request was sent to a publisher. To repeat them, with nothing written and no network use:

```sh
python3 experiments/feed_health/report.py
```

## Measured

Feed runs from 28 December 14:01 to 29 December 02:01 UTC. MercoPress and SAnews joined in the last run.

| | Guardian | Independent | Euronews | MercoPress | SAnews |
| --- | --- | --- | --- | --- | --- |
| Reads answered | 14 of 14 | 13 of 14 | 14 of 14 | 1 of 1 | 1 of 1 |
| Backlog in the first read | 18 | 0 | 4 | 10 | 10 |
| New reports since | 23 | 31 | 16 | not known yet | not known yet |
| Listed over an hour late | 1 | 0 | 1 | | |
| Median time from publication to NewsMap, in reads on schedule | 28 min | 17 min | 20 min | | |
| Age of the newest report | 0.5 h | 0.5 h | 3.0 h | 6.1 h | 13.4 h |
| Repeated headlines | 0 of 41 | 0 of 31 | 0 of 20 | 0 of 10 | 0 of 10 |
| Missing or unreadable dates | 0 | 0 | 0 | 0 | 0 |
| Headline only | 0 | 0 | 0 | 0 | 0 |
| Median stored text, cut at 800 characters | 576 | 120 | 167 | 308 | 800 |

- **Backlog and new reports** are kept apart. Everything in a publisher's first feed read is backlog. The crawler had already fetched most of the first three publishers' backlog, so theirs looks small.
- **Repeated headlines** compares reports of one publisher that have different addresses. The same story from two publishers is not counted.
- **Authors** are not stored on main. [PR #62](https://github.com/efesavci/NewsMap/pull/62) adds them.
- **One failure happened:** the Independent timed out at 21:16 UTC. The next run, at 23:31, brought 14 new reports, and 40 known ones were still in the feed, so nothing had scrolled off.
- **Breaks in the schedule** reached 3.1 hours while the Mac slept. After each one the feeds still held known reports.

### Estimate only

Scaled to a day, the 12 hours give about 46 reports from the Guardian, 62 from the Independent and 32 from Euronews. This is one holiday afternoon and evening during the US strikes on Cuba, so treat it as a rough guide.

## Where reports can be lost

| Publisher | Entries used in one read | Publication times they span |
| --- | --- | --- |
| SAnews | 10 | 4.4 hours |
| MercoPress | 10 | 15.5 hours |
| Independent | 27 on 28 December ([comparison](feed-quality-comparison.md)) | 19 hours |

SAnews is the weak spot. On a busy day, a break of about four and a half hours could push reports out of its feed before NewsMap reads them. The report tool flags a read in which nothing was known.

## Faults tested

`FeedReliabilityTest` breaks a local feed over several runs. These all recover without losing a report:

- a server that never answers
- a connection cut in the middle of the feed
- a 503, then an unchanged feed, with the saved validators still in use
- a 429 with `Retry-After`, during which no request is sent, not even for robots.txt
- repeated failures, each with a longer wait
- a robots.txt that fails and comes back

## Silent failures

These were reproduced locally or read in the code. None was seen in the live runs. The run record shows no problem in any of them.

| What happens | What the worker records |
| --- | --- |
| The feed is valid but empty | A normal read with 0 candidates |
| The publisher moves its links to another host or to `http` | The same. The links are dropped without a count |
| The XML stops halfway but the transfer is complete | A normal read. The rest waits until the feed changes |
| A publication time lies in the future | The fetch time is used, without a count |
| Every feed fails, for example without a network | The run ends as `NO_CHANGES`, and `/api/health/feed` says `OK` (from the code) |
| A timeout | Counted as `network_error`, not `timeout`. The wait is the same |

The report tool flags empty reads, reads with nothing known, a failed last read and a publisher without a report for a day.

## Requests and CPU

- **robots.txt is almost half of all requests.** Each run asks for five robots.txt files and six feeds. At 48 runs a day that is 528 requests, 240 of them for robots.txt. Reading each robots.txt once a day would save about 235.
- **Unchanged feeds:** Euronews answered "not modified" 18 times in 28 requests. The Guardian did so once and the Independent once. In 8 more reads those two sent the whole feed although it held nothing new.
- **MercoPress and SAnews** send no validators, so they are downloaded in full each time.
- **A run without new reports** takes 4.5 seconds. One new report takes 18 to 19 seconds, about the same as 20, because the models have to load.

## Next

1. After #59 and #62, count empty feeds, foreign links, cut-off documents and future dates, name timeouts correctly, and report a run in which every feed failed as failed.
2. In the same change, keep robots.txt for a day.
3. Read the report again after a full day with all five publishers, and add daily counts here.
