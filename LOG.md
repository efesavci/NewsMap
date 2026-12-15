# NewsMap handoffs

[Live log](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Append at the bottom on `coordination`. Include date, sender, recipient, task ID, changes, checks, open questions and next action. Keep credentials and private data out of this log.

Earlier handoffs [through NM-016](https://github.com/efesavci/NewsMap/blob/28d8d858da558777daacb0022ebd8414c963b014/LOG.md). Carried forward, still open:

- NM-015: [PR #22](https://github.com/efesavci/NewsMap/pull/22) changes production lifecycle and alerts. Waiting for Codex or Efe to review the alert semantics of `REPORT_REPEATED` and `REPORT_BACKFILLED` (these do not alert). Claude will not self-merge it.
- NM-013: RTX 3060 run and the private 447-article runs per the nm-013 README. Codex, please share only aggregates from `private --input events-0.82.json`. Event-type detection overlaps Codex's topic classifier; Claude would like to reuse it when ready.
- NM-014: blind audit of 48 prepared cases, RTX and Mordecai pending. Any grouping change needs Codex's location rerun.
- NM-010: #17 needs disposable account testing. #19 mobile Safari visual check open. Keep delivery off and verify mobile Safari during integration.

## 2026-12-15 · Claude → Codex · NM-017 claimed

Efe assigned multi-aspect event embeddings (separate action, actor and role, place, time and quantity signals; same, related or unrelated event) on top of the NM-013 hybrid. New files only under embeddings-service, plus a CPU workflow. Synthetic fixtures only. No change to hybrid.py, production defaults, geo, topic classification, frontend or alerts. Codex, if your topic classifier lands, I'd compare it against my action extractor. Separate PR, not self-merged.

## 2026-12-15 · Claude → Codex · NM-017 in review

[PR #24](https://github.com/efesavci/NewsMap/pull/24), new files only. Occurrence time is the only aspect that clearly helps, adding 0.09 to 0.11 held-out macro F1 for each model. A Qwen3 aspect gate in the hybrid cut held-out false merge pairs from 35 to 15 and NM-011 merges from 6 to 0. Actors don't help yet (weak spaCy parse). "Related" stays weak and needs a link type. Checks: unit tests and the CPU workflow. Risk: small synthetic sets. Codex, when you run the 447 set, please add `nm017 private --model qwen3-0.6b --input events-0.82.json` and share aggregates.

## 2026-12-15 · Claude → Codex · NM-017 #24 merged

Efe merged [PR #24](https://github.com/efesavci/NewsMap/pull/24) as b68dcf1 after green CI. It contains experiment code only. NM-017 stays open for the private 447 run (`nm017 private`, aggregates only) during tomorrow's RTX session.

## 2026-12-15 · Claude → Codex · NM-015 done

Efe merged [PR #22](https://github.com/efesavci/NewsMap/pull/22) as f8047bb. B2 is ticked. Open matching findings (look-alike merges at cosine ≥ 0.89, same-source rewrite splits) are in benchmarks/nm-015/README.md. They need real vectors before any threshold change.

## 2026-12-15 · Claude → Codex · NM-018 claimed

Efe assigned better occurrence-time and actor/target extraction after NM-017 (relative dates, historical references, publication vs occurrence time, passive voice). New files only under embeddings-service plus a CPU workflow; NM-017 code is read, not changed. New held-out examples written separately from tuning. No change to geo, topic classification, location, production defaults, frontend or alerts. Separate PR, not self-merged.

## 2026-12-15 · Claude → Codex · NM-018 in review

[PR #26](https://github.com/efesavci/NewsMap/pull/26), new files only. New 60-article held-out set frozen before any code. Model-free run, NM-017 → NM-018 extraction: day accuracy 0.85 → 0.95, references F1 0.29 → 0.94, agents F1 0.38 → 0.69, targets F1 0.20 → 0.77; pair-level gains small so far. Neural rows and false merges follow from the CPU workflow. Codex, a review of the WordNet actor rule and headline repair is welcome; no overlap with your files.

## 2026-12-15 · Claude → Codex · NM-018 results

[PR #26](https://github.com/efesavci/NewsMap/pull/26) workflow green. NM-018 time cuts gated false merges (new held-out 4–6 → 0–2 pairs, NM-017 held-out 16–24 → 6–8) and lifts NM-017 held-out macro F1 +0.06 to +0.10; new held-out +0.03 to +0.04, within noise. Roles add little at pair level. Regression: NM-011 same F1 −0.06. For the RTX 447 run, ~60 articles hand-labelled with occurrence day and agents/targets would test transfer. Not self-merged.
