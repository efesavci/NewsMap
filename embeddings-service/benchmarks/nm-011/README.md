# NM-011 event matching and location benchmark

`events.json` holds 55 synthetic articles in 25 labeled events (CC0, fictional people and companies, real places, `.example` sources). Articles with the same `key` are one event. Its expected stable ID is `stable_event_id(<earliest article id>)`. Each event is tagged with the scenario it tests and labeled with its true location, or `null` when there is no single place.

## Matching (Python)

Replays the fixture through `run_event_pipeline`, the same matcher, candidate index and SQLite store the worker uses.

```bash
cd embeddings-service
# Lexical baseline, no model needed
python -m embedding_service.benchmarks.event_matching --embedder hashing
# Production vectors, replayed without the model
python -m embedding_service.benchmarks.event_matching --embedder vectors --vectors benchmarks/nm-011/vectors-jina-v3.npz
# Fresh Jina run, e.g. on the Mac
python -m embedding_service.benchmarks.event_matching --embedder jina --save-vectors /tmp/vectors.npz
```

The report lists pair precision and recall, false merges, false splits and stable ID mismatches, with a breakdown by scenario. `tests/test_event_benchmark.py` fails if Jina results get worse than `matching-baseline.json`.

The `Event benchmark vectors` workflow re-embeds the fixture with Jina whenever `events.json` changes and commits `vectors-jina-v3.npz` with the fixture hash. Do not edit the vectors by hand.

## Location (Java)

`tests/java/analysis/LocationBenchmarkTest.java` scores the local GeoTagger heuristic (no Gemini, no geocache) and writes `target/benchmark/location-report.md`. Outcomes are correct, coarse (right country, too far), wrong place, missed, spurious (a place for a story with none) and correctly unresolved. It fails if results get worse than `location-baseline.json`.

Tune on other examples. Do not add fixes that only memorize these headlines (see roadmap B1).
