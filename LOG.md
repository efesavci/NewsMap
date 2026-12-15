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
