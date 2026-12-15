# NM-017 multi-aspect event representations

Results: [RESULTS.md](RESULTS.md) · Findings and recommendations: [FINDINGS.md](FINDINGS.md)

Experimental and CPU only. Nothing here changes the production worker, its thresholds, the frontend, accounts or notifications.

NM-013 showed that one embedding per article cannot separate look-alike events: two helicopter crashes in different countries, a minister's resignation and the charges against them a week later, or two recalls by one carmaker all sit close together in every model's space. NM-017 splits each article into aspects, scores each aspect separately for a pair of articles, and lets a small classifier decide between three outcomes:

| Label | Meaning |
| --- | --- |
| same | One occurrence: same action, by and against the same parties, same place and time. Updated tolls, later reports and the rescue of the same incident count as the same event. |
| related | Distinct occurrences a reader wants linked: a consequence, response, investigation, return leg, countersuit or later round. Separate incidents in one conflict or one company are related only if an article refers to the other. |
| unrelated | Everything else, including look-alikes that share the actors, country, action or week. |

## Aspects

`src/embedding_service/experiments/aspects.py` extracts, per article, with spaCy's small English model (same pin as `experiments/geo`):

| Aspect | Representation | Pair features |
| --- | --- | --- |
| General meaning | the model's vector of `title + excerpt`, as in NM-013 | cosine |
| Action | broad event families (accident, attack, disaster, legal, …) and an *action text*: the headline's predicate without names, places and numbers, embedded by the same model | family match, action-text cosine |
| Actors and roles | agents and targets from the headline's dependency parse; "by X" is an agent, "lose to X" flips roles; cities in subject position are places, not actors; country adjectives map to the country | agent match, target match, role swap, actor-text cosine |
| Location | countries from `resources/world.json` (via `experiments/places.py`) and other GPE, LOC and FAC names | country match or conflict, place match or conflict |
| Occurrence time | publication day, moved by "on Tuesday" or an explicit date; "Tuesday's crash" is only a reference day | same day, within a day, day gap, cross-reference, hours apart |
| Quantities and entities | numbers with their unit (money, percent, score, magnitude, or the noun they count) and other named entities | shared value, conflicting value, entity overlap, word overlap |
| Instructed views (Qwen3 only) | the whole text under three aspect instructions: action, actors, place | three cosines |

Match features are +1 when both sides name something and it overlaps, −1 when both name something and it does not, and 0 when either side is silent, so a missing aspect never counts as a conflict.

The classifier is a class-balanced multinomial logistic regression on standardised features. Its regularisation is picked by five-fold cross-validation on the tuning set, with whole event families kept in one fold.

## Protocol

1. `tuning.json` (36 events, 70 articles) and `holdout.json` (36 events, 71 articles) are synthetic (CC0). Each holds about a dozen *families* of events that share actors, a country, an action or a week, plus singleton distractors in the same countries and weeks. Every event carries a gold annotation (action, agents, targets, countries, date) used only for the oracle row and the extractor check.
2. Everything is fitted and tuned on `tuning.json`. `holdout.json` is frozen (`tests/test_nm017_fixtures.py` pins its SHA-256) and scored once.
3. Pairs are every two articles published within 14 days of each other (the matcher's window). "Hard look-alikes" are unrelated pairs from one family, or that share a country.
4. NM-011 (frozen) and the NM-013 tuning set have no related labels. They are scored as same versus not same, to check that the aspects don't break easy paraphrase matching.
5. Baselines per model: two cosine cut-offs on the general vector (same above one, related between them), and the classifier with the general cosine only.
6. Ablations: the general cosine plus one aspect, all aspects, all aspects minus one, all aspects without any model vector, and all aspects with gold instead of extracted action, actors, countries and date.
7. Clustering: the NM-013 hybrid as merged, the hybrid retuned on both tuning sets, and an aspect-gated hybrid. The gate adds one check to the hybrid: the mean P(same) between the two events' articles must reach a threshold. The gate and merge floor are tuned on the NM-017 and NM-013 tuning sets, using out-of-fold probabilities on the NM-017 tuning set, then scored on the NM-017 held-out set and NM-011.

`hashing` is a model-free row: the repository's signed feature hashing over words and word pairs.

## Running

```bash
cd embeddings-service
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu   # cu126 on the RTX laptop
pip install -r requirements-nm017.txt
pip install -e . --no-deps
python -m unittest discover -s tests -p "test_nm017_*.py"
# Vectors are committed by the workflow; to rebuild them locally:
for m in jina-v3 qwen3-0.6b bge-m3; do python -m embedding_service.experiments.nm017 embed --model $m --device cpu; done
python -m embedding_service.experiments.nm017 evaluate
```

The `NM-017 multi-aspect comparison` workflow does the same on a GitHub CPU runner and commits `vectors/`, `results.json` and `RESULTS.md`. It re-embeds only when an embedded text changed (`python -m embedding_service.experiments.nm017 texts` prints the hash).

### Private crawl (laptop)

```bash
python -m embedding_service.experiments.nm017 private --model qwen3-0.6b --device cuda \
  --input ../data/experiment-1000/snapshot-447/events-0.82.json
```

This embeds the private articles' aspect texts, fits the classifier on the NM-017 tuning set, and runs the NM-013 hybrid, the retuned hybrid and the aspect-gated hybrid with the committed parameters. It writes only aggregates (event counts, singletons, largest event, spans, merges and blocked checks by type) to `outputs/nm017-private/`, which is gitignored.
