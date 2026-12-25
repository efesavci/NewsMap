# NM-021 findings, 2026-12-24

Source: [RESULTS.md](RESULTS.md) and `results.json`. Gates and weights were frozen on tuning data ([PROTOCOL.md](PROTOCOL.md)), then
the fresh set was scored once. Embeddings are the production model, Jina v3. The private pairs were not available and not used.

## Recommendation

**Do not add the cross-encoder to the gated hybrid. Keep NM-019 alone as the offline reference, and change nothing in production.**

| Fresh news, 96 reports, 305 same-event pairs | Precision | Recall | F1 | False merge pairs | Added time per report |
| --- | --- | --- | --- | --- | --- |
| NM-019 alone | 1.00 | 0.47 | 0.64 | 0 | - |
| NM-019 with cross-encoder (frozen candidate) | 0.96 | 0.50 | 0.66 | 6 | 0.56 s |
| Production matcher, for context | 0.94 | 0.16 | 0.27 | 3 | - |

- The F1 gain is 0.02, with a 90% interval of -0.02 to +0.06: not distinguishable from none.
- The cost is concrete. It joins two separate attacks on the Crimean Bridge (17 and 19 November), which NM-019 keeps apart.
- NM-019's own evidence takes about 0.06 s per report on the same runner. The three cross-encoders add roughly nine times that.

## Why it does not help

- **It raises confidence across the board.** The median same-event probability of true pairs rises from 0.59 to 0.87, but for
  pairs from different bridge attacks the share at or above the gate also doubles, from 13% to 28%
  (one-off check, not in `results.json`). "Hit again" and "second strike" read
  as one story to a cross-encoder.
- **It cannot reach most missed pairs.** The gate only judges what the hybrid proposes. Of the 161 pairs NM-019 misses, 90
  sit below the merge floor (cosine 0.847), so the gate score alone cannot join them. The candidate still misses 151.
- **Leads matter.** Among reports with a lead, recall rises from 0.59 to 0.76 with 3 false merge pairs. Among headline-only
  reports nothing changes (0.45). Production excerpts may therefore show a larger effect in both directions. This slice was not a
  goal set in advance and is small (39 reports).

On the older sets the candidate is mixed: better on NM-011, NM-017, NM-019 and NM-020 real news, worse on NM-018, with 5 false merge
pairs in total against 3.

## What did move recall: training data

Rows trained on all three labelled tuning sets reach recall 0.70 to 0.78 on fresh news, with or without a cross-encoder
(F1 0.82 without, 0.82 to 0.84 with). Three of the four pay with 27 false merge pairs, and all with more than NM-019 on the older sets.

One row stands out: that larger pool with ms-marco-MiniLM alone gives precision 0.99, recall 0.70, F1 0.82 and 3 false merge pairs, at
about 0.07 s per report. **It is a lead, not a result.** The frozen rule had rejected it for 13 false merge pairs in tuning (NM-019: 7),
it was noticed among eleven rows after scoring, and it makes 15 false merge pairs on NM-017 where NM-019 makes none.

## Runtime

GitHub CPU runner, 2 threads. The gate reads 268 article pairs for the 96 reports, each in both orders.

| Model | Seconds | Per report | Peak memory |
| --- | --- | --- | --- |
| ms-marco-MiniLM-L6-v2 | 6.4 | 66 ms | 0.76 GB |
| stsb-distilroberta-base | 23.7 | 247 ms | 1.13 GB |
| nli-MiniLM2-L6-H768 | 23.9 | 249 ms | 1.11 GB |

Runner speed varied about twofold between runs, so read these as orders of magnitude. A larger live event list means more pairs.

## Limits

- 14 events, mostly disasters, attacks and outages with their own Wikipedia article. Routine politics, business and sport are missing.
- Labels come from Wikipedia's editors, but Claude chose the events and wrote the inclusion rules.
- False merges can come almost only from the three bridge attacks, so 0 against 6 rests on one story. The other likely
  look-alikes, two US shootings and two outages in one week, were kept apart by both methods.
- 57 of 96 reports have a headline only, because the outlet refuses automated reading. Most leads are close restatements, and 65
  publication times are assumed. Both methods see the same text and times.
- Eight side stories, such as a lawsuit or condolences, count as the same event under Wikipedia's label. Without them the comparison is the
  same: F1 0.69 against 0.70, false merges 0 against 6.

## Next step, if wanted

Not started, needs Efe's approval: test the larger training pool with MiniLM alone against NM-019 on another fresh set, built around repeated
events (strikes, rate decisions, match series), with a separate rule for "again" and "second" reports. Lowering the merge floor belongs in the
same test, since the floor holds back over half of the missed pairs.
