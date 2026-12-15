# NM-017 findings, 2026-12-15

Source: `RESULTS.md` from the CPU workflow run on this branch (GitHub runner, fp32). The sets are small and synthetic: the held-out set has 2,092 pairs, but only 38 same, 40 related and 163 hard look-alike pairs. One event family moves macro F1 by several points, so the bootstrap intervals (family blocks) matter more than the point values. Treat these results as directions to test on the private crawl, not as a decision.

## Summary

| Held-out, three classes | Macro F1 | Same P | Same R | Related P | Related R |
| --- | --- | --- | --- | --- | --- |
| Jina, cosine thresholds (today's kind of signal) | 0.63 | 0.65 | 0.39 | 0.37 | 0.42 |
| Jina, all aspects | 0.65 | 0.57 | 0.82 | 0.22 | 0.50 |
| Qwen3-0.6B, cosine thresholds | 0.61 | 0.58 | 0.39 | 0.32 | 0.45 |
| **Qwen3-0.6B, all aspects** | 0.70 | 0.63 | 0.84 | 0.27 | 0.70 |
| **Qwen3-0.6B, general + time** | 0.72 | | | | |
| BGE-M3, cosine thresholds | 0.44 | 0.33 | 0.03 | 0.29 | 0.30 |
| BGE-M3, all aspects | 0.70 | 0.62 | 0.79 | 0.30 | 0.72 |
| No model, aspects only | 0.66 | 0.49 | 0.87 | 0.28 | 0.68 |
| Gold aspects (ceiling, see limitations) | 0.81 to 0.83 | 1.00 | 1.00 | 0.35 to 0.39 | 0.57 to 0.68 |

## What the numbers say

1. **Occurrence time is the one aspect that clearly pays.** Adding only the time features to the general embedding raises held-out macro F1 by 0.09 (Jina), 0.10 (Qwen3) and 0.11 (BGE-M3) over the general-only classifier. All three 90% intervals exclude zero. Removing time from the full set costs the most for every model. Most of the gain comes from publication gap and same or next day, not from the "on Tuesday" parsing. The parsed day was right for 97% of held-out articles, but only a few articles needed it.
2. **The full aspect set helps Qwen3 and BGE-M3, but not reliably Jina.** Compared with the general-only classifier: Qwen3 +0.08 [+0.02, +0.15], BGE-M3 +0.13 [+0.07, +0.19], Jina +0.03 [−0.04, +0.09]. For Jina and Qwen3, dropping actors scores higher (0.71 and 0.72) than keeping them.
3. **Actors and roles don't work yet, because extraction is weak.** Measured against the annotations, the headline parse finds the agent in 22% and the target in 21% of held-out articles. Most actors in hard cases are not names ("gunmen", "drones", "the army"), and spaCy's small model misparses many headlines. The role-swap feature has the wrong sign in the learned weights. Action, location and quantities each add 0.00 to 0.03 alone, within noise.
4. **Same-event recall roughly doubles, and precision falls.** Same recall goes from about 0.4 to about 0.8 for every model. Precision stays near 0.6. The extra false "same" calls are mostly related pairs, such as follow-ups a day later. Hard look-alikes called same rise only from 1 to 8 for Jina and from 5 to 9 for Qwen3, out of 163.
5. **"Related" is the unsolved class.** Related precision stays at 0.22 to 0.30. About 60 of the 163 hard look-alikes get called related, because a follow-up and a look-alike share the same features: same family, country, action and week. What separates them is an explicit reference ("after last week's seizure"). The current `cross_reference` feature only catches weekday and "last week's" references to the other event's date, and it got almost no weight.
6. **The model contributes less than expected on hard cases.** Aspects without any model vector score 0.66, close to Jina with all aspects (0.65). The general cosine mostly says "same story family", which the aspects already capture.
7. **Qwen3's aspect instructions add nothing.** Instructed views alone gave +0.03, and removing them from the full set changed nothing. They also double Qwen3's embedding cost.
8. **No regression on easy paraphrases.** Trained only on NM-017 tuning, the full aspect classifier raises same-event F1 on frozen NM-011 (Jina 0.75 → 0.84, Qwen3 0.77 → 0.89, BGE-M3 0.67 → 0.86). It does so through recall, so precision drops (Jina 0.96 → 0.80, Qwen3 0.96 → 0.91).

## Inside the hybrid with persistent IDs

The aspect gate blocks a merge or guarded attach when the mean P(same) between the two events is below a tuned threshold.

| Model | Method | NM-017 held-out F1 | Merged pairs | NM-011 F1 | NM-011 merged pairs |
| --- | --- | --- | --- | --- | --- |
| Jina | NM-013 hybrid | 0.62 | 24 | 0.84 | 4 |
| Jina | aspect-gated | 0.63 | 18 | 0.85 | 2 |
| Qwen3 | NM-013 hybrid | 0.64 | 35 | 0.85 | 6 |
| **Qwen3** | **aspect-gated** | 0.66 | 15 | 0.89 | **0** |
| BGE-M3 | NM-013 hybrid | 0.63 | 23 | 0.87 | 4 |
| BGE-M3 | aspect-gated | 0.65 | 24 | 0.88 | 2 |

- No method merged the cross-country look-alike (the Indian derailment and the Egyptian train collision on the same day). Country checks already handle that case. The gate's value is within one country. With Qwen3 it stopped two separate South African mine collapses, the French rail strike and the air traffic strike, and two related pairs (derailment and inquiry, bid and rejection). With Jina it stopped the Rhodes and Evia wildfires. With Qwen3 it more than halved false merge pairs and removed every NM-011 merge (E03+E04 and E21+E22, the same-person cases NM-013 couldn't fix).
- F1 gains are small (+0.01 to +0.04) because the gate also splits a few true events, and because most remaining merges are related events: attack and retaliation (H05+H06), ransomware and share drop (H14+H16), rate hike and currency rally (H22+H23), collision and diplomatic protest (H27+H28). A merge-only clusterer cannot say "related", so these pairs will keep merging until the store has a link type.
- BGE-M3's gate barely helped. It swapped two merges for H01+H04 (derailment and a new train service, same state the next day) and the French rail and air strikes.

## Limitations

- **One author wrote both the fixtures and the event-family vocabulary.** The held-out stories were written before the extractor, but by the same author, so the vocabulary may fit them better than real news. NM-011 (written earlier) and the private crawl are the fairer tests. After the held-out set was frozen, it was scored once with the model-free row as a smoke test and nothing was changed after that.
- **The gold "ceiling" is inflated by construction.** Every article of an event shares one annotated date and action, so same-event precision and recall of 1.00 follow from the labels. Its useful lesson is the related column, which stays at 0.35 to 0.39 even with perfect extraction. Better extraction alone will not solve "related".
- Pair metrics count every pair within 14 days. A real matcher compares an article only with active candidates, so precision in production would look different.
- Location uses countries plus spaCy place names. Cities are not resolved to countries (that is Codex's geocoding work), so 25% of held-out articles name no country.
- The learned weights are unstable on about 90 positive training pairs. Read them as diagnostics, not explanations.

## Cost (GitHub CPU runner)

| | Jina v3 | Qwen3-0.6B | BGE-M3 |
| --- | --- | --- | --- |
| Texts embedded (4 fixtures) | 828 | 1,656 (with instructions) | 828 |
| Embedding time | 166 s | 201 s | 39 s |
| Peak RSS while embedding | 5.1 GB | 3.1 GB | 3.2 GB |

Aspect extraction with spaCy small takes 11 ms per article on CPU. The classifier and gate add well under a second per batch. Action and actor texts are short, so they add about 60% to embedding time (Jina 51 s each against 63 s for the full text). Without the instructed views, Qwen3 would embed 828 texts in about 77 s.

## Recommendations (nothing changes in production)

1. **Next step: time and a gate, not more embeddings.** The cheapest change with clear evidence is to add the time features and the aspect gate to the NM-013 hybrid, with Qwen3 if it is adopted. Leave actors, instructed views and action-text embeddings out until extraction improves.
2. **Model "related" as a link, not a merge.** Add a related-event link type (consequence, response, follow-up) to the event store design. Train it on explicit reference phrases ("after", "in response to", "following last week's", "second … in") and on shared rare entities across events. This is the main gap in every configuration.
3. **Private 447-article run (RTX 3060, tomorrow).** `nm017 private --model qwen3-0.6b --device cuda --input …/events-0.82.json` and the same for Jina. Compare events, merges and blocked checks with the NM-013 hybrid, and check by eye whether the Somalia, Indonesia and Sudan clusters split. The GPU makes the extra aspect texts cheap. Optionally try spaCy's transformer model (`en_core_web_trf`) on the GPU for better roles. That is the one aspect where extraction quality, not modelling, is the bottleneck.
4. **Labels decide.** About 60 hand-labelled private articles with related links (`--labels`, local only) would test whether the time and gate gains hold on real news.
5. **Codex overlap.** Codex's topic classifier could replace the action families. Codex's geocoder could resolve cities to countries for the location aspect. Both would be read-only reuse.
