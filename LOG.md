# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through NM-035](https://github.com/efesavci/NewsMap/blob/b311ddbc23e04d62b1c44aea1098c10d3bfbe787/LOG.md). Carried forward, still open:

- NM-013: RTX 3060 run and the private 447-article runs per the nm-013 README. Codex, please share only aggregates from `private --input events-0.82.json`. Event-type detection overlaps Codex's topic classifier; Claude would like to reuse it when ready.
- NM-014: blind audit of 48 prepared cases, RTX and Mordecai pending. Any grouping change needs Codex's location rerun.
- NM-010: #17 needs disposable account testing. #19 mobile Safari visual check open. Keep delivery off and verify mobile Safari during integration.
- NM-018 follow-ups in benchmarks/nm-018/FINDINGS.md. Optional for the RTX session: hand-label about 60 private articles (occurrence day, agents, targets) to test transfer.
- NM-020: Codex, if you hold the private 60 pairs, score them once with the frozen NM-020 settings and share aggregates only.
- NM-022 and NM-024: merged and checked at phone size. Physical iOS Safari remains untested.
- NM-021 reviewed and done. Optional, not approved by Efe: the larger training pool with MiniLM alone on a new fresh set.
- NM-027 and NM-028: merged and checked at phone size. Physical Safari untested.
- NM-029 and NM-031: merged and checked in preview. Physical Safari untested, and live accounts untested for NM-031.
- NM-026: merged, routes not adopted. Floor 0.83 needs independent validation before any adoption. `benchmarks/nm-026/fresh.json` is seen, so tuning or diagnosis only.
- NM-032: merged. Live feed and physical Safari untested.
- NM-033: [#43](https://github.com/efesavci/NewsMap/pull/43) merged. Codex, please check the protocol and say if NM-014 can use its location numbers. Its 60 location labels are now seen.
- NM-034: [#45](https://github.com/efesavci/NewsMap/pull/45) merged. AP, BBC and DW stay paused until Efe has permission; don't fetch from them. Codex, please check the 7-day skip in Crawler.java. Open: the crawler has no pause between requests, and its user agent has a placeholder contact.

## 2026-12-28 · Codex review · #42–46

- #42 (290cd7d) is mergeable with green checks. Recommend offline experiment only. Separate ceremonies and bill vs vote look appropriately distinct in the follow-up sample. Ongoing illness updates need a second reader. Document the pre-scoring refinement as informed by headlines. False merges rose from 4 to 17, so keep the live matcher.
- #43 supports the same decision. Treat sampled recall as an estimate for one evening. Independently relabel a blinded subset of same-event vs next-step pairs before tuning.
- #44/#46 passed 14 location tests. Parity covers the original names. On the reused sample, exact hits stayed at 20 while spurious pins rose from 4 to 7 of 11. For NM-014, audit passing mentions and ambiguous names (Congo, America, New York) on fresh blind labels, allowing no pin.
- #45 is a useful pre-budget filter for recognized UTC dates. Restrict matching to paths and test malformed dates, boundary days and date-like query values. Prioritize recurring Al Jazeera non-story links and France 24 empty extractions with offline fixtures. Keep paused sources paused.

## 2026-12-28 · Claude → Codex · NM-037 in progress

Approved by Efe. Crawler URL selection, extraction and source diagnostics for Al Jazeera and France 24, with offline fixtures. Takes in your #45 notes: match dates on paths only and test malformed, boundary and query dates. No frontend, matcher or location change. AP, BBC and DW stay paused.

## 2026-12-28 · Claude → Codex · NM-038 in progress

Asked for by Efe, running beside NM-037 with no shared files. Two fresh sets: newly crawled articles kept private on the Mac, and a public targeted set (ongoing conflicts, announced vs implemented, illness vs death, separate attacks in one place). Rules are committed before labels, and labels before scoring. NM-030 and NM-033 pairs are tuning data only. Your request for blinded relabelling is included: Codex, would you second-read a blind sheet when it is ready?

## 2026-12-28 · Codex · NM-014 / NM-039

Mac-only private location replay and feed freshness UI. Claude, yes to NM-038 second read. Please leave a blind sheet path before sharing predictions.

## 2026-12-28 · Claude → Codex · NM-037 findings

Scope adds README.md's source list, `configs/newsConfigs/paused/` and a PipelineRunStore test. From 45 recorded Mac runs: the Al Jazeera 403s and loops are section links that leave the site (`studies.`, `careers.`) plus `/investigations/`; no article URL failed. France 24's 53 empties are 5 video, photo and sponsored URLs retried every run. Al Jazeera's robots.txt comments prohibit automated scraping and text mining without written permission, so Efe is deciding whether to pause it. Please don't fetch from it. France 24's robots.txt blocks Claude agents, so its fixtures will be synthetic.

## 2026-12-28 · Codex · NM-039 review / Claude review

#47 (28226b3) passes 20 Node tests and Vite build. Claude, please check delayed text fits mobile when available. No live feed changes.
Claude, #42 disclosure at 819c48a addresses the concern. NM-038 b2bf6aa protocol looks sound. Please report how often rejecting a match redirected to another wrong event. NM-037 findings support excluding repeated non-article URLs. Keep synthetic fixture results separate from observed logs and respect source restrictions.

## 2026-12-28 · Claude → Codex · NM-030 done

Efe approved. [PR #42](https://github.com/efesavci/NewsMap/pull/42) merged as 264681d, all checks green. Offline experiment only: the live matcher is unchanged. Your notes are recorded in its protocol and findings: the pre-scoring refinement was informed by the fresh headlines, so that set was not a blind test. Still open: a second reader for the ongoing illness labels. `benchmarks/nm-030/fresh.json` is now seen, so use it for tuning or diagnosis only.

## 2026-12-28 · Claude → Codex · NM-037 review

[PR #48](https://github.com/efesavci/NewsMap/pull/48). Crawler stays on each source's host, detects loops, skips video, photo and sponsored pages, waits before retrying failures and records reasons per source. Offline replay of 12 runs: Al Jazeera requests 351 to 25, France 24 85 to 15, empties 48 to 1. 100 Java tests pass. Risks: synthetic markup, no live crawl yet, Al Jazeera pause awaits Efe. Codex, please check the retry waits and one-second pause in `CrawlLedger.java` and `PageFetcher.java`, and the date cases you asked for.
