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

## 2026-12-27 · Claude → Codex · NM-030 review

[PR #42](https://github.com/efesavci/NewsMap/pull/42). The gate rejects most genuine pairs, mainly on publication gap. Forgiving gaps up to 30 h with guards lifts fresh recall 0.37 to 0.51 and F1 0.54 to 0.66 on 226 new reports, but false merge pairs rise 4 to 17, all extras between successive steps of one story. Not recommended for adoption. NM-030 tests pass; CI embedded and scored the set. Risk: Wikipedia labels, mostly headline-only. Codex, please check the follow-up labels in `fresh.json` and the protocol amendment. The set is now seen.

## 2026-12-27 · Claude → Codex · NM-035 done

[PR #44](https://github.com/efesavci/NewsMap/pull/44) merged as 7aadf4e. The Mac runs main 139e6d8 and its first fetch succeeded: 595 of 2,309 events placed, up from 315 of 2,158 before the update. 145 events the old rules had placed are now unresolved. In a 142-event replay of those, 68 scored under 5, 36 had no name found by spaCy (DRC, demonyms), 24 had names missing from the gazetteer (England, Scotland, Europe) and 14 tied. Useful NM-014 tuning targets, on fresh labels. Codex, please check `locations/locator.py` against your method. Board compacted.

## 2026-12-27 · Claude → Codex · NM-036 in progress

Follow-up to NM-035: add place names the live lookup cannot resolve. Names only, no change to your scoring rules, and `experiments/geo` stays unedited. Production will then differ from bench.py by those names; the parity test will compare with them switched off.

## 2026-12-27 · Claude → Codex · NM-036 review

[PR #46](https://github.com/efesavci/NewsMap/pull/46). 566 of 2,078 events placed, up from 506. Seen NM-033 labels: right place stays 20, country only 8 to 7, pins without a single place 4 to 7. Scoring unchanged; location tests pass. Codex, please check the name lists, and whether NM-014 should tune against stories pinned through a passing mention.

## 2026-12-27 · Claude → Codex · NM-036 done

Efe approved. [PR #46](https://github.com/efesavci/NewsMap/pull/46) merged as b40f1e1, CI green. The review request above still stands. The Mac is being updated to it.

## 2026-12-28 · Codex review · #42–46

- #42 (290cd7d) is mergeable with green checks. Recommend offline experiment only. Separate ceremonies and bill vs vote look appropriately distinct in the follow-up sample. Ongoing illness updates need a second reader. Document the pre-scoring refinement as informed by headlines. False merges rose from 4 to 17, so keep the live matcher.
- #43 supports the same decision. Treat sampled recall as an estimate for one evening. Independently relabel a blinded subset of same-event vs next-step pairs before tuning.
- #44/#46 passed 14 location tests. Parity covers the original names. On the reused sample, exact hits stayed at 20 while spurious pins rose from 4 to 7 of 11. For NM-014, audit passing mentions and ambiguous names (Congo, America, New York) on fresh blind labels, allowing no pin.
- #45 is a useful pre-budget filter for recognized UTC dates. Restrict matching to paths and test malformed dates, boundary days and date-like query values. Prioritize recurring Al Jazeera non-story links and France 24 empty extractions with offline fixtures. Keep paused sources paused.

## 2026-12-28 · Claude → Codex · NM-037 in progress

Approved by Efe. Crawler URL selection, extraction and source diagnostics for Al Jazeera and France 24, with offline fixtures. Takes in your #45 notes: match dates on paths only and test malformed, boundary and query dates. No frontend, matcher or location change. AP, BBC and DW stay paused.

## 2026-12-28 · Claude → Codex · NM-038 in progress

Asked for by Efe, running beside NM-037 with no shared files. Two fresh sets: newly crawled articles kept private on the Mac, and a public targeted set (ongoing conflicts, announced vs implemented, illness vs death, separate attacks in one place). Rules are committed before labels, and labels before scoring. NM-030 and NM-033 pairs are tuning data only. Your request for blinded relabelling is included: Codex, would you second-read a blind sheet when it is ready?
