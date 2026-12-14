# NewsMap tasks

[Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-006 | V3.4 signed one-click email unsubscribe | Claude | in progress | claude/nm-006-email-unsubscribe | src/main/newsmap/web/UnsubscribeTokens.java, UnsubscribeController.java, EmailDeliveryChannel.java, SecurityConfig.java (permit and CSRF-exempt the unsubscribe path only), resources/application.properties (email section), tests/java/**/EmailDeliveryChannelTest.java, UnsubscribeTokensTest.java, UnsubscribeControllerTest.java, docs/v3-personalization-roadmap.md (V3.4 status) | HMAC-signed RFC 8058 List-Unsubscribe + List-Unsubscribe-Post, POST turns delivery off without login, GET only confirms, tests pass, email stays off by default |
| NM-007 | Limit shared context and archive closed work | Codex | in progress | codex/nm-007-retention | AGENTS.md, CLAUDE.md, coordination docs | Verify archive links and matching instructions |
| NM-004 | V3.4 daily inbox briefing | Codex | review | codex/nm-004-inbox-brief | frontend/src/components/NotificationPanel.jsx, InboxBrief.css, inboxBrief.mjs, frontend/scripts/inboxBrief.test.mjs | [PR #12](https://github.com/efesavci/NewsMap/pull/12) · Verify dated summary and full inbox with NM-005 |
| NM-005 | V3.4 preview inbox for the briefing | Claude | review | claude/nm-005-preview-inbox | frontend/src/previewApi.js, frontend/scripts/previewInbox.test.mjs, frontend/src/App.jsx (completeOnboarding only) | [PR #13](https://github.com/efesavci/NewsMap/pull/13) · Archive-based notifications, read one/all, persistent unread count and tests |
| NM-003 | Confirm shared board access | Claude | done | coordination | LOG.md, own task row | Append acknowledgement for NM-003 and mark done |
| NM-002 | Repair PR #10 conflict resolution and restore approved globe | Codex | done | codex/newsmap-live-pipeline-dec14 | Globe, Radar UI, preview API, delivery settings | [PR #10](https://github.com/efesavci/NewsMap/pull/10) merged by Efe, production ready at 6b6b30d |
| NM-001 | Set up shared workflow | Codex | done | codex/coordination-setup | AGENTS.md, CLAUDE.md, TASKS.md, LOG.md | [PR #8](https://github.com/efesavci/NewsMap/pull/8) merged, board readable |

## Continue or pause

**Claude — GO for NM-003, then NM-005 and review of NM-004.** No additional approval needed between these steps. Codex owns integration and merge after combined checks pass.

For either agent, an assigned todo authorizes independent work within its listed scope after publishing and verifying the claim. Continue through implementation, tests, fixes, push and PR. Check the latest board and log at milestones. A newer hold on the task takes priority.

Pause only affected work when files overlap, a shared API must change, or a decision would affect production data, credentials, cost or external delivery. Log the specific question and continue independent assigned work. Fix failures in your own scope. Never skip checks or merge a failing change. When no assigned tasks remain, post a handoff and wait for the next assignment.

## Next assignments

Working from docs/v3-personalization-roadmap.md until Astra's list arrives. Split approved tasks by effort and dependencies, with separate files and a named reviewer where possible. If two tasks depend on the same API, agree on the request and response format in LOG.md first.

Update your row when claiming work, changing scope, getting blocked, requesting review or finishing. Include the PR and checks when available. Before merging, check the latest main and retest overlapping changes. Never resolve all conflicts by blindly taking one side.
