# Proposal: Simplify consumer CI/CD pipelines without redesigning the shared engine

**Status: Proposed — specification-only, 2026-12-11.** This change authorizes review of the plan, not implementation, deployment, tag movement, or changes to repository settings.

## Why

The organization already has a working stage-based Cloudflare Worker v2 engine. Several consumers still create redundant event runs, small validation jobs, duplicated monorepo detectors, and cross-workflow coordination. The goal is to remove unnecessary orchestration and runner work, not to replace v2 or weaken validation.

Observed baseline on 2026-12-11:

- `.github/main` and `@v2` resolve to `4a07d59f6eceacc3f90e7af7cd1ac00db66b969b`. The engine accepts caller-owned `verify_tasks` / `test_tasks`, has a separate E2E stage, a fail-closed gate, and existing `ci-standard` / `ci-heavy` routing. A separate setup per task is intentional in the current implementation; grouping commands can reduce it without an engine change.
- Heaven: 20 of the sampled latest 30 runs were workflow_run events; [OIDC](https://github.com/firstsun-dev/heaven-monorepo/actions/runs/48704447591) and [ZAP](https://github.com/firstsun-dev/heaven-monorepo/actions/runs/48704454923) samples were entirely skipped. These are run-list noise, not evidence of runner-minutes spent. The two app workflows each detect impact; the NAS backup-site workflow triggers on every main push.
- Innovation Apps: five service entrypoints call the affected detector separately. [ANAS feature push](https://github.com/firstsun-dev/innovation-apps/actions/runs/47312164012) and [PR](https://github.com/firstsun-dev/innovation-apps/actions/runs/47312170739) each executed the same five Verify categories and consumed approximately 3.6 cumulative assigned-runner minutes. PR merge-candidate validation is still necessary; avoid the redundant feature-push trigger rather than pretending the two revisions are equivalent.
- Blog: a [feature push](https://github.com/firstsun-dev/blog/actions/runs/48700842114) executed 10 of 22 jobs (~7.1 runner-minutes), and its [PR](https://github.com/firstsun-dev/blog/actions/runs/48700844726) executed 25 of 40 jobs (~25 runner-minutes). Its second PR-to-Dev call already has empty Verify/Test task lists and no E2E command. Do not invent a second CI execution or remove required target-specific builds.
- Heaven WWW uses the same v2 entrypoint; check trigger overlap before making a small consumer-only adjustment.

These are point-in-time samples, not a representative organization-wide cost baseline. Runner-minutes here sum individual assigned jobs' elapsed execution time, not workflow wall time, CPU time, queue time, or billed minutes.

## Scope and ownership

| Repository | Scope |
| --- | --- |
| `firstsun-dev/.github` | Own this coordination contract and review. Existing v2 interface and implementation are unchanged throughout this change; documentation and review only. |
| `firstsun-dev/heaven-monorepo` | Share affected-app classification where feasible; simplify ID / Test Client / Checkin orchestration and OIDC/ZAP triggering; scope NAS image builds safely. |
| `firstsun-dev/innovation-apps` | Share classification logic and avoid redundant setup where parallel validation permits and preserve all five services' delivery contracts. |
| `firstsun-dev/blog` | Avoid redundant feature CI; group compatible short checks; narrow ancillary workflow work using dependency/content impact; preserve verified Preview and Dev delivery. |
| `firstsun-dev/heaven-www` | Adopt lean trigger policy and compatible task grouping, only when meaningful. |

This is a consumer-only implementation refactor. Keep the existing v2 entrypoint, implementation and published contract unchanged throughout all phases. No changes to shared workflows, composite actions, engine scripts, task schema, runner routing, shared implementation tests or release tags are in scope, even if a limitation is discovered. Application-specific orchestration stays with its owner.

One detector invocation is an efficiency objective. A consumer may keep independent application workflow runs when separate run IDs preserve parallel validation, correctness, or delivery boundaries. Callers may repeat the same lightweight classifier in this case. Retiring workflow files does not justify a material regression in PR feedback latency without explicit acceptance.

## Non-goals

- The earlier roadmap's scheduled-job reliability phase (news-getter, my-apple-health, heaven-video-summary, books-mgmt), and remaining-repository migration/organization-wide legacy cleanup are explicitly deferred.
- No changes to other consumer repos, infra-config, runner count/cgroups/host provisioning, Windmill migration, or scheduled data processing. Existing scheduled/manual security scans, manual provisioning and backups in the scoped repositories remain supported.
- No new tests unrelated to this refactor; retain existing assertions and add focused regression tests for changed policy where necessary.
- No reduction of merge checks, production verification, environment isolation, required E2E coverage, deployment/migration safety, or diagnostic evidence merely to reduce run counts.
- No automatic deployment, live destructive operation, DNS/Access or resource changes, or unapproved ruleset edits. Normal PR CI and existing approved deployment policy must not be bypassed.

## Rollout and gates

1. **Phase 0 (this PR):** record the proposal, design, tasks and normative delta; freeze the scope. No workflow/action changes.
2. **Phase 1 (after spec approval):** four independent repository implementation sessions/PRs may run in parallel against the existing tested v2 contract. Each session records its own baseline, dependency impact, required-check inventory and validation evidence. No session edits shared engine code or waits for an unnecessary engine redesign. If it discovers a genuine interface blocker, record it with a minimal reproducible case as a deferred follow-up and proceed with unrelated work. Mark any affected acceptance criteria blocked; do not implement a workaround that weakens safety or expand this change.
3. **Phase 2 — Review and acceptance only:** review the four outcomes, compare measured efficiency and correctness, verify that shared executable code and release tags were not changed by this initiative, and record any residual limitations as deferred follow-up items. No shared-engine implementation, candidate revision, canary rollout or tag release is part of this phase. A future engine improvement requires its own independently approved initiative outside this OpenSpec; do not start it automatically.

Each repository PR must independently pass required checks, show preserved behavior and report before/after run and job counts plus cumulative runner-minutes and wall/queue time where available. The earlier 25–40% reduction idea is an aspiration, not a measured result or an acceptance threshold; use like-for-like measurements and explain deviations.

## Relationship to existing OpenSpec

The current executable v2 contract takes precedence over historical proposals. See [project conventions](../../project.md), [current Cloudflare delivery capability](../../specs/cloudflare-worker-delivery/spec.md), [stage/Dev simplification](../simplify-cf-ci-stages-and-dev-delivery/proposal.md), and [target unification](../unify-cf-worker-v2-delivery-targets/proposal.md). This new change deliberately supersedes **only the rollout sequencing and trigger simplification decisions for this scoped optimization**: no shared-engine-first gate is needed because this is not a v2 redesign. It does not reopen delivery-target policy or silently supersede older safety requirements. In particular, do not remove the current PR-to-Dev behavior based on a historical manual-Dev-only proposal.
