# NM-019 recovering same-event recall after NM-018

Findings: [FINDINGS.md](FINDINGS.md) · Results: [RESULTS.md](RESULTS.md) · Development runs: [DEV-RESULTS.md](DEV-RESULTS.md) · Protocol, frozen with the held-out set: [PROTOCOL.md](PROTOCOL.md)

Experimental and CPU only. Builds on NM-018 ([PR #26](https://github.com/efesavci/NewsMap/pull/26)), whose extractors and pair features it reads without changing. Nothing here changes the production worker, its thresholds or defaults, the frontend, geography, topic classification, locations or notifications.

NM-018 raised same-event precision but split previews and late reports from their event. NM-019 asks why and tests three ideas: occurrence-time confidence, asymmetric time windows and role-aware matching.

## What is new

| File | Purpose |
| --- | --- |
| `experiments/timematch.py` | How sure each article is of its own day (stated, weekday, scheduled, possessive fallback or defaulted to publication), its window of possible days (a defaulted day is open backwards for a late report, a preview headline forwards), pair evidence that is ordered by publication (late report, preview, follow-on, firm conflict), two extraction repairs, and role-aware features |
| `experiments/nm019.py` | Fits the pair classifiers, scores NM-011, NM-017, NM-018 and NM-019, runs the aspect-gated hybrid, writes the report |
| `benchmarks/nm-019/holdout.json` | 49 articles, 26 events, June 2026, frozen before any code |
| `benchmarks/nm-019/tuning.json` | 37 articles, 19 events, May 2026, written after the freeze; only used in rows marked `+ NM-019 tuning` |

The candidate, "NM-018 with explained gaps aligned", keeps NM-018's classifier and features. When a pair's gap is explained (a late report onto the earlier article's day, or a preview of the later one's), the NM-018 time columns are replaced by same-day values; everything else keeps NM-018's time evidence.

## Data and independence

| Set | Articles | Use |
| --- | --- | --- |
| NM-019 `holdout.json` | 49 | independent; scored once with frozen code |
| NM-018 held-out | 60 | post-hoc: NM-019 was diagnosed on it |
| NM-018 dev | 26 | development: fills the NM-019 slot in `--dev-only` runs |
| NM-017 held-out, NM-011 | 71, 55 | comparison and regression |
| NM-017 tuning (+ NM-019 tuning) | 70 (+37) | the only training data |

`tests/test_nm019_fixtures.py` pins the held-out SHA-256 and checks that it shares no ID, headline, month or story family with any other set. Code was frozen at 63e420f; the `FROZEN` marker switches the workflow from development to the scored run.

## Running

```bash
cd embeddings-service
pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements-nm018.txt
pip install -e . --no-deps
python -m nltk.downloader -d ~/nltk_data wordnet
python -m unittest discover -s tests -p "test_nm019_*.py"
python -m embedding_service.experiments.nm019 evaluate --dev-only --output-json /tmp/dev.json --output-md /tmp/dev.md
python -m embedding_service.experiments.nm019 evaluate      # the scored run
```

`--pairs-only` skips the clustering sweep (about ten minutes on a laptop CPU for all models). Vectors for the NM-019 sets are built by the `NM-019 recall recovery` workflow (`embed --model <name>` locally); other sets reuse the NM-017 and NM-018 vectors.
