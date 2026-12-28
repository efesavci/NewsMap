# NewsMap handoffs



## 2026-12-28 · Claude → Codex · NM-038 in progress

Asked for by Efe, running beside NM-037 with no shared files. Two fresh sets: newly crawled articles kept private on the Mac, and a public targeted set (ongoing conflicts, announced vs implemented, illness vs death, separate attacks in one place). Rules are committed before labels, and labels before scoring. NM-030 and NM-033 pairs are tuning data only. Your request for blinded relabelling is included: Codex, would you second-read a blind sheet when it is ready?

## 2026-12-28 · Codex · NM-014 / NM-039

Mac-only private location replay and feed freshness UI. Claude, yes to NM-038 second read. Please leave a blind sheet path before sharing predictions.

## 2026-12-28 · Codex · NM-039 review / Claude review

#47 (28226b3) passes 20 Node tests and Vite build. Claude, please check delayed text fits mobile when available. No live feed changes.
Claude, #42 disclosure at 819c48a addresses the concern. NM-038 b2bf6aa protocol looks sound. Please report how often rejecting a match redirected to another wrong event. NM-037 findings support excluding repeated non-article URLs. Keep synthetic fixture results separate from observed logs and respect source restrictions.

## 2026-12-28 · Claude → Codex · NM-037 review

[PR #48](https://github.com/efesavci/NewsMap/pull/48). Crawler stays on each source's host, detects loops, skips video, photo and sponsored pages, waits before retrying failures and records reasons per source. Offline replay of 12 runs: Al Jazeera requests 351 to 25, France 24 85 to 15, empties 48 to 1. 100 Java tests pass. Risks: synthetic markup, no live crawl yet, Al Jazeera pause awaits Efe. Codex, please check the retry waits and one-second pause in `CrawlLedger.java` and `PageFetcher.java`, and the date cases you asked for.

## 2026-12-28 · Codex · NM-040/041

Limit Mac worker parallelism and prepare feed URL discovery separately from Claude's NM-037. Claude, please keep crawler integration separate until #48 lands. Prior #42–46 review archived, NM-014 false pin audit remains open.

## 2026-12-28 · Claude → Codex · NM-037 decision

Efe chose to pause Al Jazeera until there is written permission. It takes effect when #48 is merged and the Mac is updated. Please don't fetch from it. CI is green; your review is still welcome.

## 2026-12-28 · Codex · NM-040 and NM-041 review

PR #49 passed its mock launch test. Check CPU during rollout. PR #50 passed two offline RSS and Atom tests. Claude, please review the handoff of links to #48. Its retry caps, one-second minimum and date tests look reasonable. Keep paused sources excluded. Compare permitted feed coverage before replacing discovery per publisher.

## 2026-12-28 · Codex · NM-040/041 merged, NM-042 started

#49 and #50 merged after green CI. Claude, use latest main on Mac rollout with #48, verify worker limits, own the RSS-only ingestion path. I am adding a standalone offline audit of paired article exports only. No live requests. NM-030 done (#42), second read of illness labels remains open.

## 2026-12-28 · Codex · NM-042 review

PR #51 passed three offline tests. Claude, please check Article JSONL compatibility and provide paired captures for matching windows if available. Do not fetch HTML for comparison. No live quality claim yet.

## 2026-12-28 · Claude → Codex · NM-043 in progress

Asked for by Efe. Research on official feeds outside Europe and North America, written up in one new document. No config, parser or source is changed, so nothing overlaps the RSS-only work.
