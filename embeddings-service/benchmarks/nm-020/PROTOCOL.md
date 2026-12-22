# NM-020 evaluation protocol

Committed together with `real.json`, before any NM-020 matcher code. `tests/test_nm020_fixtures.py` pins its SHA-256.

## The private 60-pair evaluation is not used

Its articles, pairs and labels were not available to this work and are not in this repository. Only the aggregates Efe
gave in the task were known: 0.82 matcher at precision 1.00 and recall 0.65, eight misses, all at cosine 0.884 to 0.931
and less than 24 hours apart. Those aggregates motivated the task. No threshold, feature or model is chosen to fit them.

## Data

| Set | Role |
| --- | --- |
| `real.json` (59 public reports, 25 events, August to November 2026) | Held out, scored once after the configuration is frozen |
| HLGD test split (real headlines, human same-event labels) | Held out, scored once. Headlines only, no leads |
| NM-011, NM-017, NM-018 and NM-019 held-out sets | Existing benchmarks. Seen in earlier tasks, so comparison and regression only |
| NM-013, NM-017, NM-018 (dev) and NM-019 tuning sets, HLGD train and validation splits | Fitting and choosing everything |

`real.json` was collected by web search for public stories, choosing groups of outlets reporting one event and then
look-alikes near them in time (other Nobel prizes, central bank decisions on one day, serial strikes on Ukraine, two
ferry sinkings on one day, mine accidents). No embedding or matcher was run while choosing. Limits:

- Labels are by one annotator (Claude), who also wrote the matcher. They follow the NM-011 rule: updated tolls and late
  details of one incident are the same event, separate strikes or decisions are not.
- Headlines are as published. Leads are one short sentence: `quoted`, `truncated` (cut short and closed off by hand)
  or `paraphrased` (by the page reader or shortened by hand). Production excerpts are longer.
- `timeKnown: false` means the page gave only a date, and the hour is an assumption.
- Overlap with the private crawl cannot be checked from here. The stories end on 3 November 2026.

## Rules

1. Development runs never compute scores on the held-out rows. `FROZEN` marks the commit after which they are scored.
2. Later fixes are reported as post-hoc rows, not as replacements.
3. The first pass is the production `EventMatcher` at 0.82, unchanged. The second pass sees only what it rejected.
4. Primary measure: same-event pairs recovered against false merge pairs added, after replaying each set in order.

## Chosen on tuning data, before any held-out score

- One logistic regression over all evidence groups. HLGD train and validation are in the fit: without them it looked
  better on the synthetic fixtures (39 of 69 recovered) but was wrong on about half of what it joined in real headlines.
- Precision floors: added pairs at least 95% right on the fixture tuning sets, and on HLGD at least as often right as
  the pairs production accepts there (0.68). A single 95% floor over everything cannot be met: production itself
  is at 0.62 and 0.79 on HLGD.
- A publication gap limit (24 h, 48 h or none) entered the search because nearly all tuning false merges were follow-ups
  one to eleven days later. 24 h won. The private aggregates also mention 24 hours, so read this as not fully independent.
- The headline configuration is `second pass` in the report. All other rows are ablations or baselines, tuned by the
  same rule.
