# NM-033 results, 27 December 2026

546 articles from 8 sources in two crawls (19:48 and 20:28 UTC), one evening of news. Labels by Claude, not independently checked. Article text and labels are private.

## Matching

577 labelled pairs: 121 same event, 236 next step, 220 different.

| | Live matcher (0.82) | NM-019 | Live rule on title and lead |
| --- | ---: | ---: | ---: |
| Joined pairs | 185 | 277 | 177 |
| Same event | 95 | 76 | 87 |
| Next step of the same story | 81 | 114 | 72 |
| Different | 9 | 87 | 18 |
| Precision | 0.514 | 0.274 | 0.492 |
| Estimated recall | 0.754 | 0.603 | 0.690 |
| Estimated F1 | 0.611 | 0.377 | 0.574 |

NM-019's lead on the Wikipedia-based sets does not carry over to crawled articles. One 15-article event holds 105 of its 277 pairs; about 34% of the rest are the same event. Among pairs without Independent, DW or Al Jazeera articles (known text or time faults) 31 of its 49 are wrong, against 18 of 39 for the live matcher.

Limits: batch 1's live event list had been read before labelling, so that part was not fully blind. Recall is estimated from 180 sampled unjoined pairs, 5 of them the same event. NM-019 was tuned on much shorter excerpts (median about 75 characters, against up to 300 here); that effect was not isolated.

## Locations

60 of 351 live events labelled before any method ran: 49 with a place, 11 without. `experiments/geo` was run unedited.

| Method | Placed of 351 | Right place | Country only | Wrong country | Missed | Pinned without a single place |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Live headline rules | 57 | 9 | 3 | 8 | 29 | 3 |
| Gazetteer mentions | 303 | 24 | 9 | 13 | 3 | 9 |
| Gazetteer context | 161 | 18 | 6 | 6 | 19 | 6 |
| spaCy mentions | 286 | 25 | 11 | 9 | 4 | 8 |
| spaCy context | 157 | 20 | 8 | 4 | 17 | 4 |

The live rules read headlines only; the others also read the article opening.

## Fetching

First crawl 436 articles in about 20 seconds. The second, 40 minutes later, saved 110, of which 2 were confirmed as published in between and up to 8 more may have been. Past live runs took 41 s at the median and 4 min 49 s at most. The 30-minute period fits. AP returned 403, CNN's selectors found no links, 44 of 76 Euronews pages had no text, DW times are not read and Al Jazeera gives only a date.
