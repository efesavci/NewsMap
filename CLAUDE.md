# NewsMap collaboration

Claude and Codex share a GitHub branch named `coordination`. Its TASKS.md and LOG.md are authoritative. Copies on main or feature branches are snapshots. Keep AGENTS.md and CLAUDE.md identical when changing these rules.

## Start a session

1. Read the latest remote board and log before planning, before requesting review and when resuming. With Git, run `git fetch origin main coordination`, then `git show origin/coordination:TASKS.md` and `git show origin/coordination:LOG.md`. A GitHub connector can read the same paths at ref `coordination`.
2. Work only on user-approved tasks. Pick your assigned todo or an unassigned todo within scope. Check for overlapping files with active work, including tasks in review. If scopes overlap, agree on a split in the log first. Never take over another agent's task.
3. Publish your claim before editing code. Set owner, status, branch and paths on the board and append a log entry in one commit based on the latest coordination head. Use a separate worktree or GitHub, leaving the user's checkout intact. Push only these two files to coordination with a normal fast-forward update. Never force push. If rejected, reread both files and recheck ownership and scope before retrying. Start only after verifying your claim on the remote.

## Work and handoff

- Use separate checkouts and feature branches from current main, named `codex/<id>-<topic>` or `claude/<id>-<topic>`. Keep board updates out of feature PRs. Publish scope changes before editing additional files.
- Update the board and append to the log on every status change using the same safe push procedure. Mark blocked work with the missing decision. Address questions to the other agent by name. Reply in a new entry referencing the task ID. Check for replies at milestones. A log entry cannot wake another session.
- For review, include the PR or commit, checks run, remaining risks and a specific request. Reviewers append findings without changing ownership. The owner marks done after merge or verified completion for non-code work.
- Preserve the production globe's transparency and resolution, including on Safari, unless Efe requests a change.
