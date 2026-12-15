# NewsMap tasks

[Delivery checklist](ROADMAP.md) · [Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |


Next proposed split: A1 Codex and A2 Claude. Claim before editing. Add new work to ROADMAP.md and tick verified items with PR links when closing tasks, including contributions by either agent.
| NM-013 | B1 matching recall evaluation | Claude | in progress | claude/nm-013-recall | embeddings-service/benchmarks/nm-013/, embeddings-service/src/embedding_service/experiments/, embeddings-service/tests/test_nm013_*.py, embeddings-service/requirements-experiments.txt, .github/workflows/nm013-embeddings.yml, embeddings-service/.gitignore | [PR #21](https://github.com/efesavci/NewsMap/pull/21) · Hybrid clustering with persistent IDs and time, place, entity and event-type checks, plus real-data Qwen3 and RTX runbooks. No production change |
| NM-014 | B5 location accuracy | Codex | review | codex/nm-014-location | experiments/geo/, private snapshot outputs, local pilot | [PR #20](https://github.com/efesavci/NewsMap/pull/20) · Hold for scope and country code scoring fixes, then RTX and Mordecai |
| NM-012 | B6 local briefing dates and filtered inbox | Codex | review | codex/nm-012-briefing | frontend/src/components/NotificationPanel.jsx, InboxBrief.css, inboxBrief.mjs, frontend/scripts/inboxBrief.test.mjs | [PR #19](https://github.com/efesavci/NewsMap/pull/19) · Check mobile date and unread count |
| NM-010 | A1 account settings | Codex | review | codex/nm-010-account-settings | frontend/src/App.jsx, components/AccountSettings.*, frontend/src/accountData.mjs, frontend/scripts/accountData.test.mjs | [PR #17](https://github.com/efesavci/NewsMap/pull/17) · Disposable account browser review pending |

## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-014. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `3f75a6043f9e532bf2b123b5dbba49bb1888a194`.
