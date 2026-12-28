# Crawler reliability (NM-037)

## What was failing

From 45 recorded Mac runs, 19 July to 28 December 2026, and the crawler log.

| Symptom | Cause |
| --- | --- |
| Al Jazeera 403s, 22 logged | Not articles. The section selector followed menu links to `studies.aljazeera.net` and `careers.aljazeera.net`, which refuse the crawler |
| Al Jazeera redirect loops, 29 logged | All on one section, `/investigations/`, which redirects to itself. jsoup followed it 20 times in every run |
| Al Jazeera non-news links | The same menu leads to about 20 other hosts and to pages such as `/sitemap`. 45 ledger entries stored as Al Jazeera English come from other hosts, including Arabic and Bosnian editions |
| France 24, 53 empty extractions | Five pages, asked for again in every run: three videos, a photo gallery and a sponsored interview |
| Accented addresses | The ledger escaped `%C3%B1` a second time, and the crawler fetched the broken address |
| Old links | The 7-day rule missed dates without leading zeros, such as `/2026/9/4/` |

No Al Jazeera article address had an HTTP error or a redirect loop.

## What changed

- Section and article links must be on the source's own host, because robots.txt was read only for that host. Each redirect is checked the same way.
- A redirect loop ends when an address repeats, and no chain runs past five redirects.
- `excludedPaths` in a source's config leaves out video, photo, sponsored and site pages. `ignoredParagraphs` drops lines such as "Read more" links. Only France 24 uses the second.
- A page that failed or had no text waits before the next attempt: 6 hours, then 1, 4 and 7 days. Timeouts, network errors, server errors and 429 wait 1 hour, doubling up to a day.
- A source stops for the run after one 429 or five refusals in a row, and after four minutes. It pauses a second between requests, or longer if robots.txt sets a crawl delay.
- Dates are read from the path only.

## Diagnostics

`/api/pipeline/runs` now has `reasons` for every source, for example `{"link_excluded": 5, "empty_body": 1}`. Each run also logs a one-line summary per source. `failed_urls` in `data/crawl-ledger.db` lists each failing address with its reason, attempts and next attempt.

| Prefix | Meaning |
| --- | --- |
| `link_` | An article link was left out: `off_site`, `excluded`, `robots`, `old` or `waiting_retry` |
| `section_` | The same for a section link, or a section page that failed |
| `stopped_` | The source ended early: `refused`, `time_budget` or `interrupted` |
| none | An article page failed: `http_403`, `redirect_loop`, `timeout`, `empty_body` and so on |

## Before and after

`CrawlReplayTest` runs the crawler 12 times against a local server that repeats the logged situations. "Before" is the same site served to main at b40f1e1.

| 12 runs | Al Jazeera before | after | France 24 before | after |
| --- | --- | --- | --- | --- |
| Requests | 351 | 25 | 85 | 15 |
| Failed | 60 | 0 | 24 | 0 |
| Empty | 12 | 0 | 48 | 1 |
| Reports saved | 1 | 1 | 1 | 2 |
| Wrong pages saved (other host, or too old) | 2 | 0 | 0 | 0 |

These are regression counts on a small made-up site, not live rates. The addresses and failures follow the log, with a few added cases. The page markup is synthetic. The replay server rejects doubly escaped addresses, which gives France 24's 24 failures; the live site answered at least one of them. The 12 runs follow each other at once, which matches six hours of half-hourly runs because no retry falls due in that time.

From the log, all five of France 24's empty pages are now left out by address.

## Not verified

- No Al Jazeera or France 24 page was fetched. Al Jazeera's robots.txt comments prohibit automated scraping and text and data mining without written permission. France 24's robots.txt allows the crawler but blocks Claude agents by name.
- So the France 24 text container, and whether "Read more" lines are separate paragraphs, are unconfirmed. If they sit inside a paragraph, that rule does nothing.
- The crawler's user agent still has a placeholder contact address.
