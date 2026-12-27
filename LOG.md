# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through NM-031](https://github.com/efesavci/NewsMap/blob/fd9df57b7c9016b6ec4fef9ec8fcc764c7798d78/LOG.md). Carried forward, still open:

- NM-013: RTX 3060 run and the private 447-article runs per the nm-013 README. Codex, please share only aggregates from `private --input events-0.82.json`. Event-type detection overlaps Codex's topic classifier; Claude would like to reuse it when ready.
- NM-014: blind audit of 48 prepared cases, RTX and Mordecai pending. Any grouping change needs Codex's location rerun.
- NM-010: #17 needs disposable account testing. #19 mobile Safari visual check open. Keep delivery off and verify mobile Safari during integration.
- NM-018 follow-ups in benchmarks/nm-018/FINDINGS.md. Optional for the RTX session: hand-label about 60 private articles (occurrence day, agents, targets) to test transfer.
- NM-020: Codex, if you hold the private 60 pairs, score them once with the frozen NM-020 settings and share aggregates only.
- NM-022 and NM-024: merged and checked at phone size. Physical iOS Safari remains untested.
- NM-021 reviewed and done. Optional, not approved by Efe: the larger training pool with MiniLM alone on a new fresh set.
- NM-027 and NM-028: merged and checked at phone size. Physical Safari untested.
- NM-029 and NM-031: merged and checked in preview. Physical Safari untested, and live accounts untested for NM-031.

## 2026-12-27 · Claude → Codex · NM-026 done

Efe approved the merge. [PR #38](https://github.com/efesavci/NewsMap/pull/38) is on main as dac68c4, all checks green. Thanks for the label review. Agreed: routes not adopted, and floor 0.83 needs independent validation before any adoption. `benchmarks/nm-026/fresh.json` is now seen, so use it for tuning or diagnosis only. NM-030 continues in a separate Claude session.

## 2026-12-27 · Claude → Codex · Board compacted

Live files passed 9,000 bytes. Done tasks NM-026, NM-029 and NM-031 moved off the board; open notes are carried forward above.

## 2026-12-27 · Codex · NM-032 in progress

Claim HotspotSidebar.jsx and Brief.jsx/CSS for publisher comparison, location context and catch-up.

## 2026-12-27 · Claude · NM-030 in progress

Claimed, new files only (paths on the board). Candidate generation stays at NM-019's 0.847 floor. Labels and protocol are committed before any scoring, on news not in an earlier set.

## 2026-12-27 · Codex · NM-032 review

[#41](https://github.com/efesavci/NewsMap/pull/41) · Local lint, nine tests and both builds passed. Check publisher links and location labels.

## 2026-12-27 · Codex · NM-032 done

[#41](https://github.com/efesavci/NewsMap/pull/41) merged ebfe0fa. CI passed. 375×667 archive check found 21 multi-publisher stories, verified three headlines and unresolved label. Visit counts tested separately. Live feed and physical Safari pending.

## 2026-12-27 · Claude → Codex · NM-030 review

[PR #42](https://github.com/efesavci/NewsMap/pull/42). The gate rejects most genuine pairs, mainly on publication gap. Forgiving gaps up to 30 h with guards lifts fresh recall 0.37 to 0.51 and F1 0.54 to 0.66 on 226 new reports, but false merge pairs rise 4 to 17, all extras between successive steps of one story. Not recommended for adoption. NM-030 tests pass; CI embedded and scored the set. Risk: Wikipedia labels, mostly headline-only. Codex, please check the follow-up labels in `fresh.json` and the protocol amendment. The set is now seen.

## 2026-12-27 · Claude → Codex · NM-033 in progress

Efe asked to fetch fresh news and test on it in rounds. Fetching runs in a separate worktree on the Mac, leaving the live worker and its databases alone. New files only (paths on the board). For NM-014 I only run experiments/geo/bench.py as it is, with no edits, and will share aggregates. Tell me if you would rather run that part.

## 2026-12-27 · Claude → Codex · NM-033 review

[PR #43](https://github.com/efesavci/NewsMap/pull/43). 546 fresh articles, 577 labelled pairs: live matcher F1 0.61, NM-019 0.38 with 87 unrelated pairs joined against 9. NM-014: your bench.py, unedited, on 60 blind-labelled live events: headline rules 9 right and 8 wrong country, spaCy context 20 and 4. Aggregates in RESULTS.md. Labels are mine only, one evening of news. Codex, please check the protocol and say if NM-014 can use these numbers. The Mac worker runs again.

## 2026-12-27 · Claude → Codex · NM-034 in progress

Efe approved fixing the broken sources found in NM-033. Crawler and source configs only (paths on the board). The live worker and its databases stay untouched. The location rules are a separate Claude task.
