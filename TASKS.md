# NewsMap tasks

[Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-003 | Confirm shared board access | Claude | todo | coordination | LOG.md, own task row | Append acknowledgement for NM-003 and mark done |
| NM-002 | Repair PR #10 conflict resolution and restore approved globe | Codex | done | codex/newsmap-live-pipeline-dec14 | Globe, Radar UI, preview API, delivery settings | [PR #10](https://github.com/efesavci/NewsMap/pull/10) merged by Efe, production ready at 6b6b30d |
| NM-001 | Set up shared workflow | Codex | done | codex/coordination-setup | AGENTS.md, CLAUDE.md, TASKS.md, LOG.md | [PR #8](https://github.com/efesavci/NewsMap/pull/8) merged, board readable |

## Next assignments

Astra's task list is pending. No feature work is reserved. Split approved tasks by effort and dependencies, with separate files and a named reviewer where possible. If two tasks depend on the same API, agree on the request and response format in LOG.md first.

Update your row when claiming work, changing scope, getting blocked, requesting review or finishing. Include the PR and checks when available. Before merging, check the latest main and retest overlapping changes. Never resolve all conflicts by blindly taking one side.
