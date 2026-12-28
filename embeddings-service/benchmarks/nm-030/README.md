# NM-030: matching rules for NM-019

An offline experiment. Production code, thresholds, defaults and the frontend are unchanged, and candidate generation is NM-019's throughout.

- [FINDINGS.md](FINDINGS.md): what was learned and what is recommended
- [DIAGNOSIS.md](DIAGNOSIS.md): which rule rejects genuine pairs, and on what evidence, on already seen news
- [PROTOCOL.md](PROTOCOL.md): labels, arms, data roles and the choice rule, committed before the freeze, with one later amendment
- [RESULTS.md](RESULTS.md): generated tables; `results.json` holds every number
- `fresh.json`: 226 reports of 72 events, labelled by which Wikipedia article or dated entry cites them
- `frozen.json`: settings and weights of every arm, and the full tuning grid
- `vectors/`: Jina v3 vectors for `fresh.json`; `runtime.json`: timings

Code: `experiments/nm030.py`. NM-019's matcher, weights and gate are read from `benchmarks/nm-021/frozen.json`.

```
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nm018.txt && pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m embedding_service.experiments.nm030 diagnose
python -m embedding_service.experiments.nm030 freeze      # tuning data only
python -m embedding_service.experiments.nm030 embed       # needs huggingface.co, refuses to run without frozen.json
python -m embedding_service.experiments.nm030 runtime
python -m embedding_service.experiments.nm030 evaluate    # from committed vectors, CPU, no downloads
```

The workflow `nm030-matcher.yml` is read-only: it returns the vectors as an artifact and in the log and never commits.
