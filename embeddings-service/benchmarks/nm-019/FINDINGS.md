# NM-019 findings, 2026-12-15

Source: [RESULTS.md](RESULTS.md), from the CPU workflow run on the frozen code (63e420f, marker in [FROZEN](FROZEN)); a local run with the same pins gave identical numbers. The candidate was chosen on development runs only ([DEV-RESULTS.md](DEV-RESULTS.md), NM-018 dev set in the held-out slot). The NM-019 held-out set was written and frozen before any NM-019 code ([PROTOCOL.md](PROTOCOL.md)) and scored once. Model order in every cell below: Jina v3 / Qwen3-0.6B / BGE-M3.

## Short version

- **Cause of the NM-018 regression.** The NM-018 classifier's strongest same-versus-related signal is the gap in publication hours (weight −2.4 on same vs related for Jina), not the occurrence day. NM-017 tuning, its only training data, has no previews and no late reports, so "published a day or more apart" reads as "a different, follow-up event". NM-018's better time features made that easier to learn.
- **Candidate: explained gaps aligned.** Keep the NM-018 classifier and every feature, but when the time evidence explains a gap, feed the pair to it as if both articles were dated alike and published within a day. A gap is explained when the later article dates its event before its own publication onto the earlier article's day (a late report, including a report that states no day but comes out two to three days later), or the earlier article is a preview scheduled for the later one's day. Firm conflicts and merely compatible pairs keep NM-018's time evidence. Two general extraction repairs: a weekday a headline schedules ("march for Saturday") resolves forward, and a future date in a report ("on sale on May 29") is not its occurrence.
- **On the NM-017 and NM-018 sets it does what was asked**: same recall up, NM-018's precision kept, gated false merges at zero, NM-011 clustering mostly recovered.
- **On the new independent NM-019 set it does not.** Every method fails there, NM-017's included. The candidate roughly doubles NM-018's same recall but stays at 0.21 to 0.38, and the gated hybrid splits most multi-day events. The main causes are extraction that does not transfer (occurrence day accuracy 0.69 against 0.95 on the NM-018 set), reports four to six days late, and reversed-role paraphrases.

Nothing changes in production.

## Pairs

Same-event precision / recall, hard look-alikes called same, and macro F1 change against NM-018 with its 90% family-block interval.

**NM-019 held-out (independent, 39 same pairs, 37 hard look-alikes)**

| Classifier | Same P | Same R | Hard called same | Δ macro F1 vs NM-018 |
| --- | --- | --- | --- | --- |
| NM-017 all aspects | 0.76 / 0.80 / 0.76 | 0.33 / 0.31 / 0.33 | 2 / 3 / 3 | +0.06 / +0.05 / +0.11 |
| NM-018 all aspects | 0.86 / 0.70 / 0.57 | 0.15 / 0.18 / 0.10 | 1 / 1 / 1 | 0 |
| **NM-019 candidate** | 0.57 / 0.68 / 0.65 | 0.21 / 0.38 / 0.28 | 2 / 2 / 2 | −0.00 [−0.05, +0.06] / +0.07 [+0.01, +0.13] / +0.08 [+0.01, +0.15] |
| candidate + role-aware matching | 0.57 / 0.73 / 0.63 | 0.21 / 0.41 / 0.31 | 2 / 2 / 2 | −0.00 / +0.07 / +0.08 |

**NM-018 held-out (post-hoc: NM-019 was diagnosed on it)**

| Classifier | Same P | Same R | Hard called same | Δ macro F1 vs NM-018 |
| --- | --- | --- | --- | --- |
| NM-018 all aspects | 0.93 / 1.00 / 0.94 | 0.48 / 0.56 / 0.56 | 0 / 0 / 0 | 0 |
| **NM-019 candidate** | 0.94 / 0.94 / 1.00 | 0.63 / 0.63 / 0.63 | 0 / 0 / 0 | +0.05 [−0.00, +0.11] / +0.03 [−0.01, +0.08] / +0.04 [+0.01, +0.07] |
| candidate + role-aware matching | 0.95 / 0.95 / 0.90 | 0.67 / 0.74 / 0.67 | 0 / 0 / 1 | +0.06 / +0.04 / +0.04 |

**NM-017 held-out and NM-011**

| Classifier | NM-017 same P | R | hard | NM-011 same F1 |
| --- | --- | --- | --- | --- |
| NM-017 all aspects | 0.57 / 0.62 / 0.62 | 0.82 / 0.84 / 0.79 | 8 / 10 / 9 | 0.84 / 0.89 / 0.86 |
| NM-018 all aspects | 0.86 / 0.85 / 0.82 | 0.84 / 0.87 / 0.84 | 2 / 6 / 4 | 0.77 / 0.83 / 0.79 |
| **NM-019 candidate** | 0.82 / 0.81 / 0.91 | 0.87 / 0.89 / 0.79 | 5 / 8 / 3 | 0.78 / 0.82 / 0.79 |
| candidate + role-aware matching | 0.94 / 0.81 / 0.91 | 0.82 / 0.89 / 0.79 | 2 / 7 / 3 | 0.81 / 0.87 / 0.79 |

At pair level the NM-011 regression is not fixed: NM-011's misses are same-day paraphrases with different wording, which time alignment does not touch. Role-aware matching helps there for Jina and Qwen (+0.03, +0.05).

## Clustering, aspect-gated NM-013 hybrid

F1 and false merge pairs. Gate and merge floor are tuned on the training sets and NM-013 only.

| Method | NM-019 held-out | NM-018 held-out | NM-017 held-out | NM-011 |
| --- | --- | --- | --- | --- |
| hybrid, NM-013 params (no gate) | 0.46 / 0.48 / 0.46, merges 8 / 12 / 15 | 0.62 / 0.69 / 0.62, 13 / 13 / 13 | 0.62 / 0.64 / 0.63, 24 / 35 / 23 | 0.84 / 0.85 / 0.87, 4 / 6 / 4 |
| gated, NM-017 | 0.33 / 0.33 / 0.38, 1 / 1 / 4 | 0.68 / 0.71 / 0.76, 4 / 6 / 4 | 0.63 / 0.68 / 0.65, 18 / 16 / 24 | 0.85 / 0.89 / 0.88, 2 / 0 / 2 |
| gated, NM-018 | 0.19 / 0.35 / 0.27, 0 / 3 / 0 | 0.71 / 0.80 / 0.74, 2 / 0 / 0 | 0.86 / 0.85 / 0.86, 6 / 8 / 6 | 0.81 / 0.84 / 0.81, 4 / 4 / 4 |
| **gated, NM-019 candidate** | 0.26 / 0.44 / 0.36, 1 / 3 / 2 | 0.77 / 0.83 / 0.77, 0 / 0 / 0 | 0.87 / 0.94 / 0.87, 0 / 0 / 0 | 0.85 / 0.85 / 0.85, 2 / 2 / 2 |

- On the three older sets the candidate is the best gated method for every model, with no false merges on the NM-017 and NM-018 held-out sets (NM-018 left 6 to 8 on NM-017) and NM-011 within 0.00 to 0.04 of NM-017's gate (NM-018 was 0.03 to 0.07 behind).
- On the NM-019 held-out set the NM-017, NM-018 and candidate gates are all worse than the ungated hybrid (27 to 35 false split pairs against 23 to 25); only the rejected rows below that loosen time (veto only, or NM-019 tuning data) reach 0.49 to 0.52, at the cost of merges elsewhere. Previews, explainers and four-day-late reports are far apart in cosine, the gate blocks the few merges the floor proposes, and nothing proposes the rest. Recovering these needs a different candidate step (for example an attach rule driven by explained time and shared participants), not only a better classifier.

## What helped and what did not

| Idea | Result |
| --- | --- |
| Occurrence-time confidence and asymmetric windows (a defaulted day is open backwards, a preview headline forwards) | The part that works. Turning them off (`symmetric windows` and `no confidence` rows, identical by construction) drops NM-019 recall from 0.21 / 0.38 / 0.28 to 0.13 / 0.23 / 0.15 and NM-018 recall to 0.56 / 0.56 / 0.59 |
| Time repairs (scheduled weekday forward, future date in a report) | +0.03 to +0.05 same recall on NM-019, no effect elsewhere |
| Window length | 3 days was chosen on dev. 7 days does slightly better on NM-019 (Qwen recall 0.44) with similar precision; the held-out set has more four-to-six-day-late reports than the dev sets |
| Removing the publication gap outright | NM-019 recall up a little (0.26 / 0.44 / 0.33), but NM-011 same recall falls to 0.53 / 0.64 / 0.64 and NM-017 hard look-alikes called same are 7 / 8 / 3. Rejected |
| Also aligning pairs that are only window-compatible | More NM-017 look-alikes (6 / 10 / 5), no consistent recall gain. Rejected |
| NM-019 time features replacing NM-018's | Best NM-019 recall when trained with NM-019 tuning (0.64 to 0.67) but NM-017 precision falls to 0.34 to 0.41 with 22 to 29 hard look-alikes called same. Rejected |
| Role-aware matching (participants matched across roles, conflicts only between named agents) | Small and inconsistent: helps NM-018 recall and NM-011 for Jina and Qwen; in the Qwen gate it brings back 8 NM-017 false merges. Not decisive; reversed-role paraphrases are still missed by every method (6 of 6), because spaCy rarely gives both roles in "England slip to defeat against Pakistan" |
| Training on NM-017 tuning plus the NM-019 tuning set | Higher NM-019 recall (0.46 / 0.59 / 0.44) but 5 to 7 hard look-alikes called same there and NM-017 precision 0.52 to 0.55, gated false merges 17 to 44. 37 articles of previews and late reports teach "different days can be same" without enough counter-examples. Rejected |
| Time as a veto only (classifier without time, P(same) zeroed for firm unexplained conflicts) | NM-019 clustering 0.49 / 0.51 / 0.50 but 11 / 8 / 8 false merges on the NM-018 set. Rejected |

## Why the new set is hard

- **Extraction does not transfer.** NM-018 dates 0.69 of NM-019 held-out articles correctly (0.95 on its own held-out set). Errors include an excerpt's future fixture taken as the occurrence ("The decider is at Edgbaston on Friday"), an explicit date of the earlier event in a follow-up ("seized on June 3") and the next day's "return from Thursday" in an order made on Wednesday. Several of these date a related event onto its parent, which pushes toward false merges, so the candidate only trusts explained gaps.
- **Late reports outside the window.** 34 same pairs involve delayed coverage; the candidate misses 22 to 28 of them. Most are four to six days late and say "last week" or nothing.
- **Previews.** 21 same pairs; 12 to 16 missed. Previews with a stated day are matched when the content is close enough; squad announcements and polls are not.
- **Role reversals.** 6 of 6 missed by every method.

## Limitations

- One author wrote the held-out set, the tuning set and the rules. The held-out set was frozen first, with different stories and month, which limits but does not remove the bias. The private crawl with blind labels remains the fair test.
- Small sets: 39 same pairs on the NM-019 held-out set and 27 on NM-018's. Read the intervals.
- The NM-018 held-out numbers are post-hoc for NM-019: the failure cases were inspected there.

## Recommendations (nothing changes in production)

1. **Keep "explained gaps aligned" as the time handling for the aspect gate** if the gate goes forward: on the sets it was not tuned on (NM-017 held-out, NM-011) it removes the remaining gated false merges and recovers most of NM-011's clustering regression, and on the independent NM-019 pairs it is never meaningfully worse than NM-018 (Jina −0.00, Qwen and BGE +0.07 and +0.08).
2. **Do not ship the gate on this evidence.** On the independent NM-019 set the gate lowers clustering F1 below the ungated hybrid for every model. Before any production use, test a recall step for previews and late reports (attach on explained time plus shared participants) and re-score on a new frozen set.
3. **Fix extraction transfer before more matching work**: excerpt future fixtures, explicit dates after "on" in follow-ups, and the 3-day versus 7-day window, scored on the private crawl with blind day labels (the 447-article RTX session).
4. **Roles still need labelled pairs where roles decide**; rules alone do not recover reversed paraphrases.
