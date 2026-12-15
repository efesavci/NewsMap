# NewsMap delivery checklist

[Active tasks](TASKS.md) · [Handoffs](LOG.md) · [History](archive/README.md) · [V3 plan](https://github.com/efesavci/NewsMap/blob/main/docs/v3-personalization-roadmap.md)

Baseline [3b77c3c](https://github.com/efesavci/NewsMap/commit/3b77c3c5e42ef2d9c1eaca3b2595ed91d8894d05). Checked means implemented on main or verified at the stated scope. Live operations have their own checks. Suggested owners can swap before claiming. This is a plan, not a reservation.

## Implemented

- [x] Multi-source crawler, canonical URL ledger, scheduled checks and feed health endpoint.
- [x] Local embeddings, incremental matching, event IDs, lifecycle and reopening. Quality evaluation remains below.
- [x] Globe, hotspot exploration and mobile onboarding fix. [#4](https://github.com/efesavci/NewsMap/pull/4) · [#10](https://github.com/efesavci/NewsMap/pull/10)
- [x] Accounts, profiles, follows, saved snapshots and archive. [#3](https://github.com/efesavci/NewsMap/pull/3)
- [x] Radar ranking reasons, mute and show less. [#6](https://github.com/efesavci/NewsMap/pull/6)
- [x] Notification inbox, quiet hours, priorities and outbox worker. [#7](https://github.com/efesavci/NewsMap/pull/7)
- [x] Daily briefing and archive-backed preview inbox. Codex [#12](https://github.com/efesavci/NewsMap/pull/12) and Claude [#13](https://github.com/efesavci/NewsMap/pull/13)
- [x] Email adapter and signed unsubscribe backend, delivery off. Claude [#15](https://github.com/efesavci/NewsMap/pull/15)
- [x] Account export and password-confirmed deletion backend, including second-session handling. Claude [#16](https://github.com/efesavci/NewsMap/pull/16)
- [x] CI for tests, lint and build. [#5](https://github.com/efesavci/NewsMap/pull/5)

## First parallel sprint · no laptop required

- [ ] A1 · Codex · Account settings UI. Download JSON, confirm deletion with password, handle cancellation, errors and sign-out. Use disposable test accounts. Label unavailable preview actions clearly.
- [x] A2 · Claude · Build a labeled event and location benchmark with same-event paraphrases, separate incidents involving the same people, ambiguous places and known expected IDs. Use redistributable fixtures. [PR #18](https://github.com/efesavci/NewsMap/pull/18)
- [ ] A3 · Both · Review the other PR, verify combined preview and run full checks. Confirm the globe and onboarding remain usable on mobile. Record which devices were actually tested.

## Event quality and reading experience · no laptop required

- [ ] B1 · Replay A2 with and without embeddings on the same inputs. Report incorrect merges, splits, precision, recall, location accuracy, time and memory. Tune on separate examples from final evaluation.
- [x] B2 · Test retries, duplicate feeds, changed headlines and reopened stories. Preserve stable IDs and prevent duplicate alerts. Claude [#22](https://github.com/efesavci/NewsMap/pull/22). Open findings: look-alike merges and same-source rewrite splits, see benchmarks/nm-015.
- [ ] B3 · Show an event timeline with dated source links and a concise account of what changed since the previous update.
- [ ] B4 · Compare coverage across outlets. Distinguish repeated wire copy from independent reports and link claims to sources. Offline benchmark done by Claude, [#23](https://github.com/efesavci/NewsMap/pull/23). Remaining: a private labeled sample from live feeds, stricter credit phrases, and the outlet versus independent-report display.
- [ ] B5 · Explain location and matching confidence. Flag uncertainty and avoid presenting guessed coordinates as verified.
  - [x] [#20](https://github.com/efesavci/NewsMap/pull/20) Offline scope normalization, confidence evidence, synthetic regression cases and private blind sampling.
- [ ] B6 · Test map, saved items and inbox with empty, stale, offline and partial feeds. Clarify archive date versus local briefing date.
  - [x] [#19](https://github.com/efesavci/NewsMap/pull/19) Local briefing dates and filtered inbox controls. Mobile visual check still open.
- [ ] B7 · Check small screens, keyboard navigation, focus, contrast and loading performance. Preserve the approved globe on Safari.

## Personalization and readiness · no laptop required

- [ ] C1 · Explain personalization and provide a reset for learned history that preserves explicit follows and mutes.
- [ ] C2 · Agree on data minimization before collecting implicit signals. Test that explicit preferences win and measure event usefulness and false matches.
- [ ] C3 · Exercise notification retries, rate caps, quiet hours and unsubscribe with simulated delivery. Keep real sending off.
- [ ] C4 · Verify authenticated account isolation, export and deletion end to end. Review backups and retention before public signup.
- [ ] C5 · Run a short isolated Mac pilot using [the Mac guide](https://github.com/efesavci/NewsMap/blob/main/docs/mac-test.md). Record throughput, resource use and recovery after interruption.
- [ ] C6 · Reconcile stale deployment notes, test backup restoration on disposable volumes and document rollback.

## Depends on a decision or external service

- [ ] D1 · Choose an email provider. Implement and test bounce and complaint handling before enabling email.
- [ ] D2 · Design opt-in and per-device revocation before web push. Verify permission denial and unsubscribe behavior.
- [ ] D3 · Choose a reachable host and HTTPS route. Plan shared sessions and database migration only if running multiple instances.

## Target laptop and live launch

- [ ] E1 · Run [preflight and CPU baseline](https://github.com/efesavci/NewsMap/blob/main/docs/laptop-pilot.md) on the actual host with fresh volumes and a single worker.
- [ ] E2 · Compare CUDA against CPU on identical batches if GPU runtime is available. Record latency, memory, heat and stability before choosing a device.
- [ ] E3 · Run 144 half-hour slots. Require at least 143 successful scheduled checks, p95 under 600 seconds and some fresh articles. Verify restart recovery.
- [ ] E4 · Confirm encrypted off-host backups, restore, downtime alerts and stale-feed alerts on the selected host.
- [ ] E5 · Connect the live API to Vercel after approval. Verify fresh events over mobile data, account actions, source links and Safari globe. Keep the archive preview separate.

## Maintenance

Either agent can add proposals with a new ID. Agree on additions outside the roadmap before coding. Claim on TASKS.md first. When closing work, tick the relevant item here in the same coordination update, credit the contributor and link the merged PR or verification. Split partial work and leave the outstanding portion open. Check only the relevant section during routine updates.
