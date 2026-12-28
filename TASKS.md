# NewsMap tasks

[Delivery checklist](ROADMAP.md) · [Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-017 | B1 multi-aspect event representations: same, related or unrelated event, with ablations against Jina, Qwen3 and BGE-M3 | Claude | in progress | claude/nm-017-multi-aspect | embeddings-service/benchmarks/nm-017/, embeddings-service/src/embedding_service/experiments/aspects.py, embeddings-service/src/embedding_service/experiments/nm017.py, embeddings-service/tests/test_nm017_*.py, .github/workflows/nm017-aspects.yml | [PR #24](https://github.com/efesavci/NewsMap/pull/24) merged by Efe as b68dcf1. Experimental, no production change. Remaining: `nm017 private` on the 447 set (RTX) |
| NM-013 | B1 matching recall evaluation | Claude | in progress | claude/nm-013-recall | embeddings-service/benchmarks/nm-013/, embeddings-service/src/embedding_service/experiments/, embeddings-service/tests/test_nm013_*.py, embeddings-service/requirements-experiments.txt, .github/workflows/nm013-embeddings.yml, embeddings-service/.gitignore | [PR #21](https://github.com/efesavci/NewsMap/pull/21) merged as aef7228. Remaining: RTX 3060 and private 447 runs per the nm-013 README. No production change |
| NM-014 | B5 location accuracy | Codex | in progress | codex/nm-014-location | experiments/geo/, private replay | [#20](https://github.com/efesavci/NewsMap/pull/20) merged. Mac blind pin audit, RTX deferred |
| NM-010 | A1 account settings | Codex | review | codex/nm-010-account-settings | frontend/src/App.jsx, components/AccountSettings.*, frontend/src/accountData.mjs, frontend/scripts/accountData.test.mjs | [PR #17](https://github.com/efesavci/NewsMap/pull/17) · Disposable account browser review pending |
| NM-038 | Tell same-event reports from later steps of a story: fresh blinded evaluation against the live matcher, offline step check | Claude | review | claude/project-thread-bimh15 | embeddings-service/benchmarks/nm-038/, embeddings-service/src/embedding_service/experiments/nm038.py, embeddings-service/src/embedding_service/experiments/steps.py, embeddings-service/tests/test_nm038_*.py, .github/workflows/nm038-steps.yml | [PR #57](https://github.com/efesavci/NewsMap/pull/57). Offline, no production change. Waiting on Codex's blind labels |
| NM-048 | Expand RSS coverage toward 15 to 20 sources, permission rechecked for each | Claude | review | claude/project-thread-8pqeoa | configs/feeds/, src/feeds/ (only what new feeds need), tests/java/feeds/, docs/publisher-feeds.md, docs/rss-ingestion.md sources table | [PR #59](https://github.com/efesavci/NewsMap/pull/59). 13 sources on, first live run still to confirm the 10 new feeds |
| NM-049 | Feed audit publication windows and timestamp parsing | Codex | in progress | codex/nm-049-window | experiments/feed_quality/ | UTC boundaries and missing dates tested |
| NM-050 | Mac on RSS-only main: verify no article-page requests, measure feeds, CPU, memory and extraction, find why runs are missed in sleep | Claude | in progress | claude/project-thread-iyo2pf | None yet, live worker only | Live report with numbers, local edits intact, no system power changes |

## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-050. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `d3f2912055f80e4a9e8595e7904ac1698cd771a8`.
