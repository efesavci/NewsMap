# NM-056: independent evaluation of the shadow reviewer

Tests `experiments/shadow_review/review.py` from #63 (commit 68697ec), unchanged. #66 changed only the group checks, so the shortlist and prompt scored here are the ones on main.

- [FINDINGS.md](FINDINGS.md): results and recommendations
- [PROTOCOL.md](PROTOCOL.md): labels, sampling and measures, committed first, with dated amendments
- `results.json`: every total. `labels.sha256`: hashes of the private label files, committed before scoring
- `evaluate.py`: draws the sheet, runs the reviewer's own `classify()`, scores. `test_evaluate.py`: tests on a disposable database

Reports, labels and predictions are private and not in Git.

```
python experiments/shadow_eval/evaluate.py draw --db <copy of events.db> --work <private folder with codes.json>
python experiments/shadow_eval/evaluate.py classify --db ... --work ...   # needs the local server from shadow_review/README.md
python experiments/shadow_eval/evaluate.py score --db ... --work ...
cd experiments/shadow_eval && python -m unittest
```

`codes.json` maps each article ID to `{"story": ..., "occurrences": [...]}`. `labels.json` maps `"<id>|<id>"` to one of the reviewer's labels.
