# Proposal: Standardize GitHub lifecycle governance

## Status

Proposed, documentation only. Tracking issue: [#117](https://github.com/firstsun-dev/.github/issues/117). This PR requests specification approval, not permission to mutate labels, Projects, agent credentials, pipelines, or deployments.

## Why

One requirement can have multiple specification and implementation PRs, each formally linked to its scoped Issue through GitHub Development relation. A label, Project column, PR review or merged design alone does not prove delivery. The 2026-12-30 issue audit found inconsistent Project status, missing classifications and premature closing references. A single handoff protocol is needed across repositories and AI providers.

## Decisions

- GitHub Issues, mandatory native Development-linked branches/PRs, native review/check/deployment records are the source of truth. Refs/Closes in text are supplemental, never a substitute for a verified Development relation. The Issue's single `status:*` label expresses its current workflow stage; Project is a projection, not a competing state machine. The orthogonal `blocked` label preserves the current stage and pauses automated execution; `priority:P0`–`priority:P3` are the sole canonical priority source, projected one-way to Project after a one-time migration that adds missing labels from Project values.
- Use native Issue Type (Task/Bug/Feature) when available; retain legacy classification labels temporarily where consumers depend on them. PR classification is separate from Issue workflow: OpenSpec PRs use `spec`, ordinary delivery PRs use `implementation`, and explicitly triaged bot/maintenance/documentation exceptions may omit both without gaining automatic merge or agent-dispatch authority. Native PR state, the recorded independent review, required checks and latest commit determine merge readiness.
- Replace `stage:*` and standalone workflow-state aliases. The former firstsun-bot repository is archived; its design is historical, not an active dependency.
- Firstsun PM owns planning, Issue and documentation/spec PR writes, risk assessment and acceptance evidence; the Orchestrator is the single logical dispatch/session coordinator, not a governance authority. Engineering Executor and coding workers implement approved scope and record evidence but never merge or write canonical Issue status; Owner/PM or a narrowly authorized state reconciler alone writes verified canonical status. The owner decides every merge for an exact SHA; PM may execute a low-risk merge only on that recorded decision. Independent review comes from a different AI vendor, assigned by Orchestrator, and is recorded on the PR as a comment, not as a native approval; GitHub does not enforce this. The owner alone authorizes production changes. Dot coordinates/reminds without write authority.
- Route authenticated GitHub events via a vendor-neutral adapter into one Orchestrator (Orca is a candidate; Windmill/GitHub App/Actions may provide the event ingress and reconciliation adapter). Orchestrator validates eligibility, selects an authorized engine, checks quota, manages sessions and bounded retries, and routes evidence/notifications; it never approves, merges, deploys or grants scope. No separate persistent task/status database or mandatory custom MCP; provider/session state is operational metadata, GitHub remains authoritative, and notification transport is not authorization.
- Notify Agents from an allowlist only (owner decision, 2027-01-01): `status:planning`, `status:ready` and `blocked` on Issues, `spec` and `implementation` on PRs, failed CI runs, and a production deployment check after merge. Notification is never authorization; ignored events are covered by re-reading state before dispatch and by a periodic read-only audit.

## Scope and ownership

This repository owns the policy, shared templates and label vocabulary. A later approved implementation must inventory existing label ownership (including Terraform and consumer workflows), reconcile GitHub metadata and configure event ingress, a single logical Orchestrator, scoped execution identities and projection in the owning repositories. No consumer runtime changes, agent sessions, label deletes or rollout in this PR.

## Compatibility and gates

1. Approve this specification PR, formally Development-linked to #117. #117 tracks approval of the governance specification; a separate implementation/rollout Issue, created after approval and before merge, will track later approved work.
2. Read-only audit of all non-archived repos, existing labels/usage, Issue Type support, Projects, templates, workflow filters and external automations; identify exact owners and rollback.
3. Obtain separate rollout authorization, create canonical definitions additively, test a bounded pilot in shadow mode, then migrate only unambiguous items.
4. Enable dispatch after actor authorization, replay/deduplication by action and gate revision, verified delivery work kind and independent scope authorization even for no-spec work, stage-specific gates, stale-SHA, scoped closure/recovery, risk assessment and safety tests pass. GitHub Free private repos lack native branch protection/rulesets; use credential separation, a guarded merge path and audit, explicitly documenting residual enforcement limitations. Do not delete legacy labels until all consumers are migrated and rollback verified.
5. Record acceptance evidence in the implementation/rollout Issue(s) created after approval; close each only when its defined scope is delivered.

The proposed repository order, pilot, entry and acceptance criteria, rollback and required authorizations are in [rollout-plan.md](./rollout-plan.md); that plan does not authorize execution.

Separately from this PR, the owner approved creating the five allowlisted labels in all 33 non-archived repositories and a diagnosis-only failed-CI notification (`infra-config` #522). Neither enrolls a repository or authorizes the rollout.

Archived repositories are excluded. No claim that this proposed contract is already implemented.
