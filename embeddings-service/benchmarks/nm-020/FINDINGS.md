# NM-020 findings, 2026-12-22

Source: [RESULTS.md](RESULTS.md) and `results.json`. The configuration was frozen on tuning data ([PROTOCOL.md](PROTOCOL.md),
[FROZEN](FROZEN)), then the held-out rows were scored once. Embeddings are the production model, Jina v3. The private 60
pairs were not available here and were not used.

## Short version

- **Cause.** Production gives headline words and names the deciding vote. At cosine 0.884 to 0.931, cosine and recency
  alone reach at most 0.793 of the 0.82 required, so two outlets that word a headline differently stay apart however
  similar the articles are.
- **The second pass recovers 49 of 119 rejected same-event pairs on the five fixture sets and adds 2 false ones.** On the
  new real-news set it recovers 10 of 29 and adds none: pair recall 0.48 to 0.66, precision 0.71 to 0.77.
- **It is less clean on real headline streams.** On the HLGD test split (human labels, headlines only) it recovers 111 of 264
  and adds 41, and precision slips from 0.80 to 0.78.
- **Cross-encoders earn their place.** Without them the same evidence recovers 22 instead of 49.
- **It is not the best method overall.** The gated hybrids of NM-017 to NM-019 have higher mean replay F1 (0.68 to 0.71
  against 0.65) and far fewer false merges (3 to 25 against 65), because they also check what the first pass accepts.
- **Recommendation: do not ship this alone.** Put the cross-encoder scores into the gated hybrid and test that next.

## Why highly similar articles fail to match

`score = 0.82 x cosine + 0.08 x headline-word overlap + 0.07 x headline-name overlap + 0.03 x recency`, accepted at 0.82.

| Cosine | Most that cosine and recency give | Headline term still needed |
| --- | --- | --- |
| 0.884 | 0.755 | 0.065 |
| 0.931 | 0.793 | 0.027 |
| 0.963 | 0.820 | 0 |

The headline term is capped at 0.15 and is small in practice. Over the rejected same-event pairs its median is 0.015 on
real news, where 0.048 was needed at the median. The strong-paraphrase rule (cosine 0.89) does not help, because it also
asks for headline overlap. The lead paragraph is never read by the matcher, only by the embedding.

This follows from the formula, so it holds for all eight private misses. Which of them failed the 0.82 score and which
the separate "some headline evidence" rule cannot be told without the pairs. In the fixtures and HLGD both occur.

**Lowering the threshold is not a fix.** At 0.78 replay recall improves, but false merges over the five sets go from 54 to
98. Look-alikes sit in the same cosine range as missed matches (90th percentile 0.89 to 0.92).

**Nearest article against centroid: a minor cause.** When an event already holds several articles, the nearest article and
the centroid differ by less than 0.01 in cosine on average (11 cases). Most misses happen when the event has one article,
where the two are identical. Comparing with single articles still helps the second pass a little: mean replay F1
0.647 nearest, 0.659 best article, 0.614 for the mean or the centroid.

## Comparison

Rejected same pairs recovered / false pairs added. "Fixtures" is the new real-news set plus the held-out sets of NM-011,
NM-017, NM-018 and NM-019 (119 rejected same pairs). Replay columns run each fixture set through the incremental pipeline:
mean F1, and false merge pairs in total.

| Method | Real news (29) | Fixtures (119) | HLGD test (264) | Replay F1 | Replay false merges |
| --- | --- | --- | --- | --- | --- |
| Production 0.82 | 0 / 0 | 0 / 0 | 0 / 0 | 0.46 | 54 |
| Production at 0.78 | - | - | - | 0.57 | 98 |
| Second pass by cosine only | 6 / 0 | 28 / 2 | 31 / 4 | 0.55 | 67 |
| Second pass by NM-017 classifier | 18 / 5 | 72 / 41 | 218 / 331 | 0.64 | 119 |
| Second pass by NM-018 classifier | 13 / 0 | 57 / 12 | 173 / 216 | 0.63 | 79 |
| Second pass by NM-019 classifier | 12 / 4 | 61 / 21 | 174 / 218 | 0.60 | 109 |
| **NM-020 second pass** | **10 / 0** | **49 / 2** | **111 / 41** | **0.65** | **65** |
| NM-017 gated hybrid | - | - | - | 0.68 | 25 |
| NM-018 gated hybrid | - | - | - | 0.69 | 12 |
| NM-019 gated hybrid | - | - | - | 0.71 | 3 |

- The NM-017 to NM-019 classifiers recover more but are wrong far more often, above all on HLGD.
- The gated hybrids replace the first pass too. On real news they reach F1 0.80 to 0.89 with no false merges; the second
  pass reaches 0.70 with 12. They are weaker on NM-011 (0.81 to 0.85 against 0.95) and NM-019 (0.19 to 0.33 against 0.51).
- In the private cosine band (0.884 to 0.931, under 24 hours apart) the second pass recovers 27 of 47 rejected same pairs
  on the fixtures and joins 2 of 12 others. On HLGD it recovers 57 of 65 and joins 12 of 21.

## Ablation

| Variant | Fixtures | HLGD test |
| --- | --- | --- |
| Full second pass | 49 / 2 | 111 / 41 |
| Without cross-encoders | 22 / 0 | 64 / 10 |
| Cosine and cross-encoders only | 42 / 2 | 81 / 25 |
| Cross-encoders on headlines only | 39 / 1 | 115 / 37 |
| Cross-encoders on leads only | 24 / 2 | 91 / 23 |
| Cross-encoders on headline and lead joined | 49 / 0 | 111 / 41 |
| Only ms-marco-MiniLM-L6-v2 (23 M) | 39 / 1 | 77 / 18 |
| Only nli-MiniLM2-L6-H768 (82 M) | 36 / 2 | 86 / 26 |
| Only stsb-distilroberta-base (82 M) | 24 / 0 | 81 / 13 |
| Without occurrence time | 37 / 3 | 82 / 25 |
| Without headline words | 46 / 2 | 111 / 40 |
| Without place | 47 / 2 | 94 / 22 |
| Without quantities | 49 / 2 | 101 / 24 |
| Without actor and target | 50 / 2 | 115 / 42 |
| Without action | 50 / 2 | 108 / 35 |
| Without contradiction vetoes | 50 / 2 | 104 / 28 |
| Without the 24-hour limit | 0 / 0 | 0 / 0 |

Each row is tuned again by the same rule, so rows sit at different thresholds. Differences of a few pairs are noise.

- **Works:** cross-encoders and occurrence time. Reading headline and lead joined is enough; scoring the parts apart adds nothing.
- **Does not show a gain:** actor, target and action evidence, and the explicit vetoes. The classifier already uses the
  NLI model's contradiction score, one of its largest weights, and the vetoes block one true pair on real news.
- **Place** is mixed: slightly helpful on the fixtures, and dropping it added fewer false pairs on HLGD.
- **The 24-hour limit is what makes the precision floor reachable.** Without it no setting met the floor on tuning data. The
  price is late reports: on real news 7 of the 19 pairs still missed are blocked by it, two of them scored 0.90 and 0.99.

## False merges

- **Added by the second pass:** both fixture cases are one pattern, a cause joined to its consequence on the same day
  (a Hungarian rate hike and the forint's rally).
- **HLGD:** 41 added, about one in four of the pairs it joins, from only two story timelines where every pair is on one
  running topic. Headlines alone rarely say which development they mean.
- **Already in production:** on the real-news set the first pass makes 11 false pairs of its own. It joins separate Russian
  strikes on Ukraine up to 12 days apart, because their headlines share words, and joins a minister's reaction to the
  train derailment itself. The second pass cannot undo these, and in replay it adds to one (9 to 12 false merge pairs).
  The private sample's 100% precision may not hold for serial events.

## Runtime and memory

GitHub CPU runner, 2 threads. Every pair is read in both orders.

| Model | Text pairs per second | 20 long text pairs, 1 thread | Peak process memory |
| --- | --- | --- | --- |
| ms-marco-MiniLM-L6-v2 | 164 to 185 | 0.4 to 0.5 s | 0.76 GB |
| stsb-distilroberta-base | 44 to 49 | 1.4 to 1.9 s | 1.1 to 1.3 GB |
| nli-MiniLM2-L6-H768 | 42 to 47 | 1.4 to 2.0 s | 1.1 GB |

- One article against one event is 6 text pairs per model, about 0.3 s for all three. Reading only the joined text cuts
  that to a third. MiniLM alone takes about 0.04 s.
- The real-news replay needed 83 such comparisons for 59 articles, so about half a second per article. A larger live
  event list will need more; that was not measured.
- Extracting the other evidence took about 10 ms per article here. Jina v3 itself peaks above 4 GB, so the rerankers are
  the smaller cost.

## Limits

- One annotator (Claude) collected and labelled the real-news set and wrote the matcher. It was frozen first, but it is
  small: 56 same pairs, 25 events, 90% interval for the recall gain 0.11 to 0.27.
- Its leads are one sentence, some paraphrased. NM-011 to NM-019 fixtures are synthetic and were seen in earlier tasks.
- HLGD test covers two timelines, so its pairs are far from independent.
- The 24-hour limit was chosen on tuning data, but the private aggregates also mention 24 hours.

## Recommendations

Nothing changes in production.

1. **Do not turn the second pass on as it stands.** It recovers matches safely on the fixtures, but leaves the first pass's
   false merges in place and is less precise on running stories.
2. **Next experiment: joined-text cross-encoder scores as evidence inside the gated hybrid**, scored on a new frozen set.
   That combines the best recall signal found here with the gate that removes false merges.
3. **If a small step is wanted sooner,** use ms-marco-MiniLM alone on joined text with the 24-hour limit. That exact
   combination was not run; MiniLM over all three text parts recovered 39 of 119 with 1 false pair.
4. **Score the private 60 pairs once, unchanged,** as a check and not for tuning, and add serial events (repeated strikes,
   attacks, rate decisions) to that evaluation, since its current sample shows no false merges.
