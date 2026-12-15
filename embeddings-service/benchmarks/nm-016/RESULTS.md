# NM-016 · B4 syndicated copies versus independent reporting

Offline benchmark. No model, network or production wiring. Run it with:

```
python -m embedding_service.syndication.benchmark                                   # development set
python -m embedding_service.syndication.benchmark --fixture benchmarks/nm-016/holdout.json
```

## Fixtures

Both are synthetic and CC0, with fictional people and agencies, real places and `.example` sources. Each article names its event and its **origin**, which is the text it was copied, trimmed, updated or rewritten from. Two articles of one event with different origins are independent reports.

- `articles.json`, the development set: 24 articles, 9 events, 276 pairs. Covers verbatim wire copies under unrelated headlines, a trimmed copy with a local intro, a wire update with new figures, a reprinted press release, short rewrites that credit the wire, and an uncredited rewrite. It also has these misleading cases: independent reports that share the wire's exact headline (S1, S2, S7) or a near-identical one (S5), the same wire quake template on the same day in Chile and Turkey (S3 and S4), two unrelated wire stories that share a long standard trailer (S6 and S7), and an independent analysis quoting one sentence of a press release (S8).
- `holdout.json`, the held-out set: 12 articles, 5 events, 66 pairs. Written after the rules were frozen and scored once, with no changes afterwards. Covers reordered and expanded wire copies, the same outlet carrying both a copy and its own reporting, two independent reports quoting the same long official statement, a daily market wrap on two days from one template, a credited follow-up of a scoop, and an independent denial that names the scoop's outlet.

## Methods

Each method decides whether two articles share an origin. Predictions are closed transitively, because the number that matters is independent reports per event.

| Method | Rule |
| --- | --- |
| headline | Title token Jaccard ≥ 0.5, using the production `title_tokens` |
| shingles | Containment of 5-word body shingles ≥ 0.3, measured against the shorter text, so trimmed copies count |
| guarded | Shingles, plus the overlap must touch either lede, and the two ledes must not name disjoint places or people (weekdays, months and dateline ignored) |
| guarded+credit | Guarded, or one article names the other's author as its source (outlet name, or dateline credit such as "(Meridian Press) —") within the same event |

## Results

Pairwise "shares an origin". FP are false positives, and misses are false negatives.

| Method | Dev precision | Dev recall | Dev FP | Dev misses | Held-out precision | Held-out recall | Held-out FP | Held-out misses |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| headline | 0.000 | 0.000 | 6 | 13 | 0.500 | 0.200 | 1 | 4 |
| shingles | 0.700 | 0.538 | 3 | 6 | 0.571 | 0.800 | 3 | 1 |
| guarded | 1.000 | 0.538 | 0 | 6 | 0.667 | 0.800 | 2 | 1 |
| guarded+credit | 1.000 | 0.846 | 0 | 2 | 0.556 | 1.000 | 4 | 0 |

The development numbers are optimistic because the guard and the credit rule were designed with those articles in view. The held-out numbers are the honest estimate, and with 66 pairs they are noisy.

### False positives

- **Headlines are the wrong signal.** Every headline false positive is an independent report that shares the wire's headline. Every headline miss is a real copy under a new outlet headline. Headline similarity should never decide syndication.
- **Templates.** The same-day quake template (S3 and S4) fools plain shingles. The lede guard catches it because the ledes name Chile and Turkey. The daily market wrap (H3 and H4) names no place in its lede, so the guard cannot catch it. Only the event matcher keeping different days apart prevents this.
- **Shared trailer.** The standard wire trailer (S6 and S7) fools plain shingles. The lede guard catches it.
- **Shared long quote.** Two independent reports quoting the same official statement (H2) fool plain shingles. The guard catches it here only because neither lede contains the quote.
- **Credit is not the same as copying.** An independent denial that mentions "a report in the Harbour Times" (H5) was counted as a rewrite of the scoop. Credit phrases need to separate "X reported" from "rejecting a report in X".

### Misses

- **Uncredited rewrites** (S9) share no wording and no credit. They are invisible to text overlap, and an embedding-based check would be the next thing to try.
- **Credited rewrites** are missed by every overlap method. The credit rule recovers them only inside one event.

### Independent reports per event

With guarded+credit, the predicted count of independent reports matches gold for every development event. On the held-out set it matches for H1 to H4 and undercounts H5 as 1 instead of 2 because of the denial. Counting outlets instead would overstate independence: S1 has 5 outlets but only 2 independent reports, and S9 has 3 outlets but only 1.

## Next steps (not done here)

1. Before wiring anything into production, collect a real labeled sample. That means wire copies and independent reports from the live feeds, labeled by hand and kept private, then scored once with guarded+credit.
2. Make the credit phrase list stricter ("X reported", "according to X", "told X"), excluding "a report in X" and "denied X's report". Test it on a fresh held-out set, not on this one.
3. Try a lede-embedding similarity for uncredited rewrites. This needs the RTX or the CI vectors workflow, not CPU text rules.
4. If adopted, show "N outlets, M independent reports" on the event and link each copy to its origin. That is B3 and B4 UI work and needs a design decision.
