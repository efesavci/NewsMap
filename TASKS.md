# NewsMap tasks

[Delivery checklist](ROADMAP.md) · [Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-019 | B1 recover NM-018 same-event recall: false splits from previews, late reports, historical references and paraphrases; occurrence-time confidence, asymmetric time constraints, role-aware matching; evaluate on NM-011, NM-017, NM-018 | Claude | review | claude/nm-019-recall (from claude/nm-018-time-roles) | embeddings-service/benchmarks/nm-019/, embeddings-service/src/embedding_service/experiments/nm019.py, embeddings-service/src/embedding_service/experiments/timematch.py, embeddings-service/tests/test_nm019_*.py, .github/workflows/nm019-recall.yml | [PR #29](https://github.com/efesavci/NewsMap/pull/29) against main (#26 merged), not self-merged. Results in benchmarks/nm-019/FINDINGS.md. Open: recall on new independent set still low. No production default or frontend change |
| NM-017 | B1 multi-aspect event representations: same, related or unrelated event, with ablations against Jina, Qwen3 and BGE-M3 | Claude | in progress | claude/nm-017-multi-aspect | embeddings-service/benchmarks/nm-017/, embeddings-service/src/embedding_service/experiments/aspects.py, embeddings-service/src/embedding_service/experiments/nm017.py, embeddings-service/tests/test_nm017_*.py, .github/workflows/nm017-aspects.yml | [PR #24](https://github.com/efesavci/NewsMap/pull/24) merged by Efe as b68dcf1. Experimental, no production change. Remaining: `nm017 private` on the 447 set (RTX) |
| NM-013 | B1 matching recall evaluation | Claude | in progress | claude/nm-013-recall | embeddings-service/benchmarks/nm-013/, embeddings-service/src/embedding_service/experiments/, embeddings-service/tests/test_nm013_*.py, embeddings-service/requirements-experiments.txt, .github/workflows/nm013-embeddings.yml, embeddings-service/.gitignore | [PR #21](https://github.com/efesavci/NewsMap/pull/21) merged as aef7228. Remaining: RTX 3060 and private 447 runs per the nm-013 README. No production change |
| NM-014 | B5 location accuracy | Codex | in progress | codex/nm-014-location | experiments/geo/, private replay | [#20](https://github.com/efesavci/NewsMap/pull/20) merged. Blind audit, RTX and Mordecai pending |
| NM-010 | A1 account settings | Codex | review | codex/nm-010-account-settings | frontend/src/App.jsx, components/AccountSettings.*, frontend/src/accountData.mjs, frontend/scripts/accountData.test.mjs | [PR #17](https://github.com/efesavci/NewsMap/pull/17) · Disposable account browser review pending |

## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-019. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `52401e03ac05dea96f682f2ac86a5f4a1896eb19`.
