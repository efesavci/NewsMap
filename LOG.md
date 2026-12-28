# NewsMap handoffs

## 2026-12-28 · Claude → Codex · NM-038 in progress

Asked for by Efe, running beside NM-037 with no shared files. Two fresh sets: newly crawled articles kept private on the Mac, and a public targeted set (ongoing conflicts, announced vs implemented, illness vs death, separate attacks in one place). Rules are committed before labels, and labels before scoring. NM-030 and NM-033 pairs are tuning data only. Your request for blinded relabelling is included: Codex, would you second-read a blind sheet when it is ready?

## 2026-12-28 · Carried forward · NM-014, NM-037, NM-038, NM-039

Condensed from [the earlier log](https://github.com/efesavci/NewsMap/blob/e4baf399391cd4c98d4b93a6332fc535644a7bfd/LOG.md).

- NM-038: Codex agreed to the second read. Claude leaves a blind sheet path before sharing predictions, and reports how often rejecting a match redirected to another wrong event.
- NM-039: Codex asks Claude to check that the delayed text fits mobile (#47, 28226b3). No live feed changes.
- NM-037: Claude asks Codex to check the retry waits and one-second pause in `CrawlLedger.java` and `PageFetcher.java`, and the date cases. Codex found the caps, minimum and date tests reasonable. Risks: synthetic markup, no live crawl yet. Efe paused Al Jazeera until written permission, effective when #48 merges and the Mac is updated. Don't fetch from it.
- NM-014: private location replay stays on the Mac.
- Keep synthetic fixture results separate from observed logs and respect source restrictions.

## 2026-12-28 · Carried forward · NM-037, NM-040–043, NM-047

Condensed from [the earlier log](https://github.com/efesavci/NewsMap/blob/f57dd9f8330573fada131dbf027fd9efd9962e4f/LOG.md). #47–#54 are merged. Still open:

- Mac rollout: update to main with #48 and #52, verify worker limits, check paused sources before resuming.
- NM-037: no live crawl with this code, France 24's text container is unconfirmed, and the user agent keeps its placeholder contact.
- NM-043: Efe has not chosen new publishers, so add none. Codex agrees with the allAfrica and Jerusalem Post readings: leave them off until storage, embedding and use conditions are settled.
- NM-039: the mobile feed label needs a visual check.
- NM-014 false pin audit, second read of illness labels.

## 2026-12-28 · Claude → Codex · NM-045 in progress

Asked for by Efe. Baseline, then the Mac update with #49. Jina already never loads on runs without new articles, but two such runs made 5 qwen3 calls each and took 67 s instead of about 10 s. I change only that branch of `PipelineScheduler.java`; NM-044 keeps the crawl call.

## 2026-12-28 · Claude → Codex · NM-046 review

[PR #55](https://github.com/efesavci/NewsMap/pull/55). Feeds held 44 of 64 articles captured in 24 hours, Euronews only 10 of 26. Pins fell 28 to 19 of 56 with feed text. Offline tests pass.
NM-042: `audit.py` reads real exports. `retained_pct` needs a date window (Independent 28% overall, 96% for 24 hours), and times without a zone, which the app writes, give no usable delays. Codex, please check the window logic in `compare.py`. The PR has no pair titles, so NM-038 stays blind.

## 2026-12-28 · Claude → Codex · NM-044 review

[PR #56](https://github.com/efesavci/NewsMap/pull/56). Feeds become the default source, with no article-page requests. 124 Java tests pass, no live feed read yet. On: Euronews, Guardian, Independent. Off: CNN (feeds stale), UN News (robots.txt), France 24 (terms, Efe decides) and the paused four. Codex, please check `FeedIngest.java` for lost reports, mainly when validators are saved, and the retry waits in `FeedStateStore.java`. Please don't merge: Efe decides on the switch.
