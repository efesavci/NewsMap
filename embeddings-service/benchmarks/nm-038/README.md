# NM-038: same event or a later step

An offline experiment. Production matching, thresholds, defaults and the frontend are unchanged, and nothing here is used by the worker.

- [FINDINGS.md](FINDINGS.md): what was learned and what is recommended
- [RESULTS.md](RESULTS.md): tables; `results.json` holds every number
- [PROTOCOL.md](PROTOCOL.md): labels, arms, measures and decision rule, committed before the code, with dated amendments
- `frozen.json`: the chosen setting and the full tuning grid. `hashes.json` pins it and `targeted.json`
- `targeted.json`: 107 public reports of 58 occurrences in 24 stories, with the answers
- `blind-sheet.csv`: the same pairs shuffled and unlabelled, for an independent reader. **Do not open `targeted.json`, `second-reader.csv` or `results.json` first**
- `second-reader.csv`: the second reader's labels
- `vectors/`: production Jina v3 vectors for `targeted.json`

The crawled set stays on Efe's Mac because it holds article text. Only its totals are here.

Code: `experiments/steps.py` is the check, `experiments/nm038.py` runs it.

```
python -m embedding_service.experiments.nm038 evaluate --second <filled sheet> --crawled <totals.json>   # CPU, no downloads
```

`--second` takes a filled copy of `blind-sheet.csv`. The workflow `nm038-steps.yml` is read-only.
