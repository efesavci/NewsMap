# NM-030 findings

**The gate rejects most genuine pairs, mainly because of the hours between publication times. Softening that raises fresh-news recall from 0.37 to
0.51 and F1 from 0.54 to 0.66, but false merge pairs rise from 4 to 17. Do not adopt it in production yet.**

## Why recall stops at 48%

On the NM-026 news, NM-019 finds 48% of same-event pairs even when every pair is proposed. Compared alone, 154 of the 283 genuine pairs fail the
gate, the classifier that must give at least 0.5 to "same event". For 107 of them it is the only objection. The next rule, shared names, rejects 44, and is
the only objection for 6. The NM-021 news gives the same picture ([DIAGNOSIS.md](DIAGNOSIS.md)).

The publication gap drives it. The gate accepts 72 of 77 genuine pairs published within an hour of each other, but 9 of 133 published more than
12 hours apart. Setting only the gap to a typical accepted value rescues 86 of the 154. Likely cause: the classifier was trained mostly on
synthetic reports, where a long gap nearly always meant a different event. Real coverage of one event runs over days.

The gap also does real work. Without it, close pairs of different events that pass rise from 26 to 111 of 176. So it cannot simply go.

## What was tried

The arm chosen on seen data counts a gap of up to 30 hours as zero when the pair shares a place, a named entity or two distinctive headline terms, unless one
headline announces a repeat ("again", "third", "aftershock"). The gate moves from 0.5 to 0.55. On tuning data F1 rose from 0.643 to 0.703
with 21 false merge pairs against 22.

## Fresh news, scored once

226 reports, 72 events, 480 same-event pairs, none seen before.

| | Precision | Recall | F1 | False merge pairs | Event pairs joined |
| --- | --- | --- | --- | --- | --- |
| NM-019 | 0.98 | 0.37 | 0.54 | 4 | 2 |
| **Candidate** | 0.94 | 0.51 | 0.66 | 17 | 5 |
| NM-019, every pair proposed | 0.96 | 0.46 | 0.62 | 9 | |
| Candidate, every pair proposed | 0.93 | 0.59 | 0.72 | 21 | |

The F1 gain is +0.05 to +0.19 (90% interval over events). Recall gains 0.07 to 0.22, and precision changes by -0.14 to +0.01.

- **The tuning promise on false merges did not hold.** All 13 extra pairs join consecutive steps of one story: King Harald's grave illness with his
  death a day later (6), hoax threats to schools on 11 and 12 November (6), and the memorials with the procession (1).
- **Repeated events** gain: F1 0.59 to 0.75, false merge pairs 3 to 9.
- **Follow-ups lose**: precision 1.00 to 0.46, F1 0.70 to 0.43. Only 15 same-event pairs, so the size is uncertain, but the direction fits the cause.
- **Seen regression sets**: F1 falls on NM-011 (0.85 to 0.82) and NM-017 (0.87 to 0.79), holds on NM-018 and rises on NM-019 (0.26 to 0.29). False merge pairs
  rise from 3 to 14 over the four.
- **Runtime**: no meaningful cost. Gate and replay take about 1 ms per report for both, and the guard adds 0.2 ms. Extraction and features, the same for
  both, take 12 ms. Embedding is not counted.

## Other arms

- Raising or lowering the gate threshold alone does not help. Tuning kept 0.5.
- Refitting on seen real news gives F1 0.69 to 0.72 on fresh news with 16 to 24 false merge pairs, and does better without the gap column. It loses heavily on
  the synthetic regression sets (NM-017: 0.87 to about 0.6), so it lost on tuning.
- The shared-evidence guard cost more than it saved here: without it, F1 is 0.79 with 21 false merge pairs. That variant had 91 on tuning data
  against a limit of 22, so this is an observation made after scoring and not a recommendation.

## Limits

- Labels are Wikipedia citations, with event boundaries that are sometimes finer than a reader would draw, such as one hoax wave split by day.
- 188 of 226 reports have only a headline and 195 have only a date, set to 18:00 UTC. "Up to 30 hours" therefore often means "same or next day".
- One set of 72 events, with few large stories. The false merges come from a handful of events.
- The guard's words and the one grid refinement were chosen after reading the fresh headlines, before any scoring. This was not a blind test.
- Codex's review found the separate ceremonies, and a bill against its vote, rightly distinct. The labels for ongoing illness updates still need a second reader.

## Recommendation

1. Keep production and NM-019 as they are. The candidate finds more, but joins follow-up stories that NM-019 keeps apart.
2. The missing evidence is what changed between two reports of one story, such as "gravely ill" and "dies", or "new" threats a day later. A step that
   detects such a change of state is the next thing to test, with the softened gap behind it.
3. Use this fresh set as tuning data from now on. A further claim needs new news.
