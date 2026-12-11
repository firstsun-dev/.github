# Tasks: Consumer-first CI/CD simplification

> Not started. The specification PR is documentation-only. Do not check off implementation items based on approving or merging this document. Scope: Heaven Monorepo, Innovation Apps, Blog, Heaven WWW. Earlier scheduled reliability and other-repo/legacy-cleanup phases are deferred.

## Phase 0 — Approve scope (main coordination session)

- [ ] Review proposal, design, and normative delta; approve consumer-first rollout and explicit non-goals.
- [ ] Confirm shared v2 baseline/revision and current published compatibility; do not alter workflow/action code or move tags.
- [ ] Confirm default PR-first policy, with documented evidence-based exceptions for pre-PR validation and preserved manual/PR-close/merge-group/deployment behavior.

## Phase 1 — Four independent consumer sessions / PRs (parallel after Phase 0 approval)

For EACH session:
- [ ] Start from current main in an isolated branch/worktree; read local AGENTS/OpenSpec, current workflow/action inputs and active PRs. Record exact base SHA and shared ref. Add a local OpenSpec change or link this approved change according to repository conventions.
- [ ] Inventory actual triggers, dependencies, branch protection/rulesets, required check contexts, runner labels and target policy. If check settings cannot be verified, block any affected context cutover and document the blocker.
- [ ] Capture comparable pre-change runs/jobs/runner-minutes, wall/queue time and failures. Distinguish skipped runs from actual cost; no fabricated estimates.
- [ ] Implement the smallest compatible consumer changes; preserve all meaningful tests, diagnostic evidence, permissions, resource boundaries, deployment/migration/smoke/rollback/release conditions. Do not edit shared engine or other consumer repositories. Record any genuine shared-interface blocker as a deferred follow-up and mark affected acceptance criteria blocked; no shared workaround or implementation in this change.
- [ ] Validate changed workflow syntax and repository-specific policy/negative tests. Exercise applicable PR, main, no-op, shared dependency, manual, fork, merge_group and PR-close cases with real CI evidence or explicit untested/blocked cases. Do not trigger production deployment merely to test; use existing approved processes and safe canaries.
- [ ] Preserve check names or prepare an approved context transition; verify no missing required checks or unexpectedly green skipped/failed jobs. Keep fork PR on approved hosted runners without credentials.
- [ ] Remove only directly superseded files/scripts after reference search and safe cutover; show net diff and before/after topology, counts, cumulative runner time and risk/rollback notes. If a smaller alternative is chosen, explain why.
- [ ] Open one independently reviewable PR for that consumer; report results to main coordination session. No forced synchronized merge or unauthorized ruleset/tag/resource changes.

### Session A — heaven-monorepo

- [ ] Reuse ID/Test Client/Checkin impact detection where it preserves execution parallelism and avoid unnecessary feature push checks; preserve all affected-app gates and manual app selection.
- [ ] Use an explicit deployed-integration DAG and eliminate unnecessary OIDC/ZAP completion fan-out while preserving cross-run reconciliation. Evaluate v2 concurrency on fork PRs and merge groups, and preserve separate app run identities where needed.
- [ ] Test same-revision/verified identity checks, unaffected apps, partial failures, stale runs, rapid concurrent commits, retries, manual Dev, no-op/skip, release deduplication, and failed integration pending for a subsequent eligible run.
- [ ] Preserve weekly/manual ZAP; baseline only after eligible real verified Production integration. Preserve manual D1 backup and Native Dev provision.
- [ ] Optimize NAS backup image build/deploy only after verifying ownership, exclusion across GitHub and GitLab writers, and safe bootstrap and recovery. Defer the optimization and preserve the existing deployment if those prerequisites are unresolved.

### Session B — innovation-apps

- [ ] Reuse the existing lightweight dependency-aware classification across all five applications. Prefer one invocation when it preserves independent execution; keep self-tests and release-policy checks once where applicable.
- [ ] Keep independent application workflow run IDs for validation events where consolidated v2 calls would serialize. Preserve explicit per-app gates/outputs and verify parallel execution with comparable CI job timestamps.
- [ ] Preserve manual Dev dispatch, per-app credentials, target/driver, migration, smoke, rollback and release contracts; include ANAS MCP, Diet Manager, Diet Manager MCP, Health MCP, Notification Hub.
- [ ] Verify shared/lockfile and app-specific changes, file moves/deletes, no-op, missing base, fork and multi-app release behavior; remove superseded callers only after check compatibility is verified.

### Session C — blog

- [ ] Adopt PR-first CI while preserving main delivery, merge queue, PR-close lifecycle and manual promotion.
- [ ] Measure and group compatible Verify tasks using existing schema; preserve test-layer ownership, integration and browser E2E coverage, target-specific env and failure reporting.
- [ ] Verify existing second PR-to-Dev call already avoids repeat Verify/Test/E2E; preserve Preview/Dev independent builds, migration policy and verified deployment marker. No target-policy change without separate approval.
- [ ] Narrow unnecessary Remotion/OG expensive work using existing dependency/lock-closure/incremental planner logic; retain recovery and scheduled media refresh.
- [ ] Preserve existing Production Safari, Lighthouse, SpeedInsights policy unless separately approved with equivalent assurance.

### Session D — heaven-www

- [ ] Remove unnecessary duplicate feature push validation, if present; preserve PR/main/manual/lifecycle behavior, stable checks and isolated delivery.
- [ ] Group compatible cheap checks only with measurable benefit; no new orchestration or shared engine changes.

## Phase 2 — Overall review, efficiency comparison and acceptance (main coordination session; after Phase 1 evidence)

- [ ] Review all four consumer PRs and compare baselines; identify remaining duplicate work, runner pressure and any evidenced interface blocker.
- [ ] Verify this initiative contains no shared executable workflow/action/engine-script or engine-test changes, no interface/routing changes and no release-tag movement. Record improvements achieved with existing interfaces.
- [ ] Record any remaining shared-interface or runner-policy limitation as a deferred follow-up, with evidence and affected acceptance criteria. Do not propose or implement an engine patch, prepare a shared candidate, run an engine-release canary or move a tag as part of this change. Any follow-up initiative requires separate approval.
- [ ] Report untested live delivery scenarios, inaccessible settings or unresolved blockers as open gates; do not claim acceptance without evidence. Record residual risks/rollback and the final pass/blocked verdict for each consumer. No shared-engine implementation, scheduled-job migration or unrelated repository cleanup.
