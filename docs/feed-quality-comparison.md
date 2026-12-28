# RSS feeds against existing captures

NM-046, 28 December 2026. One feed snapshot was compared with an article capture made 30 minutes earlier.

## Result

- **Coverage:** the feeds held 44 of the 64 articles captured from the previous 24 hours (69%). The Independent and the Guardian are well covered. Euronews is not.
- **New articles:** 24 of the 71 feed items from those 24 hours had never been fetched by the live crawler, 18 of them from the Guardian.
- **Duplicates, dates and headline-only items:** none of the 122 feed items was a duplicate, undated or headline-only. None had full text either.
- **Map pins:** this is the main cost. With feed text, 19 of 56 articles got a pin, against 28 with full text.
- **Event grouping:** 7 of 8 joined pairs survived with real feed text. In a larger simulation, 12 of 20 survived.

The Guardian and the Independent are reasonable to run from RSS. Euronews would lose more than half of its recent articles with the feed tested here. Expect about a third fewer pins until locating works better on short text.

## What was compared

| | |
| --- | --- |
| Capture | Crawl of 28 December, 02:10 UTC, already on the Mac |
| Feeds | Each requested once from the Mac at 02:40 UTC. No article page was opened |
| Compared | The Guardian (`/world/rss`), Euronews (`/rss?level=theme&name=news`), the Independent (`/news/world/rss`) |
| CNN | The connection to `rss.cnn.com` closed before any response. Not retried, so nothing is known about its feed |
| Left out | AP, BBC, DW and Al Jazeera are paused. France 24 was not requested because its terms are under review |
| UN News | Its feed was requested once before we noticed that its robots.txt disallows that address (see [PR #54](https://github.com/efesavci/NewsMap/pull/54)). The file was set aside and is not used here |

No RSS export existed before this, so there is one snapshot and not a series.

## Coverage and freshness

| | Guardian | Euronews | Independent |
| --- | --- | --- | --- |
| Captured in the last 24 hours | 15 | 26 | 23 |
| Of those, also in the feed | 12 (80%) | 10 (38%) | 22 (96%) |
| Of those captured in 72 hours, also in the feed | 19 of 22 | 10 of 61 | 22 of 35 |
| Feed items from the last 24 hours | 30 | 14 | 27 |
| Of those, never fetched by the live crawler | 18 | 3 | 3 |
| Items in the feed | 45 | 50 | 27 |
| Age of the newest item | 40 minutes | 5.4 hours | 77 minutes |
| Median age of an item | 15.2 hours | 59.8 hours | 9.3 hours |
| Age of the oldest item | 117 hours | 90 hours | 19 hours |

- Euronews is not losing articles because the feed is too short. It reaches back 90 hours and still lacks most of the captured articles, so it probably carries a different selection from the pages we crawl. Its newest item was also the newest article in the capture, so the feed was not behind the site.
- The Independent's feed reached back only 19 hours. If the Mac is off for longer than that, articles are missed for good.
- Publication times matched the captured page exactly for nearly all shared articles. One Independent article differed by 11.6 hours.
- The delay between publication and appearance in a feed cannot be measured from one snapshot. That needs repeated checks, which RSS-only mode will produce.

## Text length

| Median characters | Guardian | Euronews | Independent |
| --- | --- | --- | --- |
| Feed summary | 529 | 184 | 138 |
| Captured article | 4,714 | 3,012 | 3,798 |

The embedder reads the first 2,000 characters and the locator the first 500, so Guardian summaries are close to what the locator already uses.

## Effect on pins and events

Each article was run twice through the production embedder, matcher and locator code with the same headline, date and id. Only the text changed. Full text is the reference, **not a verified correct answer**.

| | Articles | Pins, full text | Pins, short text | Same pin | Changed | Lost | Gained |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Real feed summaries | 56 | 28 | 19 | 17 | 1 | 10 | 1 |
| Headline only | 56 | 28 | 11 | 10 | 1 | 17 | 0 |
| Simulated: article openings cut to feed length | 226 | 103 | 62 | 59 | 3 | 41 | 0 |

| | Articles | Pairs joined, full text | Pairs joined, short text | Kept | Lost | Added |
| --- | --- | --- | --- | --- | --- | --- |
| Real feed summaries | 56 | 8 | 7 | 7 | 1 | 0 |
| Headline only | 56 | 8 | 7 | 7 | 1 | 0 |
| Simulated: article openings cut to feed length | 226 | 20 | 13 | 12 | 8 | 1 |

- Nine of the ten pins lost with real summaries were from the Independent, which has the shortest summaries. None were from the Guardian.
- Most losses leave an article unplaced and do not move it. Some of the full-text pins that disappeared looked wrong, so not every loss is harm.
- Short text mostly splits stories. It added one pair in the simulation and none with real summaries.
- Eight and 20 pairs are small samples. The simulation cuts article openings, which are written differently from feed summaries.
- The embedding tokenizer printed a warning about its regex pattern. Both versions used the same tokenizer. Whether production prints it too was not checked.

## Before RSS replaces crawling

1. `load_articles` in `embeddings-service/src/embedding_service/io/articles.py` silently drops any article with an empty body. No item here was headline-only, but a feed that sends one would lose it unless ingestion puts the headline in the body.
2. Check whether Euronews offers further official feeds that cover the missing sections, and whether its terms allow them.
3. Repeat this with several snapshots once RSS-only mode is running, to measure delay and to get a larger sample of pairs.

## Notes on the audit script in PR #51

It reads both exports without errors and agreed with this comparison on shared URLs. Two things to know when reading it:

- `retained_pct` covers every article in the capture, however old. It gives the Independent 27.8%, while the last 24 hours are at 96%, because the crawl also picks up older articles still linked on the page. A date window would fix this.
- `median_minutes` skips times without a zone. The app writes `2026-12-27 19:30:25`, so on the app's own exports it finds no usable delays. On a single snapshot it reports the age of the items and not the delay.

## Reproduce

Feeds, exports and the list of changed articles stay in a private folder on the Mac and are not in the repository.

```sh
cd experiments/feed_comparison
python3 -m unittest
python compare.py --feeds FEEDS --capture CAPTURE --older OLDER --ledger LEDGER_COPY \
  --captured-at 2026-12-28T02:10:07Z --fetched-at 2026-12-28T02:40:34Z --out PRIVATE_OUT
python impact.py --data PRIVATE_OUT --geonames data/geonames-cities500.zip --now 2026-12-28T02:10:07Z
```

`impact.py` needs the embeddings-service environment and loads the embedding model. It took two minutes on the Mac.
