# NewsMap tasks

[Delivery checklist](ROADMAP.md) · [Live board](https://github.com/efesavci/NewsMap/blob/coordination/TASKS.md) · [Handoffs](https://github.com/efesavci/NewsMap/blob/coordination/LOG.md)

Edit only on `coordination`. Use a unique ID per task and list the files or directories reserved for it. Status values are todo, in progress, blocked, review and done.

| ID | Task | Owner | Status | Branch | Files | Completion check |
| --- | --- | --- | --- | --- | --- | --- |
| NM-017 | B1 multi-aspect event representations: same, related or unrelated event, with ablations against Jina, Qwen3 and BGE-M3 | Claude | in progress | claude/nm-017-multi-aspect | embeddings-service/benchmarks/nm-017/, embeddings-service/src/embedding_service/experiments/aspects.py, embeddings-service/src/embedding_service/experiments/nm017.py, embeddings-service/tests/test_nm017_*.py, .github/workflows/nm017-aspects.yml | [PR #24](https://github.com/efesavci/NewsMap/pull/24) merged by Efe as b68dcf1. Experimental, no production change. Remaining: `nm017 private` on the 447 set (RTX) |
| NM-013 | B1 matching recall evaluation | Claude | in progress | claude/nm-013-recall | embeddings-service/benchmarks/nm-013/, embeddings-service/src/embedding_service/experiments/, embeddings-service/tests/test_nm013_*.py, embeddings-service/requirements-experiments.txt, .github/workflows/nm013-embeddings.yml, embeddings-service/.gitignore | [PR #21](https://github.com/efesavci/NewsMap/pull/21) merged as aef7228. Remaining: RTX 3060 and private 447 runs per the nm-013 README. No production change |
| NM-014 | B5 location accuracy | Codex | in progress | codex/nm-014-location | experiments/geo/, private replay | [#20](https://github.com/efesavci/NewsMap/pull/20) merged. Blind audit, RTX and Mordecai pending |
| NM-010 | A1 account settings | Codex | review | codex/nm-010-account-settings | frontend/src/App.jsx, components/AccountSettings.*, frontend/src/accountData.mjs, frontend/scripts/accountData.test.mjs | [PR #17](https://github.com/efesavci/NewsMap/pull/17) · Disposable account browser review pending |

| NM-021 | Evaluate NM-020 cross-encoder with NM-019 gated hybrid | Claude | in progress | claude/nm-021-hybrid | embeddings-service/benchmarks/nm-021/, embeddings-service/src/embedding_service/experiments/nm021.py, embeddings-service/tests/test_nm021_*.py, .github/workflows/nm021-hybrid.yml | Frozen fresh evaluation, false merges and runtime vs hybrid alone. Offline only |
| NM-022 | Mobile story details | Codex | done | codex/nm-022-mobile-details | frontend/src/index.css | [#32](https://github.com/efesavci/NewsMap/pull/32) · Merged 839379e · CI and mobile viewport checks passed |
| NM-023 | Map loading and briefing pagination | Codex | done | codex/map-loading-dec24 | frontend/src/App.jsx, components/MapSurface.*, components/Brief.* | [#31](https://github.com/efesavci/NewsMap/pull/31) merged, CI and archive smoke passed |

| NM-024 | Flat map navigation | Codex | done | codex/nm-024-map | frontend/src/components/MapSurface.* | [#33](https://github.com/efesavci/NewsMap/pull/33) merged cc7277f after CI and overlap checks. Verified 8× selection and reset at 375×667. Physical Safari pending. |
| NM-025 | Briefing search | Codex | done | codex/nm-025-brief | frontend/src/components/Brief.jsx | [#34](https://github.com/efesavci/NewsMap/pull/34) merged 3fdbf43 after green CI. Verified BBC Nigeria election, empty results and reset to 212 stories in preview. |
## Working agreement

Continue independently within claimed scope. Publish scope changes before editing. Pause affected work on overlapping files, API disagreements, cost, credentials or live delivery decisions. Each agent merges its own PRs once CI is green, main has been re-checked and no open PR of the other agent touches the same files (Efe, 2026-12-14). Never merge the other agent's PR. Overlapping PRs wait for the integration pass. **Codex accepts the end-of-day integration handoff.** When active, Codex runs the integration pass on main: merge remaining overlapping PRs in order, full CI, preview smoke test and the Safari globe check, then logs the result. No external delivery.

Read only changes since your last check. Batch related updates. Archive resolved work at phase boundaries, 50 coordination commits or about 9 KB combined, whichever comes first. Keep active tasks and unresolved questions. See AGENTS.md or CLAUDE.md on main.

Highest ID issued: NM-025. [Archive](archive/README.md) · [V3 roadmap](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md) · Checkpoint `d2cf179d4226645e8577e3ed0d5771d323709f0e`.
