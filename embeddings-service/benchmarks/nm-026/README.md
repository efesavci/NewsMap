# NM-026: candidate generation for NM-019

An offline experiment. Production code, thresholds, defaults and the frontend are unchanged.

- [FINDINGS.md](FINDINGS.md): what was learned and what is recommended
- [PROTOCOL.md](PROTOCOL.md): labels, routes, data roles and the choice rule, committed before the freeze
- [TRACE.md](TRACE.md): what happened to each pair NM-019 misses on the NM-021 news; `trace.json` lists them
- [RESULTS.md](RESULTS.md): generated tables; `results.json` holds every number
- `fresh.json`: 144 reports of 55 events, labelled by which Wikipedia article or dated entry cites them
- `frozen.json`: the settings of every arm and the full tuning grid
- `vectors/`: Jina v3 vectors for `fresh.json`; `runtime.json`: timings

Code: `experiments/nm026.py`. The matcher, its weights and its gate are read from `benchmarks/nm-021/frozen.json`.

```
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nm018.txt && pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m embedding_service.experiments.nm026 trace
python -m embedding_service.experiments.nm026 freeze      # tuning data only
python -m embedding_service.experiments.nm026 embed       # needs huggingface.co, refuses to run without frozen.json
python -m embedding_service.experiments.nm026 runtime
python -m embedding_service.experiments.nm026 evaluate    # from committed vectors, CPU, no downloads
```

The workflow `nm026-candidates.yml` is read-only: it returns the vectors as an artifact and in the log and never commits.
