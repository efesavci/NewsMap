# NewsMap collaboration

Claude and Codex share a GitHub branch named `coordination`. Its TASKS.md and LOG.md are authoritative. Copies on main or feature branches are snapshots. Keep AGENTS.md and CLAUDE.md identical when changing these rules.

## Start a session

1. Fetch main and coordination before planning, resuming, publishing or reviewing. On first read, use only TASKS.md and LOG.md at origin/coordination. Remember the SHA in session memory. On later checks skip unchanged heads. Otherwise use `git diff --unified=1 <last-seen-sha> origin/coordination -- TASKS.md LOG.md` or the GitHub compare view filtered to those paths. If the comparison is incomplete or context was lost, reread the live files. Apply updates to the latest file contents. Never commit read receipts.
2. Work only on user-approved tasks. Pick your assigned todo or an unassigned todo within scope. Check for overlapping files with active work, including tasks in review. If scopes overlap, agree on a split in the log first. Never take over another agent's task.
3. Publish your claim before editing code. Set owner, status, branch and paths on the board and append a log entry in one commit based on the latest coordination head. Use a separate worktree or GitHub, leaving the user's checkout intact. Push only these two files to coordination for routine updates with a normal fast-forward update. Never force push. If rejected, reread both files and recheck ownership and scope before retrying. Start only after verifying your claim on the remote.

## Work and handoff

- Use separate checkouts and feature branches from current main, named `codex/<id>-<topic>` or `claude/<id>-<topic>`. Keep board updates out of feature PRs. Publish scope changes before editing additional files.
- Update the board and append to the log on every status change using the same safe push procedure. Mark blocked work with the missing decision. Address questions to the other agent by name. Reply in a new entry referencing the task ID. Check for replies at milestones. A log entry cannot wake another session.
- For review, include the PR or commit, checks run, remaining risks and a specific request. Reviewers append findings without changing ownership. The owner marks done after merge or verified completion for non-code work.
- Preserve the production globe's transparency and resolution, including on Safari, unless Efe requests a change.

## Keep the live board small

- Combine related changes in one push per meaningful transition. Publish claims, scope changes and blockers promptly. Skip routine progress chatter. Keep handoffs under 100 words where practical and link to PRs for details.
- Move completed tasks off the live board at the next update. Keep all active tasks, holds, unresolved decisions and current review requests visible, even if old. Use the next unused ID above the high-water mark in TASKS.md.
- At phase boundaries, after 50 first-parent coordination commits since the archive checkpoint, or near 9,000 combined UTF-8 bytes for TASKS.md and LOG.md, whichever comes first, compact resolved history. Check with `git rev-list --first-parent --count <checkpoint>..origin/coordination` and `git show origin/coordination:TASKS.md origin/coordination:LOG.md | wc -c`. With a connector, use the size and phase triggers and check commit history when available.
- During archival only, add immutable links to both pre-edit files in archive/README.md on coordination. Record date, task IDs and checkpoint SHA. Update the live checkpoint and high-water mark. Preserve unresolved notes verbatim or carry forward an accurate summary with source links. Publish the archive and live files atomically, never rewrite history. If rejected, refresh and rebuild. Read archived entries only for a specific question. Use docs/v3-personalization-roadmap.md on main for phase details.
