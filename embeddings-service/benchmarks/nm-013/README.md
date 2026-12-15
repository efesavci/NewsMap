# NM-013 event clustering and embedding comparison

Compares event grouping methods and embedding models without changing production defaults.

| Method | What it is |
| --- | --- |
| persistent | The production matcher (`run_event_pipeline`, SQLite store), unchanged. Only the score threshold is swept. |
| hdbscan | Batch HDBSCAN on cosine distance, `min_cluster_size=2`, pairs further apart than a time window never cluster. Noise stays as singleton events. |
| hybrid | Persistent IDs stay authoritative. The production matcher attaches articles as today, then every half-hour slot cosine pairs or HDBSCAN propose merges between active events. A merge, or a guarded attach, must pass four checks: span at most 48 or 72 h, overlapping countries when both name one, overlapping event types in the first headlines, and a shared non-country entity or enough shared words below a strong cosine. The earliest event keeps its ID and the absorbed ID is kept as an alias. See `experiments/hybrid.py`. |
| contextual | Experimental incremental matcher in `experiments/methods.py`: title and excerpt tokens, closest member as well as centroid, model-specific cosine thresholds, an event-type conflict check and a follow-up rule that needs corroboration after 36 h. |

Models: `jina-v3` (production, task `separation`, 512 dims), `qwen3-0.6b` (`Qwen/Qwen3-Embedding-0.6B`, last-token pooling, one event instruction for all texts, 1024 dims) and `bge-m3` (`BAAI/bge-m3`, dense CLS vector, 1024 dims). All embed `title + excerpt`.

## Protocol

1. `tuning.json` holds 42 synthetic events (80 articles, CC0): 31 multi-article events covering the NM-011 scenario types with different stories, places and people, plus 11 singleton distractors. T28 to T31 are synthetic look-alikes of the failures Codex found on real data (helicopter crashes in two countries, an airline relaunch and a drone attack in the same week) that share a person, place or event type with another event. NM-011 has no singletons, which flatters any method that forces every article into a pair.
2. Every method's parameters are swept on `tuning.json` only. The best setting (F1, then fewest false merges) is applied once to the frozen NM-011 set.
3. NM-011 is frozen. `tests/test_nm013_experiments.py` pins its SHA-256 and checks that no tuning article reuses an NM-011 ID or headline.

Reported per model and method: pair precision, recall, F1, false merge and false split pairs, events merged or split, stable ID mismatches, matching time, embedding time, peak RSS, peak GPU memory and steady throughput.

## Results

`RESULTS.md` and `results.json` are produced by the `NM-013 embedding comparison` workflow on a GitHub CPU runner (the model host is not reachable from the agent sandbox). Vectors are in `vectors/`, with each run's timing, memory, library versions and model commit in `vectors/<model>.json`.

## RTX 3060 6 GB laptop runbook

Python 3.12. Commands run from `embeddings-service/`.

```bash
python -m venv .venv-nm013
# Linux/macOS: source .venv-nm013/bin/activate     Windows: .venv-nm013\Scripts\activate
python -m pip install --upgrade pip
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cu126
pip install -r requirements-experiments.txt
pip install -e . --no-deps
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```

Close other GPU programs (browser tabs with WebGL, games) and plug the laptop in. Then:

```bash
# 1. Embed both fixtures with each model in its own process (clean memory numbers).
#    fp16 on CUDA, batch starts at 16 and halves on out-of-memory.
python -m embedding_service.experiments.nm013 embed-all --device cuda --batch-size 16 \
  --throughput-texts 1024 --out-dir benchmarks/nm-013/local/cuda
# 2. Score them exactly like CI did.
python -m embedding_service.experiments.nm013 evaluate --vectors-dir benchmarks/nm-013/local/cuda \
  --output-json benchmarks/nm-013/local/cuda/results.json --output-md benchmarks/nm-013/local/cuda/RESULTS.md
# 3. The private crawl, once per model (see below). Use the committed results.json so
#    the parameters are the ones tuned in CI.
for m in jina-v3 qwen3-0.6b bge-m3; do
  python -m embedding_service.experiments.nm013 private --model $m --device cuda --batch-size 16 \
    --input ../data/experiment-1000/snapshot-447/events-0.82.json --review
done
```

Expected footprint in fp16: about 1.1 to 1.3 GB of weights per model, so all three fit in 6 GB one at a time. If a model still runs out of memory, pass `--batch-size 4` or `--max-length 256` and note it. Compare `local/cuda/RESULTS.md` with the committed CPU `RESULTS.md`: quality should match within rounding (fp16 versus fp32); time and memory are the laptop numbers to report.

`benchmarks/nm-013/local/` is gitignored. Copy the RESULTS.md numbers into the PR or log rather than committing the folder.

## Private data

Private crawls never go to GitHub. `--input` takes either a crawler JSONL folder (default `embeddings-service/data/private/articles/`) or an event projection such as Codex's `data/experiment-1000/snapshot-447/events-0.82.json` (the repository's `/data` is gitignored). It is read only.

The `private` command embeds the articles once per model and caches the vectors, so re-scoring after a new tuning run needs no GPU. It then runs every tuned method and writes to `embeddings-service/outputs/nm013-private/`, which is gitignored:

- `<model>-<time>.json`: aggregates only. Embedding time, peak RAM and GPU memory, throughput, and per method the event count, singletons, largest event, size histogram, longest span, events over 72 h, and for the hybrid the merges and blocked checks by type. These numbers are safe to paste into the log.
- `<model>-<time>-review.md`, with `--review`: every multi-article cluster with its headlines, for checking by eye on the laptop. It contains private headlines, so never commit, upload or paste it.
- `--labels labels.csv` (columns `article_id,event_key`, kept next to the private data): scores each method on hand-labelled articles with the same precision, recall and merge or split counts as NM-011. About 60 labelled articles that include singletons would settle Jina against Qwen3.

Check before committing anything: `git status --ignored embeddings-service/data embeddings-service/outputs`.
