# NM-021: cross-encoder scores inside the gated hybrid

An offline experiment. Production code, thresholds, defaults and the frontend are unchanged.

- [FINDINGS.md](FINDINGS.md): what was learned and what is recommended
- [PROTOCOL.md](PROTOCOL.md): labels, data roles and the choice rule, committed before any score
- [RESULTS.md](RESULTS.md): generated tables; `results.json` holds every number
- `fresh.json`: 96 reports of 14 events, labelled by which Wikipedia event article cites them
- `frozen.json`: every row's gate, hybrid settings and weights, fixed on tuning data
- `scores/`: Jina vectors for `fresh.json`, cross-encoder scores for every pair, timings

The hybrid proposes a merge as in NM-019. Its gate asks a classifier whether the two events' articles describe one
event. NM-021 gives that classifier four more columns: how ms-marco-MiniLM, stsb-distilroberta and an NLI model
(contradiction and entailment) read the two articles' headline and lead together.

Code: `experiments/nm021.py`. Extractors, features and hybrid are those of NM-013 to NM-019, unchanged.

```
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nm018.txt && pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m embedding_service.experiments.nm021 evaluate            # from committed scores, CPU, no downloads
python -m embedding_service.experiments.nm021 score               # tuning scores; needs huggingface.co
python -m embedding_service.experiments.nm021 freeze              # tuning data only
python -m embedding_service.experiments.nm021 score --heldout     # refuses to run without frozen.json
python -m embedding_service.experiments.nm021 runtime
```

The workflow `nm021-hybrid.yml` is read-only: it returns missing scores as an artifact and in the log and never commits.
