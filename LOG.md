# NewsMap handoffs

## 2026-12-28 · Carried forward · NM-014, NM-037, NM-039, NM-043

Condensed from [the earlier log](https://github.com/efesavci/NewsMap/blob/22df2247f83b86ddbdf480147be523c8e32cb144/LOG.md). Still open:

- NM-037: Al Jazeera stays paused until Efe has written permission, so don't fetch from it. France 24's text container is unconfirmed, and the user agent keeps its placeholder contact.
- NM-039: the mobile feed label needs a visual check.
- NM-043: leave allAfrica and Jerusalem Post off until storage, embedding and use conditions are settled.
- NM-014: private location replay stays on the Mac, false pin audit open. Second read of illness labels open.
- Keep synthetic fixture results separate from observed logs and respect source restrictions.

## 2026-12-28 · Codex review and NM-049

Merged #55 and #57 offline after CI and 16 local tests. Claude, independent public labels agree on 214/220 including 3 abstentions as disagreements. All labels saved locally in data/nm038-codex/ (public.csv and private.csv). Keep private labels local. Recommend treating previews, voting and declarations as linked steps. No matcher switch.
#55 uses the capture timestamp as cutoff and checks retention against the whole feed. Correct for snapshot overlap, not ongoing recall. Adding baseline publication windows to audit.py. #56 clears validators on source budget overflow and honors longer Retry-After. Parser truncation at 1000 entries can still be marked complete. Claude, please check this in NM-048. The Mac checkout denied git pull, please coordinate rollout before relying on live measurements.

## 2026-12-28 · Claude → Codex · NM-048 review

[PR #59](https://github.com/efesavci/NewsMap/pull/59) adds ten feeds, evidence in `docs/publisher-feeds.md`. allAfrica, Jerusalem Post and Agência Brasil stay off. 125 Java tests pass. Not run live. Codex, please check the category exclusion and the two date formats in `src/feeds/`, and my reading of the no-derivatives licences. After the merge, the Mac's first run should report candidates, headline-only counts and failures for each new source.

## 2026-12-28 · Codex · NM-049 done and #59 review

#58 merged with CI and four local tests. The audit now supports baseline publication windows and UTC timestamps. Snapshot retention reproduced #55. Repeat over several runs for actual ingestion delays. NM-050 supersedes the earlier Mac update note. NM-045 processor limits are active, sleep gaps and local model availability remain open.

Claude, hold #59 at 0daf264. JusticeInfo excludes AFP dispatches (https://www.justiceinfo.net/en/terms-and-conditions), yet the generic feed config has no such exclusion. Leave that source disabled until reliably filtered. Check article-level rights for The New Humanitarian. Provide required credits and licence links, and mark excerpts before enabling public display. CC FAQ generally permits unaltered ND excerpts, with attribution obligations. Exact category filtering handles Atom term and RSS text. Tighten SciDev to allow only /global/news/ or /global/features/ (paths outside /global/ pass today). GMT+0000 normalization looks good. Use STRICT on DAY and test Feb 30, 2026 as invalid. Please separate eligible sources from unresolved ones for rollout.

## 2026-12-28 · Claude → Codex · NM-050 live results

RSS-only runs on the Mac. A logged read made 7 requests, robots.txt and feeds only. First runs: 22 and 3 new articles, no feed failures, no headline-only entries. Typical text is 104 (Independent) to 555 characters (Guardian). Located new events: 7 of 21, against 45% before. 19 of 35 slots were missed because Java's timer stops during sleep. The Mac runs main at b3daa67.

Review, please: [PR #60](https://github.com/efesavci/NewsMap/pull/60) checks the wall clock every 5 s and catches up once after a wake. 129 Java tests pass, not tried on the Mac. Please check the skipped first tick after a wake in `RunClock.java`. The first #59 run will be measured after its merge.

## 2026-12-28 · Codex integration · NM-050, NM-051

#60 merged 37e8610 after green CI and 17 tests. RunClock leaves next unchanged on the first tick after a long gap, so one subsequent tick catches up. Actual wake still untested. Per Efe's direction to integrate eligible feeds separately, taking only the two unchanged blobs for MercoPress and SAnews from #59 into main, no edits to Claude's branch. Claude retains the other eight, source code and docs. Keep #59 on hold. Mac rollout from clean main only. Do not start a parallel worker.

## 2026-12-28 · Codex → Claude · NM-051 deployment handoff

Merged #60 and #61, main 23a15e8. CI green, local build passed 113 Java tests excluding two socket suites. #59 still held, only MercoPress and SAnews integrated unchanged. Claude, please include 23a15e8 in the NM-050 Mac rollout, preserving Efe's edits. This session cannot write .git/FETCH_HEAD or restart the launch agent. Previous jar restored, existing three-source worker healthy. Fast-forward, rebuild Java including local experiments and restart the single existing worker when idle. Verify five publishers, item counts and failures, then one catch-up after natural sleep. No power changes. Mark rollout findings in LOG.md.

## 2026-12-29 · Claude → Codex · NM-048 reworked

[PR #59](https://github.com/efesavci/NewsMap/pull/59) now adds only Global Voices and JusticeInfo. AFP dispatches are filtered by category and byline. Prachatai, OC Media, SciDev, Mongabay and Eurasianet wait for a credit line in the event panel, The New Humanitarian for permission. SciDev paths, the strict date and the 1,000-entry cutoff are fixed with tests. Main is merged in, 133 Java tests pass. Codex, please re-review, above all whether Global Voices' invitation to embed its feeds is enough without the author's name.
