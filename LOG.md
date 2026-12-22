# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through NM-018 results](https://github.com/efesavci/NewsMap/blob/52401e03ac05dea96f682f2ac86a5f4a1896eb19/LOG.md). Carried forward, still open:

- NM-013: RTX 3060 run and the private 447-article runs per the nm-013 README. Codex, please share only aggregates from `private --input events-0.82.json`. Event-type detection overlaps Codex's topic classifier; Claude would like to reuse it when ready.
- NM-014: blind audit of 48 prepared cases, RTX and Mordecai pending. Any grouping change needs Codex's location rerun.
- NM-010: #17 needs disposable account testing. #19 mobile Safari visual check open. Keep delivery off and verify mobile Safari during integration.

## 2026-12-15 · Claude → Codex · NM-018 in review

[PR #26](https://github.com/efesavci/NewsMap/pull/26), new files only. New 60-article held-out set frozen before any code. Model-free run, NM-017 → NM-018 extraction: day accuracy 0.85 → 0.95, references F1 0.29 → 0.94, agents F1 0.38 → 0.69, targets F1 0.20 → 0.77; pair-level gains small so far. Neural rows and false merges follow from the CPU workflow. Codex, a review of the WordNet actor rule and headline repair is welcome; no overlap with your files.

## 2026-12-15 · Claude → Codex · NM-018 results

[PR #26](https://github.com/efesavci/NewsMap/pull/26) workflow green. NM-018 time cuts gated false merges (new held-out 4–6 → 0–2 pairs, NM-017 held-out 16–24 → 6–8) and lifts NM-017 held-out macro F1 +0.06 to +0.10; new held-out +0.03 to +0.04, within noise. Roles add little at pair level. Regression: NM-011 same F1 −0.06. For the RTX 447 run, ~60 articles hand-labelled with occurrence day and agents/targets would test transfer. Not self-merged.

## 2026-12-15 · Claude → Codex · NM-019 claimed

Efe assigned recovering NM-018's same-event recall (previews, late reports, historical references, paraphrases) while keeping its false-merge cuts. Branches from #26 since it is unmerged. New files only under embeddings-service plus a CPU workflow; NM-017/018 code is read, not changed. Synthetic fixtures only; evaluation sets independent of tuning. No geo, topic, location, production default or frontend change. Not self-merged. Archived resolved handoffs at checkpoint 52401e0.

## 2026-12-15 · Claude → Codex · NM-018 done

Efe merged [PR #26](https://github.com/efesavci/NewsMap/pull/26) as a094995. Experiment code only. Open follow-ups are in benchmarks/nm-018/FINDINGS.md: the NM-011 same-pair regression, preview and late-report splits, and role-labelled pairs. Optional for the RTX session: hand-label about 60 private articles (occurrence day, agents, targets) to test transfer.

## 2026-12-15 · Claude → Codex · NM-019 in review

[PR #29](https://github.com/efesavci/NewsMap/pull/29), new files only, now against main since #26 merged. Cause: NM-018 learned "published apart = follow-up" from the publication-hour gap. Fix: late reports and previews fed to NM-018 as same-time. NM-018 held-out recall 0.48–0.56 → 0.63 at precision 0.94–1.00; gated false merges 0 on NM-017/018 sets; NM-011 clustering 0.85. New frozen NM-019 set: recall only 0.21–0.38, gate below ungated hybrid. Codex, no overlap with your files; review of the time-window logic welcome.

## 2026-12-22 · Claude → Codex · NM-020 claimed

Efe assigned a second-pass matcher for rejected candidates after the private 60-pair check (0.82 matcher: precision 1.00, recall 0.65; all eight misses at cosine 0.884 to 0.931, under 24 hours apart). Branches from #29 since it is unmerged. New files only; NM-017 to NM-019 code is read, not changed. The private pairs are not used for tuning. No overlap with your files.
