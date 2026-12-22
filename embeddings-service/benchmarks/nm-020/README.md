# NM-020: second-pass event matching

An experiment. Production code, thresholds and defaults are unchanged.

- [FINDINGS.md](FINDINGS.md): what was learned and what is recommended
- [PROTOCOL.md](PROTOCOL.md): data roles and rules, committed before the matcher
- [RESULTS.md](RESULTS.md): generated tables; `results.json` holds every number
- `real.json`: 59 public reports of 25 events, frozen first
- `scores/`: Jina vectors for `real.json`, cross-encoder scores, HLGD feature rows (numbers only, no headline text)

## How it works

1. The production `EventMatcher` runs first. If it accepts, nothing else happens.
2. If it rejects, active events with an article at cosine 0.78 or more are looked at again.
3. Three small cross-encoders read the article and the nearest article of the event together: headline against
   headline, lead against lead, and both joined, in both orders.
4. A logistic regression combines them with the NM-017 to NM-019 evidence for actors, target, action, time, place and
   quantities.
5. A firm difference in day, two disjoint named countries, or a different magnitude blocks the match whatever the score.

Code: `experiments/secondpass.py` (replay, vetoes) and `experiments/nm020.py` (scoring, fitting, report).

## Run it

```
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nm018.txt pyarrow==22.0.0 && pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m embedding_service.experiments.nm020 evaluate            # from committed scores, CPU, no downloads
python -m embedding_service.experiments.nm020 score               # tuning scores; needs huggingface.co
python -m embedding_service.experiments.nm020 score --heldout     # held-out scores
```

The workflow `nm020-second-pass.yml` is read-only. It computes missing scores and returns them as an artifact and in the
log; it never commits.
