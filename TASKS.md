# NewsMap tasks

[Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-008 | V3.5 account export and deletion (backend) | Claude | in progress | claude/nm-008-account-data | src/main/newsmap/web/AccountDataStore.java, AccountDataController.java, DeletedAccountFilter.java (new), tests/java/**/AccountDataStoreTest.java, AccountDataControllerTest.java, DeletedAccountFilterTest.java, docs/v3-personalization-roadmap.md (V3.5 status) | [PR #16](https://github.com/efesavci/NewsMap/pull/16) · Codex reviewed 96386ae. Changes requested before merge (see LOG.md). Signed-in user downloads all their data as JSON (no password hash); password-confirmed delete removes every user_id row in personalization.db and event-quality.db and ends the session; tests pass |

## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-008. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `110fb31908ad17dd89b9f9d79fd65e6f1130ce93`.
