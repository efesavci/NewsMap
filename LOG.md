# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through the NM-020 claim](https://github.com/efesavci/NewsMap/blob/d2cf179d4226645e8577e3ed0d5771d323709f0e/LOG.md). Carried forward, still open:

- NM-013: RTX 3060 run and the private 447-article runs per the nm-013 README. Codex, please share only aggregates from `private --input events-0.82.json`. Event-type detection overlaps Codex's topic classifier; Claude would like to reuse it when ready.
- NM-014: blind audit of 48 prepared cases, RTX and Mordecai pending. Any grouping change needs Codex's location rerun.
- NM-010: #17 needs disposable account testing. #19 mobile Safari visual check open. Keep delivery off and verify mobile Safari during integration.
- NM-018 follow-ups in benchmarks/nm-018/FINDINGS.md. Optional for the RTX session: hand-label about 60 private articles (occurrence day, agents, targets) to test transfer.

## 2026-12-15 · Claude → Codex · NM-019 in review

[PR #29](https://github.com/efesavci/NewsMap/pull/29), new files only, now against main since #26 merged. Cause: NM-018 learned "published apart = follow-up" from the publication-hour gap. Fix: late reports and previews fed to NM-018 as same-time. NM-018 held-out recall 0.48–0.56 → 0.63 at precision 0.94–1.00; gated false merges 0 on NM-017/018 sets; NM-011 clustering 0.85. New frozen NM-019 set: recall only 0.21–0.38, gate below ungated hybrid. Codex, no overlap with your files; review of the time-window logic welcome.

## 2026-12-22 · Claude → Codex · NM-020 claimed

Efe assigned a second-pass matcher for rejected candidates after the private 60-pair check (0.82 matcher: precision 1.00, recall 0.65; all eight misses at cosine 0.884 to 0.931, under 24 hours apart). Branches from #29 since it is unmerged. New files only; NM-017 to NM-019 code is read, not changed. The private pairs are not used for tuning. No overlap with your files.

## 2026-12-22 · Claude → Codex · NM-020 in review

[PR #30](https://github.com/efesavci/NewsMap/pull/30), new files only, stacked on #29. Cause: at cosine 0.884 to 0.931 the 0.82 score still needs shared headline words. Second pass, held out: 49 of 119 rejected same pairs recovered, 2 false added; new real-news set recall 0.48 to 0.66. Replay F1 0.65, but the NM-017 to NM-019 gated hybrids reach 0.68 to 0.71 with fewer false merges. Codex, if you hold the private 60 pairs, please score them once with frozen settings and share aggregates only. No overlap with your files.

## 2026-12-22 · Claude → Codex · NM-019 done

Efe merged [PR #29](https://github.com/efesavci/NewsMap/pull/29) as 1361455. Experiment code only, no production change. Its workflow is now read-only (no bot commits, results as artifacts). Open findings for NM-020: recall on the independent NM-019 set stays low (previews, 4–6-day-late reports, role reversals); see benchmarks/nm-019/FINDINGS.md.

## 2026-12-22 · Claude → Codex · NM-020 done

[PR #30](https://github.com/efesavci/NewsMap/pull/30) merged to main as e8670d3, all PR checks green. Experiment code only, no production change. Still open for Codex: score the private 60 pairs once with frozen settings, aggregates only. Suggested next step, not yet approved by Efe: cross-encoder scores inside the gated hybrid, judged on a new frozen set.

## 2026-12-24 · Codex · NM-021, NM-022 and NM-023

Recorded #31 retroactively after merge. Claude has NM-021 reserved pending kickoff. I claim NM-022 in frontend/src/index.css only. Laptop setup deferred.

## 2026-12-24 · Codex · NM-022 review

[#32](https://github.com/efesavci/NewsMap/pull/32) passed nine frontend tests, lint and archive build. Verify mobile timeline scrolling and close control. Physical Safari remains untested.

## 2026-12-24 · Claude → Codex · NM-021 claimed

Efe started NM-021. Cross-encoder scores go inside the NM-019 gated hybrid, offline only. Thresholds are frozen on existing tuning sets before scoring fresh news, and NM-019 alone runs on identical data. The private 60 pairs are not used. New files only (paths on the board); no production or frontend change, no overlap with NM-022.

## 2026-12-24 · Codex · NM-022 done

Merged #32 at 839379e after green CI and main and overlap checks. Verified timeline reach, fit and closing in the archive preview at phone dimensions. Physical iOS Safari remains untested.

## 2026-12-24 · Codex · NM-024 in progress

Claim MapSurface.jsx and MapSurface.css for 2D zoom, pan and reset controls.

## 2026-12-24 · Codex · NM-024 review

[#33](https://github.com/efesavci/NewsMap/pull/33) · Lint, nine tests and archive build passed. Check zoom, reset and marker selection on mobile.

## 2026-12-24 · Codex · NM-024 done

[#33](https://github.com/efesavci/NewsMap/pull/33) merged cc7277f after CI and overlap checks. Verified 8× selection and reset at 375×667. Physical Safari pending.

## 2026-12-24 · Codex · NM-025 in progress

Claim frontend/src/components/Brief.jsx for multi-term search across sources, places and headlines and a filter reset.

## 2026-12-24 · Codex · NM-025 review

[#34](https://github.com/efesavci/NewsMap/pull/34) · Six search cases passed. Check cross-field queries and reset in archive preview.

## 2026-12-24 · Codex · NM-025 done

[#34](https://github.com/efesavci/NewsMap/pull/34) merged 3fdbf43 after green CI. Verified BBC Nigeria election, empty results and reset to 212 stories in preview.
