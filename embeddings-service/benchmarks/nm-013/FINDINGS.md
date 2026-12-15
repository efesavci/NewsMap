# NM-013 findings, 2026-12-14

Source: `RESULTS.md` from the CPU workflow run on this branch (GitHub runner, fp32). Small synthetic sets: 55 evaluation and 71 tuning articles, so one pair moves F1 by several points. Treat these as directions to test on the laptop and the private crawl, not as a decision.

## Summary

| On frozen NM-011 | Precision | Recall | F1 | Merged events | Split events |
| --- | --- | --- | --- | --- | --- |
| Production (Jina, persistent, 0.82) | 0.95 | 0.53 | 0.68 | 1 | 13 |
| Jina, persistent, threshold tuned to 0.74 | 0.76 | 0.86 | 0.81 | 3 | 3 |
| Jina + HDBSCAN | 0.90 | 1.00 | 0.95 | 1 | 0 |
| Jina, contextual matcher | 0.82 | 0.78 | 0.80 | 2 | 6 |
| **Qwen3-0.6B + HDBSCAN** | 0.90 | 1.00 | 0.95 | 1 | 0 |
| BGE-M3 + HDBSCAN | 0.90 | 1.00 | 0.95 | 1 | 0 |

## What the numbers say

1. **Splits are fixable, merges are the price.** Lowering the production threshold from 0.82 to 0.74 fixes 10 of the 13 split events, but triples the merged events (E03+E04, E21+E22, E23+E24). No threshold on the current matcher gets both.
2. **HDBSCAN reaches 0.95 F1 on NM-011 with all three models, but NM-011 flatters it.** NM-011 has no singleton articles, and HDBSCAN with `min_cluster_size=2` tends to pair every article with something. On the tuning set, which has 10 singleton distractors, Jina + HDBSCAN pulled 4 of the 10 singletons into events (precision 0.69).
3. **Qwen3-Embedding-0.6B is the strongest candidate.** With HDBSCAN it scored 1.00 on the tuning set, kept all 10 singletons alone and made a single NM-011 merge (the two ferry capsizes, E07+E08, six days apart). BGE-M3 kept 8 of 10 singletons and Jina kept 6.
4. **HDBSCAN is fragile.** Only `min_samples=1` with `epsilon=0` works. Across the 64 settings, median tuning F1 is 0.05 for Jina, 0.59 for Qwen3 and 0.48 for BGE-M3. Any non-zero epsilon merges large groups. It is also a batch method, so it cannot keep stable event IDs on its own (see the proposals below).
5. **The contextual matcher overfit.** It was best on tuning for Jina (0.89 F1) but dropped to 0.80 on NM-011. The event-type check doesn't stop E21+E22, because the earnings headline also says "recall". It isn't worth pursuing in this form.
6. **The production matcher doesn't carry over to other models.** Its cosine floors (0.78, 0.89, 0.94, 0.96) are fixed in code for Jina's scale. With Qwen3 or BGE-M3 it barely matches (BGE-M3 recall 0.08), even at the lowest swept threshold. Switching models means recalibrating those constants, not only the threshold.
7. **The E21+E22 merge (same CEO, recall versus results the next day) shows up in every Jina setup and in both BGE-M3 setups that match anything.** Qwen3 with HDBSCAN or the persistent matcher keeps them apart.

## Cost on the CPU runner (laptop numbers come tomorrow)

| Model | Peak RSS while embedding | Steady throughput |
| --- | --- | --- |
| Jina v3 (production) | 5.1 GB | 3.0 texts/s |
| Qwen3-0.6B | 3.1 GB | 4.3 texts/s |
| BGE-M3 | 3.4 GB | 7.6 texts/s |

Matching time is negligible for every method at this size: about 0.1 s for persistent (SQLite) and under 0.01 s for HDBSCAN and the contextual matcher.

## Proposals (need agreement before any production change)

- **P1, laptop, tomorrow:** run the README runbook on the RTX 3060 and record fp16 GPU memory and throughput. Check that the quality numbers match CPU within rounding. Then run `private` with Qwen3 and Jina on the 447-article crawl and compare event counts, singleton share and largest event, without labels.
- **P2, labels:** hand-label about 60 articles from the private crawl into events, locally and gitignored, as a second evaluation set with a realistic share of singletons. This is the deciding test between Jina persistent and Qwen3 + HDBSCAN, because singleton behaviour is where they differ.
- **P3, design, if P1 and P2 hold up:** a shadow mode that keeps persistent IDs. Every half hour, run HDBSCAN over the active window (336 h) and map each cluster to the existing event that holds most of its members, creating a new stable ID only for clusters with no existing members. It would run beside production and log the differences, with no change to what users see.
- **P4:** if Qwen3 is adopted, recalibrate the persistent matcher's fixed cosine constants for it on the tuning set, because HDBSCAN alone leaves no incremental fallback.
- **P5, coordination with NM-014:** location results use events grouped at production 0.82. Any grouping change means re-running Codex's location pilot.

## Follow-up, 2026-12-15: hybrid clustering with persistent IDs

Codex ran tuned Jina + HDBSCAN on the 447 real articles. It made 256 events instead of 371, merged unrelated helicopter crashes in Somalia and Indonesia with an airline relaunch in Somalia and a drone attack in Sudan, and seven clusters spanned more than 72 h. Plain HDBSCAN is therefore not a candidate, despite its NM-011 score.

The hybrid (`experiments/hybrid.py`) keeps the production matcher and its IDs and only adds merges that pass time-span, country, event-type and entity checks. It was tuned on the tuning set, which now includes synthetic look-alikes of those failures (T28 to T31), and scored once on frozen NM-011 (CPU workflow run, 2026-12-15).

| Frozen NM-011 | Precision | Recall | F1 | Merged events | Split events | Events over 72 h |
| --- | --- | --- | --- | --- | --- | --- |
| Production (Jina, persistent, 0.82) | 0.95 | 0.53 | 0.68 | 1 | 13 | 0 |
| Jina hybrid | 0.88 | 0.81 | 0.84 | 2 | 6 | 0 |
| Qwen3-0.6B hybrid | 0.84 | 0.86 | 0.85 | 2 | 4 | 0 |
| BGE-M3 hybrid | 0.89 | 0.86 | 0.87 | 2 | 4 | 0 |

- Every hybrid keeps persistent IDs (the earliest event wins, absorbed IDs become aliases) and no event spans more than 72 h. With merges turned off, it reproduces production exactly; a unit test checks this.
- On the tuning set, Qwen3 hybrid scored best (F1 0.97, 2 false merge pairs), ahead of Jina hybrid (0.92) and BGE-M3 hybrid (0.93).
- The remaining NM-011 merges are the same-person cases. E21+E22 (recall and results stories about the same CEO) gets past the event-type check because the results headline also says "recall". E03+E04 (a minister who resigns, then two days later is appointed elsewhere) gets past it because "to lead" names no event type. This needs better event-type detection, which overlaps Codex's topic classification.
- No setup merged the synthetic look-alikes, not even plain HDBSCAN. So they are easier than the real failure, and only the private 447-article run can show whether the place and event-type checks stop it.

Next: on the RTX laptop, run the `private` command for each model on `events-0.82.json` with `--review`. Compare event counts, events over 72 h and the checks that blocked merges with Codex's 256 and 371 events. Then check the review sheet by eye for the Somalia, Indonesia and Sudan clusters. Labelling about 60 articles (`--labels`) would decide the model.
