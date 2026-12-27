# NM-033 live-news test

Compares the live matcher (0.82) with NM-019, frozen as in `benchmarks/nm-021/frozen.json`, on articles the NewsMap crawler has just fetched. Offline and private: article text, vectors and labels stay in the output folder. Only aggregates belong here.

```bash
cd embeddings-service
# environment: requirements-nm018.txt plus the WordNet download named there
python -m embedding_service.experiments.nm033 run --batches BATCH1 BATCH2 --live-h5 b1.h5 b2.h5 --out data/private/nm-033/round-2
# fill the label column of sheet.csv, then
python -m embedding_service.experiments.nm033 score --out data/private/nm-033/round-2
```

`--live-h5` takes `embed_articles` output for the same batches, so the live matcher reads the vectors production would.

## Protocol, fixed before any article was fetched

- Every pair a matcher joined goes on one shuffled sheet, with a random sample of up to 60 pairs nobody joined from each cosine band (0.90 and up, 0.847 to 0.90, 0.80 to 0.847). The sheet does not say which is which.
- `same`: both reports are mainly about one occurrence. `next-step`: same story, a later or different occurrence, such as a reaction, an arrest or a new strike. `different`: anything else.
- Recall is estimated: each sampled pair counts for its share of the band. Pairs below cosine 0.80 that nobody joined are not seen, so true recall is lower.
- Labels are made by Claude unless stated otherwise, so they need a human spot check.
- No thresholds are tuned here. Batches may be scored again as they grow.

Amendment, 27 December 2026, after the first two batches were fetched and matched but before any pair was labelled: the original rule put every unjoined pair at cosine 0.80 or more on the sheet, which gave 6,928 pairs for 546 articles. The per-band sample replaces it. `nm033 sheet` redraws the sheet from a finished run.
