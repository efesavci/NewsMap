# NM-018 findings, 2026-12-15

Source: [RESULTS.md](RESULTS.md) from the CPU workflow (GitHub runner, fp32, pinned environment). The classifier is fitted on the NM-017 tuning set only. The NM-018 held-out set was scored once with code frozen in 8082ed8. Pair counts are small (27 same and 42 related pairs on the NM-018 held-out set), so read the 90% family-block intervals, not the point values.

## Extraction: clear gains on independent text

NM-018 held-out, per article:

| | NM-017 | NM-018 |
| --- | --- | --- |
| Occurrence day accuracy | 0.85 | 0.95 |
| Moved day (occurrence ≠ publication) P / R / F1 | 1.00 / 0.64 / 0.78 | 0.96 / 0.92 / 0.94 |
| References to other events P / R / F1 | 0.40 / 0.22 / 0.29 | 0.94 / 0.94 / 0.94 |
| Agents P / R / F1 | 0.38 / 0.39 / 0.38 | 0.65 / 0.73 / 0.69 |
| Targets P / R / F1 | 0.30 / 0.14 / 0.20 | 0.82 / 0.73 / 0.77 |

Ablations (one switch off): for time, reading the excerpt matters most (day accuracy 0.62 without it), then relative parts of days (0.82) and the possessive fallback and reference separation (0.88 each). For roles, WordNet common nouns matter most (agent F1 0.49 without), then passive handling (0.52) and reporting verbs (0.59). Event nouns and reversals change little on this set. Development sets were similar (dev day accuracy 0.96, agent F1 0.84, target F1 0.70), so there is no sign of a large dev-to-held-out drop for time; roles fell from 0.84 to 0.69 for agents, as expected for independent text.

## Pairs: fewer false "same" calls, macro F1 gain within noise on the new set

| Macro F1 (NM-018 held-out / NM-017 held-out) | Jina v3 | Qwen3-0.6B | BGE-M3 |
| --- | --- | --- | --- |
| NM-017 all aspects (baseline) | 0.73 / 0.65 | 0.73 / 0.70 | 0.74 / 0.70 |
| NM-017 aspects with NM-018 time | 0.74 / 0.75 | 0.75 / 0.76 | 0.76 / 0.74 |
| NM-017 aspects with NM-018 actors | 0.76 / 0.70 | 0.74 / 0.69 | 0.75 / 0.69 |
| **NM-018 all aspects** | 0.75 / 0.76 | 0.78 / 0.77 | 0.78 / 0.76 |
| Δ vs baseline, NM-018 held-out [90% CI] | +0.03 [−0.04, +0.10] | +0.04 [−0.03, +0.12] | +0.03 [−0.06, +0.11] |
| Δ vs baseline, NM-017 held-out [90% CI] | +0.10 [+0.07, +0.13] | +0.08 [+0.03, +0.14] | +0.06 [+0.02, +0.09] |

1. **Time drives the pair gain.** Swapping only the time extractor raises NM-017 held-out macro F1 by 0.04 to 0.10, with every interval above zero. On the new set the same swap gives +0.01 to +0.02, within noise.
2. **Same-event precision rises sharply, recall falls.** On the NM-018 held-out set same precision goes from 0.62–0.71 to 0.93–1.00, and recall from 0.67–0.74 to 0.48–0.56. Missed same pairs are mostly late reports and previews whose stated days differ by more than a day (the five-day-late victim naming, the Monday preview of a Thursday launch). The classifier learned "different stated days means different event" from NM-017 tuning, where previews and week-late reports do not occur.
3. **Related recall improves** (0.67–0.74 → 0.83–0.90), from the cross-reference features. Related precision stays near 0.5, so "related" still needs a link type, as NM-017 concluded.
4. **Better roles help little at pair level.** NM-018 actors alone add +0.01 to +0.03 and the intervals include zero. Dropping common-noun actors costs 0.05 to 0.06 on the new set, the only role ablation with a visible effect. Role features are trained on NM-017 tuning, whose stories rarely hinge on roles; the data, not the extractor, now limits them.
5. **Hard look-alikes called same:** 0 to 2 of 55 with NM-017 extraction, 0 with NM-018, for every model.

## False merges in the aspect-gated hybrid

| Model | Method | NM-018 held-out F1 | false merge pairs | NM-017 held-out F1 | false merge pairs | NM-011 F1 | false merge pairs |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Jina v3 | NM-013 hybrid | 0.62 | 13 | 0.62 | 24 | 0.84 | 4 |
| Jina v3 | gated, NM-017 aspects | 0.68 | 4 | 0.63 | 18 | 0.85 | 2 |
| Jina v3 | **gated, NM-018 aspects** | 0.71 | 2 | 0.86 | 6 | 0.81 | 4 |
| Qwen3 | NM-013 hybrid | 0.69 | 13 | 0.64 | 35 | 0.85 | 6 |
| Qwen3 | gated, NM-017 aspects | 0.71 | 6 | 0.68 | 16 | 0.89 | 0 |
| Qwen3 | **gated, NM-018 aspects** | 0.80 | 0 | 0.85 | 8 | 0.84 | 4 |
| BGE-M3 | NM-013 hybrid | 0.62 | 13 | 0.63 | 23 | 0.87 | 4 |
| BGE-M3 | gated, NM-017 aspects | 0.76 | 4 | 0.65 | 24 | 0.88 | 2 |
| BGE-M3 | **gated, NM-018 aspects** | 0.74 | 0 | 0.86 | 6 | 0.81 | 4 |

- On the new set, the NM-018 gate leaves 0 to 2 false merge pairs (NM-017 gate: 4 to 6). The one remaining Jina merge is N05+N06, Hungary's compensation demand and Romania's rejection the next day, a related pair.
- On the NM-017 held-out set, false merge pairs fall from 16–24 to 6–8 and clustering F1 rises from about 0.65 to 0.86 for all three models. This set was not used for NM-018 development (`--dev-only` runs never read it), but it shares its author and stories with NM-017 tuning.
- **Regression on NM-011.** NM-011 F1 drops by 0.03 to 0.07 and false merge pairs rise from 0–2 to 4. Pair-level same F1 on NM-011 falls from 0.84–0.89 to 0.77–0.83. NM-011 is easy paraphrase matching; the stricter time features split some true paraphrases with conflicting stated days and the retuned floor admits a few merges. Any production use would need this fixed first.

## Limitations

- One author wrote the held-out set, the dev set and the rules. The held-out set was written first and frozen, from a phenomenon checklist and in a different month, style and set of domains, and WordNet replaces hand word lists for actor decisions (1 of 99 gold actor heads is in a hand list). This limits but does not remove the bias.
- 60 articles and 27 same pairs make the NM-018 held-out intervals wide. The extraction numbers are per article and firmer than the pair numbers.
- The protocol counts a second mention of an already matched actor ("Gulf Star tanker" and "crew" for one gold entry) as a false positive. That is strict and lowers NM-018 precision more than NM-017's, which outputs fewer mentions.
- Local runs with a newer scikit-learn differ slightly from the pinned CI run; RESULTS.md is from CI.

## Recommendations (nothing changes in production)

1. **Keep NM-018 time as the candidate time aspect**, but fix the preview and late-report misses before any use: train on examples with previews and week-late reports (or add them to the tuning set), and let "stated by both" with a reference link count toward same rather than against.
2. **Fix the NM-011 regression first** if the gate goes forward: check which NM-011 paraphrase pairs now split, and test a gate that uses time only to block merges, never to split.
3. **Roles need labelled pairs, not more rules.** Extraction is now reasonable; what is missing is training data where roles decide the label (role swaps, same actors in a different event).
4. **RTX and the 447 articles.** The extractors are CPU-cheap (about 10 ms per article, shared spaCy parse). With some hand-labelled private articles (occurrence day, agents, targets), `nm018` extraction scores would show whether the gains carry over to real news. Optionally compare spaCy's transformer model on the GPU for roles.
