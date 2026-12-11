# Design: Consumer-first CI/CD simplification

## 1. Keep the platform boundary

Use the existing `_cf-worker-v2.yml@v2` and its `verify_tasks`, `test_tasks`, E2E inputs, target/driver and gate outputs. Baseline revision: `4a07d59f6eceacc3f90e7af7cd1ac00db66b969b`. Verify the actual ref and consumer HEAD at implementation start; if v2 has advanced, reconcile the contract rather than downgrading or moving tags.

The common engine owns validation, target-aware setup/build, migration, deployment, smoke, rollback, release mechanics and runner routing. Consumers own triggers, impact detection, commands, stable check names, service coordination and environment policy. A reusable workflow is not a cross-repository scheduler. The shared engine is a fixed dependency for this initiative: no shared executable code, API, routing, implementation tests or release tags may be modified in any phase.

Existing sources: [.github CI workflow](https://github.com/firstsun-dev/.github/blob/4a07d59f6eceacc3f90e7af7cd1ac00db66b969b/.github/workflows/_cf-worker-ci.yml), [stage planner](https://github.com/firstsun-dev/.github/blob/4a07d59f6eceacc3f90e7af7cd1ac00db66b969b/actions/cf-preview/stages.mjs), [CI composite action](https://github.com/firstsun-dev/.github/blob/4a07d59f6eceacc3f90e7af7cd1ac00db66b969b/actions/cf-ci-check/action.yml), [v2 guide](https://github.com/firstsun-dev/.github/blob/4a07d59f6eceacc3f90e7af7cd1ac00db66b969b/docs/cf-worker-v2.md).

## 2. Trigger and gate policy

| Event | Preferred behavior |
| --- | --- |
| Feature branch push | No application CI by default where PR-first validation suffices. Retain only an evidenced pre-PR need; document exceptions and keep Verify cheap. |
| PR opened/synchronize/reopened | Verify + configured Test/E2E against actual merge candidate; trusted delivery only as currently authorized. |
| Fork PR | Credential-free approved GitHub-hosted runner; no deployment, privileged credentials or self-hosted execution. |
| merge_group | Preserve where already enabled; required checks against merge-group SHA; no deployment. |
| main push | Keep affected production Verify, migrations, verified delivery, smoke, release and necessary recovery; not a replacement for pre-merge checks. |
| manual dispatch | Preserve existing exact-ref authorization, targets, app selection and safety gates. |
| PR close | Only applicable lifecycle cleanup; do not accidentally run ordinary CI or deliver. |
| schedule | Preserve existing scoped security/maintenance intent and cadence unless separately approved. |

PR-first consumers restrict push to main (or other proven deployment branches) at the caller, not by changing shared event routing. Do not use a feature-push success as proof of the PR merge SHA or rely on cancelled cross-event runs. Avoid workflow-level path filtering on required-check entrypoints: an unaffected app produces a deliberate green no-op only after successful fail-safe classification. Preserve stable check contexts where possible; if a workflow/job rename changes the check context, inventory rulesets and required checks, plan an approved atomic cutover without missing or misleading green checks, and verify a real PR before retiring the old context. If settings cannot be read, mark the cutover blocked rather than assume no protection exists.

Concurrency may cancel superseded **validation-only** work when safe. Do not add a caller concurrency group that collides with engine locks, cancels active publication/migration/rollback, or discards pending integration/release reconciliation. Do not serialize independent services unless a real resource/dependency requires it.

## 3. Task grouping and resources

The existing task schema is exactly `{id, cmd}`; each Verify/Test matrix job performs checkout, shared setup, environment import and one command. Group cheap compatible tasks in consumer-owned scripts or command chains using the existing interface, e.g. `pnpm lint && pnpm check`. Preserve failure propagation, task diagnostic output, working directory, env, required service setup and every meaningful assertion. Keep resource-heavy or independent tasks separate when measurement justifies parallelism. Do not move expensive checks to Verify merely because they are named unit tests. Do not move a required PR check to a post-release schedule.

Use existing engine runner routing: default Linux Verify/Test are standard; E2E is heavy; custom pools and fork isolation retain their contract. Runner labels do not enforce global concurrency or memory limits. Keep the current fleet; review available label capacity and observed queue/runner pressure before changing matrix width. No host provisioning or new labels are required for this scope. If a demonstrated global routing/capacity problem remains, record it as a deferred follow-up only. Do not modify shared routing or matrix policy, introduce a per-repo scheduler or force all callers to change in this initiative.

Do not share mutable node_modules across isolated jobs or bypass frozen lockfiles. Keep existing environment-specific deployment builds, local E2E builds and artifact/identity boundaries separate. Reuse a validated result only for the same SHA, scope, relevant build environment and trust boundary; the existing empty second call in Blog is not evidence that a target-specific build is redundant.

## 4. Heaven Monorepo

Current entrypoints: [ID](https://github.com/firstsun-dev/heaven-monorepo/blob/main/.github/workflows/heaven-id-cicd.yml), [Checkin](https://github.com/firstsun-dev/heaven-monorepo/blob/main/.github/workflows/heaven-checkin-cicd.yml), [OIDC release](https://github.com/firstsun-dev/heaven-monorepo/blob/main/.github/workflows/oidc-release.yml), [ZAP](https://github.com/firstsun-dev/heaven-monorepo/blob/main/.github/workflows/zap-scan.yml), [NAS deploy](https://github.com/firstsun-dev/heaven-monorepo/blob/main/.github/workflows/deploy-nas.yml).

Preferred topology: one event entrypoint → one affected-app decision → independent explicit reusable v2 calls for ID, Test Client and Checkin → app gates and a deployed-integration readiness gate → OIDC integration → Production Semantic Release and the appropriate post-integration baseline ZAP. Explicit named jobs are preferable to a matrix when individual outputs or required contexts matter. A smaller equivalent refactor is acceptable if it demonstrably eliminates unnecessary fan-out while preserving the existing reconciliation guarantees.

- Compute impact once using correct push/PR/merge-group bases and the existing dependency relationships, shared code, lockfiles, migrations, workflow/config changes and manual app selection. Missing/unusable base must conservatively include potentially affected apps; invalid head/detector failure fails closed.
- Keep per-app local validation and independent deployment/smoke where possible. Checkin must still be able to use the stable public discovery contract. Do not substitute local E2E for deployed cross-service OIDC.
- On main, run OIDC/release only when the appropriate delivery gates and verified deployed identities are satisfied; skipped unaffected services are not new deployments. Preserve the existing reconciliation of newly verified deployments since the last successful OIDC integration, including failed/stale attempts and later commits with no new affected service. Never release on merely published/Access-liveness-only/rolled-back deployments, mismatched identities, or stale results. Test races, rapid successive main pushes, concurrent service completion, partial failure, retry, and exactly-once release semantics; maintain serialization by the relevant resource/target and recheck actual deployed state. Do not equate a same-run DAG with proof of cross-run readiness.
- Preserve explicit manual Native Dev promotion/app selection and its deployed OIDC check; Dev is never a Production release or Production ZAP trigger. Preserve current fixed hosts, issuer/redirect registrations, D1 ownership, verified-smoke and rollback policies. Keep existing weekly full ZAP and manual modes; only successful, real Production integration is eligible for post-deploy baseline ZAP. Prefer direct conditional reusable calls over chained completion events, but do not regress release or security scan failure behavior.
- NAS backup-site delivery remains separate from Worker deployment correctness. Detect ID/Checkin image impact and rebuild only affected images; keep a deployable, complete pair of known-good image identities. Include shared Docker/build inputs, manual recovery, failed or missed previous builds/deployments, and stale-image reconciliation before deciding no work. Never treat the immediately preceding Git commit alone as proof the backup site is up to date. Reuse immutable known-good image references for unaffected apps; no unrelated NAS infrastructure change. Keep manual D1 Backup and Native Dev Provision intact.

## 5. Innovation Apps

Current [affected detector wrapper](https://github.com/firstsun-dev/innovation-apps/blob/main/.github/workflows/_detect-affected.yml), [ANAS MCP caller](https://github.com/firstsun-dev/innovation-apps/blob/main/.github/workflows/anas-mcp.yml) and [Diet Manager caller](https://github.com/firstsun-dev/innovation-apps/blob/main/.github/workflows/diet-manager.yml) illustrate the repeated entrypoint/detection pattern.

Preferred topology: one event entrypoint → one repository-owned affected-app classification → explicit independent calls for ANAS MCP, Diet Manager, Diet Manager MCP, Health MCP, Notification Hub → stable app gates (and optional aggregate summary, not a replacement for required checks unless approved).

Reuse and simplify the existing detector and dependency rules; preserve detector self-tests and release-policy tests once per relevant event. Test shared dependency and lockfile changes, file moves/deletes, missing bases, no-op and multi-app changes. Preserve manual Dev dispatch selection/authorization, per-app secrets and permissions, actual v2 target/driver, migration and release semantics. Keep Diet Manager's current verified-release requirement and Notification Hub's real Worker Queue/Cron-compatible target, dry-run controls and isolated resources. Preserve each existing fork trust boundary; no indiscriminate secrets inheritance into all services. Do not depend on a reusable matrix's last-finishing output to identify individual deployments. Only remove replaced YAML after real gate/dispatch compatibility is demonstrated.

## 6. Blog

Source: [CI/CD](https://github.com/firstsun-dev/blog/blob/main/.github/workflows/cicd.yml), [Remotion](https://github.com/firstsun-dev/blog/blob/main/.github/workflows/remotion.yml), [Tool OG images](https://github.com/firstsun-dev/blog/blob/main/.github/workflows/tool-og-images.yml).

- Prefer main-only push + PR validation; keep merge_group and PR-closed preview lifecycle, content-only classification and verified-deployment marker/reconciliation. Avoid overlap with ongoing test-layer changes; rebase and preserve their latest ownership decisions.
- Group inexpensive Verify commands where measured useful (lint/check/architecture/workflow/contract checks as appropriate); preserve build, UT, integration and the four existing browser variants' meaningful coverage, failure evidence and smoke scopes. No test relocation or blanket deletion as part of this change.
- Existing Preview and PR-to-Dev calls have distinct target policies; the second already specifies empty Verify/Test tasks. Preserve both delivery targets and independent builds/migrations/verified smoke unless the owner separately approves a target-policy change. Do not introduce a generic cross-run validation bypass.
- Preserve OG and Remotion incremental planners, manifest and lock-closure correctness. Narrow expensive work on irrelevant lockfile/config/content changes using verified dependency-impact evidence. A cheap safe planner run is acceptable; do not replace it with an unsafe paths filter that misses transitive changes. Keep scheduled contribution-media refresh, manual recovery and upload verification.
- Keep Production Safari smoke, Lighthouse and SpeedInsights at their current safety/cadence unless a separately justified and approved change preserves the same post-deploy assurance. Do not remove them solely because PR E2E exists.

## 7. Heaven WWW

Source: [CI/CD](https://github.com/firstsun-dev/heaven-www/blob/main/.github/workflows/cicd.yml). Restrict duplicate feature-push checks if not necessary, retain actual PR/manual/main/close semantics, SEO/asset/smoke verification and environment isolation. Group small compatible commands only if beneficial. No new orchestrator for a single-app repository.

## 8. Measurement, rollout and rollback

Capture a fixed observation window (prefer recent 14 days with enough comparable runs; extend/document when sparse) and immutable baseline SHA per repository. Group by event, app, change class, target and revision; separate cancelled/skipped/queued jobs and deployment from validation. Compare representative PR update, main merge, no-op, shared dependency change, manual dispatch and applicable fork/merge-group/PR-close cases. Report workflow count, actual started job count, summed assigned-runner elapsed minutes, wall/queue time and failures. Use runner label data where available; do not equate runner-minutes with CPU/RAM or estimate savings from all-skipped runs. Report measured savings and regressions, not an unsupported percentage.

Each consumer uses one independent PR/session; common spec is the coordination point, not a reason to synchronize merges. Preserve rulesets, deploy locks and release contracts. Revert the consumer PR if checks starve, a deployment gate regresses, or safety is uncertain; retain data/schema state and follow existing deployment rollback/runbooks, never auto-revert D1 schema. Remove only files/scripts directly superseded in that same repo after reference and cutover checks. Leave organization-wide legacy cleanup and scheduled reliability out of scope.

Phase 2 is review and acceptance only. Compare the four consumer outcomes with their baselines, verify required-check and delivery behavior, and confirm this initiative did not modify shared workflows, actions, scripts, engine tests, public interfaces or tags. If a consumer proves a blocker not solvable by existing inputs, record the reproducible case, impact, affected acceptance criteria and deferred follow-up; continue independent consumer work where safe. Do not design, implement, test or publish a shared-engine change under this OpenSpec. Any future shared improvement requires a separate user-approved initiative; a discovered blocker is not authorization to start it.
