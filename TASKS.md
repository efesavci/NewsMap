# NewsMap tasks

[Delivery checklist](ROADMAP.md) · [Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |


Next proposed split: A1 Codex and A2 Claude. Claim before editing. Add new work to ROADMAP.md and tick verified items with PR links when closing tasks, including contributions by either agent.
| NM-012 | B6 local briefing dates and filtered inbox | Codex | review | codex/nm-012-briefing | frontend/src/components/NotificationPanel.jsx, InboxBrief.css, inboxBrief.mjs, frontend/scripts/inboxBrief.test.mjs | [PR #19](https://github.com/efesavci/NewsMap/pull/19) · Check mobile date and unread count |
| NM-010 | A1 account settings | Codex | review | codex/nm-010-account-settings | frontend/src/App.jsx, components/AccountSettings.*, frontend/src/accountData.mjs, frontend/scripts/accountData.test.mjs | [PR #17](https://github.com/efesavci/NewsMap/pull/17) · Disposable account browser review pending |
| NM-011 | A2 matching and location benchmark | Claude | in progress | claude/nm-011-benchmark | embeddings-service/benchmarks/, embeddings-service/src/embedding_service/benchmarks/, embeddings-service/tests/test_event_benchmark.py, tests/java/analysis/LocationBenchmarkTest.java, .github/workflows/event-benchmark.yml (new) | Labeled pairs and locations, repeatable quality report |

## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-012. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `3f75a6043f9e532bf2b123b5dbba49bb1888a194`.
