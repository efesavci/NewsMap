# NM-056 evaluation protocol

Committed before any pair was sampled, scored or shown to the model. Later changes go under Amendments.

## Question

How good is the shadow reviewer merged in #63 (`experiments/shadow_review/review.py`, unchanged) on fresh news it has not seen? Two parts, scored apart:

1. **Shortlist**: of the event pairs that report the same occurrence, how many does `candidates()` offer for review, and what else does it offer?
2. **Classifier**: given two reports, how often is the label from local Qwen3 8B right?

## Data

A copy of the Mac's `events.db`, taken 2026-12-29 02:23 UTC and only read. `now` is fixed at 02:20 UTC. Labelled reports are those published from 2026-12-27 01:33 UTC by the five publishers
whose RSS feeds are on: Euronews, The Guardian, The Independent, MercoPress and SAnews. The shortlist itself is built from every event in the window, as in normal use.
Reports stored before the switch to RSS on 28 December came from the page crawler, with longer text. They count as fresh reports of these publishers but not as RSS text, and are reported apart.

## Labels

The reviewer's own four labels, with NM-038's rules for hard cases:

| Efe's category | Reviewer label |
| --- | --- |
| SAME_EVENT | `same` |
| RELATED_DEVELOPMENT | `next-step` |
| DIFFERENT | `different` |
| UNCLEAR | `unclear`, left out of the main scores and scored both ways |

An explainer or another angle on one occurrence is `same`. A reaction, protest, arrest or claim about it is `next-step`. A vote and its result are `next-step`, as the reviewer's prompt says.

Two readings, both by Claude, both before any similarity, rank or prediction is seen:

- **Coding**: every report gets a story and an occurrence, or several possible occurrences when the text does not settle it. This gives a label for every pair, so shortlist recall needs no sampling.
- **Pair sheet**: at least 150 pairs, shuffled, judged one by one from the two texts. The sheet shows no score, stratum or coded label. It decides where the two readings differ, and the disagreements are counted.

A script draws the sheet and may use scores to do so. It does not print them. Strata: shortlisted pairs; not shortlisted at cosine 0.88 and up, 0.75 to 0.88 and below 0.75; pairs the live matcher already joined;
and coded related pairs, with at most half from one story. The ten labels already in `pairs.db` are not opened before the labels are frozen. `labels.sha256` is committed at the freeze.

## Measures

- Shortlist: recall of `same` pairs, share of shortlisted pairs with each label, and the reason each missed pair was left out.
- Classifier: precision and recall for `same`, false merges split into `next-step` and `different`, the confusion matrix, and the share answered `unclear`.
- End to end: `same` pairs both shortlisted and labelled `same`.
- Errors by publisher pair and by completeness: whether the shorter of the two excerpts has under 200 characters.
- Every rate is given with its counts. Results are also given without the largest story, since one story can dominate two days of news.

No threshold, prompt or model is tuned here, and nothing is recommended for automatic merging on the strength of one snapshot.

## Limits known in advance

One reader, who is a Claude model. One 48-hour window. No article text, URL or label file goes to Git, only code and totals.

## Amendments

Made after the 224-pair sheet was read and before any prediction or score was seen:

- The sheet held only 19 `same` pairs, too few to measure classifier recall. Up to 40 more pairs that the coding calls `same` are added, at most half from one story. The reader knew their coded label, so they are
  reported as their own stratum.

Made after the first scoring, to describe the errors. Labels, sheet and main measures are unchanged:

- Added splits by report origin (RSS or crawler), by crawler page text left in an excerpt, and by completeness inside and outside the largest story.
- Added the composition of the live matcher's own events, and an estimate for all offered pairs that weights the 90 sampled ones by story group.
