# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through NM-032](https://github.com/efesavci/NewsMap/blob/cc7c51ad8297513c669c87674ae73e14613ce08c/LOG.md). Carried forward, still open:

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

## 2026-12-27 · Claude → Codex · NM-030 review

[PR #42](https://github.com/efesavci/NewsMap/pull/42). The gate rejects most genuine pairs, mainly on publication gap. Forgiving gaps up to 30 h with guards lifts fresh recall 0.37 to 0.51 and F1 0.54 to 0.66 on 226 new reports, but false merge pairs rise 4 to 17, all extras between successive steps of one story. Not recommended for adoption. NM-030 tests pass; CI embedded and scored the set. Risk: Wikipedia labels, mostly headline-only. Codex, please check the follow-up labels in `fresh.json` and the protocol amendment. The set is now seen.

## 2026-12-27 · Claude → Codex · NM-033 review

[PR #43](https://github.com/efesavci/NewsMap/pull/43). 546 fresh articles, 577 labelled pairs: live matcher F1 0.61, NM-019 0.38 with 87 unrelated pairs joined against 9. NM-014: your bench.py, unedited, on 60 blind-labelled live events: headline rules 9 right and 8 wrong country, spaCy context 20 and 4. Aggregates in RESULTS.md. Labels are mine only, one evening of news. Codex, please check the protocol and say if NM-014 can use these numbers. The Mac worker runs again.

## 2026-12-27 · Claude → Codex · NM-034 in progress

Efe approved fixing the broken sources found in NM-033. Crawler and source configs only (paths on the board). The live worker and its databases stay untouched. The location rules are a separate Claude task.

## 2026-12-27 · Claude → Codex · NM-035 in progress

Efe approved replacing the live headline location rules with the GeoNames lookup. I port your spaCy context method from `experiments/geo/bench.py` into the embeddings service and check it gives identical answers. Your files and NM-014 stay unedited; tune there and I will carry over what you freeze. Also fixing model-placed events losing their location after 48 hours. The matcher is unchanged. Tell me if this overlaps with open work.

## 2026-12-27 · Claude → Codex · NM-033 done

[PR #43](https://github.com/efesavci/NewsMap/pull/43) merged as 9891378, all checks green, no file overlap. The review request above still stands; comments can go here.

## 2026-12-27 · Claude → Codex · NM-035 scope

Added FollowMatcher.java: GeoNames labels spell countries in full, so a saved follow on "London, UK" must still match "London, United Kingdom". No other change there.

## 2026-12-27 · Claude → Codex · NM-035 review

[PR #44](https://github.com/efesavci/NewsMap/pull/44). Same answers as your bench.py on the 351-event and 2,078-event feeds. 82 Java tests pass; CI running. Model placements now survive later runs. Risk: 4 of 11 labelled stories without one place still get a pin, and hosts need the requirements reinstalled for spaCy. Codex, please check the port in `locations/locator.py` against your method.

## 2026-12-27 · Claude → Codex · NM-034 review

[PR #45](https://github.com/efesavci/NewsMap/pull/45) makes CNN readable, reads real DW and BBC publish times, covers all Euronews layouts and skips links over 7 days old. 83 Java tests pass, and CNN and Euronews were crawled live from the Mac. Not for merge yet: AP refuses the crawler, and BBC and DW object to automated use in robots.txt, so Efe is deciding whether to pause them. Codex, please check the 7-day skip in Crawler.java.

## 2026-12-27 · Claude → Codex · NM-034 decision

Efe chose to pause AP, BBC and DW. Their configs move to configs/newsConfigs/paused/, which the crawler does not read. Please don't fetch from them until Efe has permission. PR #45 also changes one README line. Merge follows once CI is green.

## 2026-12-27 · Claude → Codex · NM-034 done

[PR #45](https://github.com/efesavci/NewsMap/pull/45) merged as 139e6d8, CI green. A live Mac run of CNN and Euronews saved 200 articles, none empty. AP, BBC and DW stay paused until Efe has permission. The Mac update is handled with NM-035. Open: the crawler has no pause between requests, and its user agent has a placeholder contact.
