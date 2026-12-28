# NM-038 results

Each set was scored once at the frozen setting. A false merge is a joined pair that is not the same occurrence. Every false merge on both sets was a `next-step` pair, none joined unrelated stories.

## Both sets

| Set | Arm | Correct merges | False merges | Precision | Recall | F1 | Mixed events | ms per report |
|---|---|---|---|---|---|---|---|---|
| Crawled, 199 reports | Live matcher | 18 of 27 | 13 | 0.581 | 0.667 | 0.621 | 5 | 0.03 |
| | With step check | 10 of 27 | 11 | 0.476 | 0.370 | 0.417 | 4 | 0.17 |
| Targeted, 107 reports | Live matcher | 38 of 60 | 30 | 0.559 | 0.633 | 0.594 | 10 | 0.12 |
| | With step check | 34 of 60 | 6 | 0.850 | 0.567 | 0.680 | 2 | 0.34 |

Runtime is matching only, without embedding. The crawled set ran on the Mac, the targeted set on a cloud CPU.

## Decision rule

| Needed on both sets | Crawled | Targeted |
|---|---|---|
| Removes at least 25% of false merges | 15%, fails | 80%, passes |
| Recall falls by at most 0.05 | 0.297, fails | 0.067, fails |
| F1 does not fall | falls 0.204, fails | rises 0.086, passes |

90% intervals of the change, check minus live:

| | Precision | Recall | F1 | False merges |
|---|---|---|---|---|
| Crawled | -0.151 to 0.063 | -0.453 to 0.000 | -0.337 to 0.016 | -4 to 0 |
| Targeted | 0.169 to 0.415 | -0.160 to 0.000 | 0.013 to 0.158 | -37 to -12 |

## Hard cases, targeted set

Six stories each. Counts are small, so read them as direction only.

| Case | Correct merges, live / check | False merges, live / check | Precision | Recall | F1 |
|---|---|---|---|---|---|
| Ongoing conflicts | 10 / 8 of 19 | 15 / 2 | 0.400 / 0.800 | 0.526 / 0.421 | 0.455 / 0.552 |
| Announced or implemented | 5 / 4 of 9 | 4 / 0 | 0.556 / 1.000 | 0.556 / 0.444 | 0.556 / 0.615 |
| Illness or death | 8 / 7 of 9 | 8 / 4 | 0.500 / 0.636 | 0.889 / 0.778 | 0.640 / 0.700 |
| Attacks at the same place | 15 / 15 of 23 | 3 / 0 | 0.833 / 1.000 | 0.652 / 0.652 | 0.732 / 0.789 |

## Signals

Descriptive only, seen after scoring. Correct merges / false merges.

| Check without | Crawled | Targeted |
|---|---|---|
| nothing (full check) | 10 / 11 | 34 / 6 |
| phase | 10 / 11 | 36 / 12 |
| repeat | 10 / 11 | 34 / 9 |
| day | 18 / 12 | 35 / 8 |
| wave | 10 / 11 | 33 / 17 |

## Labels

- Crawled: 165 pairs: 79 different, 58 next step, 27 same, 1 unclear. Counting the unclear pair either way changes F1 by at most 0.011.
- Targeted: 60 same and 160 next-step pairs inside stories. The second reader left 1 unclear and agreed on 218 of the other 219 (kappa 0.988).
  On pairs both readers agree on, F1 is 0.581 for the live matcher and 0.667 with the check.

In `results.json`, `unlabelled` under `cases` only counts joins that belong to the other cases.
