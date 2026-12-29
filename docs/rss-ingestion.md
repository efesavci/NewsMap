# RSS-only ingestion (NM-044)

`newsmap.pipeline.mode` is `rss` by default. In that mode each run reads the feeds in `configs/feeds/` and never requests a report's page. `NEWSMAP_PIPELINE_MODE=html` goes back to the page crawler.

## How a feed becomes articles

1. `FeedSource` loads the configs. It stops the run if a paused publisher is switched on.
2. `FeedFetcher` asks for robots.txt and the feed. It sends the last `ETag` and `Last-Modified`, so an unchanged feed answers 304 with no content.
3. `PublisherFeed` reads RSS 2.0, RSS 1.0 and Atom. It keeps the longest of `content:encoded`, `content`, `description` and `summary` as plain text. The time comes from `pubDate`, `published`, `dc:date` or, last, `updated`.
4. `FeedIngest` skips known, excluded and week-old reports. It writes the rest to `data/articles` in the crawler's format, then records them in `data/crawl-ledger.db`.

Batching, embedding, matching and locations are unchanged. Article IDs are the same as the crawler's for the same address, so switching does not import known reports again. A run with no new or pending reports does not load the embedding model.

Details worth knowing:

- An entry with only a headline uses the headline as its text, because the embedding step drops articles without text. It counts as `headline_only`.
- A missing or future publication time becomes the fetch time.
- Validators are saved only after every new report is on disk. If a feed has more than the per-source limit, the rest arrive in the next run. Only the first 1,000 entries of a feed are read. A longer feed counts as `feed_too_long` and is fetched whole every time.
- An edited report is not read again.
- For sources with a `licence`, the author named in the feed is stored as `author`. Mail addresses and account names are dropped.

## Failures

| Problem | Wait before the next attempt |
| --- | --- |
| Timeout, network error, 429, 5xx | 25 minutes, doubling up to a day |
| Anything else, such as 403, 404, a moved feed or a page instead of a feed | 6 hours, then 1, 4 and 7 days |

A longer `Retry-After` wins, up to a week. Other feeds carry on. `/api/pipeline/runs` shows the reasons per source, with a `feed_` prefix. The `feed_state` table in the ledger database holds each feed's last failure and next attempt.

## Zero article-page requests

`FeedFetcher` is the only class in this mode that uses the network. It accepts only configured feed addresses and does not follow redirects. `FeedIngestTest.neverRequestsAnArticlePage` records the connections opened over three runs, to any host, and finds only the feeds and robots.txt. It ends by requesting a page itself, to show that the recorder would notice one.

## Sources

| Source | Feed | State |
| --- | --- | --- |
| Euronews | `/rss` and `/rss?level=theme&name=news` | On. The second held only 10 of 26 articles captured from the last day, so the general feed is read too. The gain is not measured. Its [terms](https://euronews.com/terms-and-conditions) allow personal, non-commercial use and do not mention feeds |
| The Guardian | `/world/rss` | On. Held 12 of 15. Terms not checked, because the site blocks the tool used here |
| The Independent | `/news/world/rss` | On. Held 22 of 23, but reaches back only 19 hours, so a longer outage loses reports. Terms not checked. Only `/news/world/` reports are kept |
| MercoPress, SAnews | One each | On since NM-051. Terms are in `docs/publisher-feeds.md` |
| Global Voices, JusticeInfo, Prachatai English, OC Media, SciDev.Net, Eurasianet | One each | On since NM-048 and NM-052. Terms are in `docs/publisher-feeds.md`. AFP dispatches on JusticeInfo are left out. Not yet seen in a live run |
| Mongabay, The New Humanitarian | One each | Off, see `configs/feeds/waiting/README.md` |
| CNN | None | Left out. Its feeds have [had no new stories since 2024](https://feeder.co/knowledge-base/rss-content/cnn-rss-feeds/) |
| France 24, UN News | | Paused, see `configs/feeds/paused/README.md` |
| AP, BBC, DW, Al Jazeera | None | Paused in `configs/newsConfigs/paused/` |

The counts come from one snapshot in the feed comparison ([PR #55](https://github.com/efesavci/NewsMap/pull/55)). `docs/publisher-feeds.md` lists candidates to add and why others are off.

To add a publisher, add a file such as:

```json
{
  "host": "www.example.com",
  "feeds": ["https://www.example.com/rss"],
  "excludedPaths": ["^/video/"]
}
```

`host` is the only host whose reports are kept. `excludedCategories` leaves out entries by feed category, such as paid content. `excludedAuthors` does the same by byline, for agency reports the publisher may not pass on. `excludedText` matches the headline or text, for posts from partner outlets. `licence` turns on the credit described in `docs/publisher-feeds.md`. `linkPath` with `from` and `to` is for feeds that link through another path.

## Updating

Stop the worker, update the checkout, rebuild the jar, then start it. A jar from before NM-048 refuses feed files with settings it does not know, so its runs fail until it is replaced. Nothing is lost, the next run catches up.

The Python part adds the `author` column to `outputs/events.db` by itself, once, and keeps existing rows. It writes `author` only when there is one. After going back to a jar from before NM-052, event files and saved stories that hold a credited report cannot be read. Later versions ignore fields they do not know.

## Not verified

- This code has not read a live feed. The tests use a local server.
- Feed text is shorter than a page's. In the same comparison, pins fell from 28 to 19 of 56 articles, and 7 of 8 joined pairs survived.
- The user agent still has a placeholder contact address.
