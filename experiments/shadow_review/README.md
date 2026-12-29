# NM-053 · Local duplicate review pilot

From the repository root with the embedding environment and NumPy installed:

```sh
embeddings-service/venv/bin/python experiments/shadow_review/review.py
embeddings-service/venv/bin/python -m unittest discover -s experiments/shadow_review
```

The first command only builds candidates. For optional inference, start an existing local Qwen3 8B GGUF with llama.cpp in a separate terminal. Set MODEL_FILE to its local path. Keep the port private and stop the process after the run. No downloader or paid fallback.

```sh
nice -n 8 llama-server --offline --device none --no-op-offload -ngl 0 -t 2 -tb 2 -c 2048 -np 1 --no-webui --host 127.0.0.1 --port 11449 --reasoning off -a qwen3:8b -m "$MODEL_FILE"
# In a second terminal
embeddings-service/venv/bin/python experiments/shadow_review/review.py --limit 5
```

## Boundaries

- One process at a time, outside the live pipeline. No scheduler is installed. The CLI allows 0–10 local decisions per invocation. Use only a trusted local server with structured output. Errors leave the pair pending and stop the batch.
- Reads the latest 2,000 events published within 48 hours from the SQLite event store in read-only mode. This is a query window, not a deletion policy. A saved item is never read or changed. Only the most recent report per event is provided to the model.
- Cosine similarity over event centroids shortlists up to 50 neighbors per event plus the event itself. Below 0.88, require shared headline terms or a shared entity and term. Discard scores below 0.75. Prefer overlap, keep the top three per event, and deduplicate unordered pairs. These are exploratory cutoffs. The rank is not a probability.
- Separate local data/shadow-review/pairs.db stores IDs, scores, overlap counts, fingerprints and decisions. No article text is copied into this queue. Old decisions remain for audit. Only current candidates are reconsidered. A changed input produces a new fingerprint. Bump VERSION for model or prompt changes.
- No production writes, model-driven actions, user profile data, or automatic merges. A same label only suggests a possible duplicate. A next-step label suggests separate events that might share a timeline. Related events can be very similar.

## Before adoption

Evaluate a blinded stratified sample across publishers, similarity bands, languages, and short descriptions. Include negative controls below the shortlist threshold. Report same-event precision, recall, incorrect joins of later developments, abstention rate, elapsed time and queue growth. Audit location separately. A short top-ranked run is a smoke test only.

The output lists conflicting_pairs by local event ID. A different or next-step verdict inside a chain of same verdicts needs manual review. This compares only current input fingerprints and never writes to the event store.

The groups field summarizes connected same-event predictions. A different or next-step edge inside a group flags the entire group as conflict. Incomplete groups lack direct same evidence for at least one pair, including unclear or unexamined links. Unsupported counts all pairs without direct same evidence. Consistent means all pairs agree, with no guarantee of correctness. These diagnostics never trigger a merge.
