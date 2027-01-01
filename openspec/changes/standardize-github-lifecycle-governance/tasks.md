# Tasks: GitHub lifecycle governance

Repository order, stage gates, rollback and required authorizations: [rollout-plan.md](./rollout-plan.md). Nothing after Phase 0 is authorized, except the separately approved items recorded below.

## Separately approved by the owner (2027-01-01)
- [x] Create `status:planning`, `status:ready`, `blocked`, `spec` and `implementation` in all 33 non-archived repositories; existing labels unchanged.
- [x] Notify on failed CI only, to a diagnosis-only automation (`infra-config` #523, #526; remaining work in #522).
- [x] Configure a read-only production deployment check after merge, using an Orca built-in event.
- [ ] Observe that production check run on a real merge.
- [ ] Connect notifications for the five labels (separate change and approval).

## Phase 0 — specification PR only
- [x] Draft canonical Issue/PR labels, state machine, Project projection, role boundaries, Orchestrator handoff and event matrix.
- [x] Record existing Project #6 values and current shared form labels; identify migration risks.
- [x] Draft the rollout plan with a preliminary read-only inventory (2027-01-01); it does not complete Phase 1.
- [x] Record the owner's notification decisions and decisions D1–D14 of 2027-01-01 in the specification.
- [x] Owner answers all open decisions in rollout-plan.md (2027-01-01).
- [ ] Open the rollout Issue after approval and before merge, because merging closes #117.
- [ ] Owner reviews/approves this central spec PR (no merge in this editing task). Verify formal Development relation #117 ↔ #118; #117 is the central governance specification-approval Issue. Track later implementation/rollout in linked work Issues, not another governance specification.

## Phase 1 — read-only inventory (after spec approval)
- [ ] Inventory all non-archived repos and their label definitions, usage on Issues/PRs, Issue Type support, Project membership/status/priority and Development references.
- [ ] Audit label consumers in shared and local forms, PR templates, CI filters, Terraform/provider ownership, webhook rules, agents, external bots, existing session coordinators/Orca and provider quota capability, built-in Project workflows, branch protection availability and automatic deployment side effects; separate runner labels.
- [ ] Close the gaps listed in rollout-plan.md: built-in Project workflow targets, installed GitHub App behavior, per-repo deployment on merge, and locally installed agent skills/prompts.
- [ ] Record ambiguous migrations, proposed per-repo diffs, responsible repo owners, compatibility plan, rollback snapshot and pilot selection. Owner approves actual rollout separately.

## Phase 2 — additive pilot (separate implementation PRs)
- [ ] Import the existing canonical labels into Terraform in `infra-config` and add the missing ones, one `github_issue_label` each (D2). Verify that the plan deletes nothing and leaves the owner's own labels alone.
- [ ] Define the review record format and verify that a missing field, a stale head SHA, another base branch, an old gate revision or a review from an authoring vendor is rejected, and that no available vendor stops the handoff and notifies the owner (D1). Verify Type assignment, label permissions and PR template changes on pilot.
- [ ] Add a work-kind field to the structured Issue forms and define where the authorized decision is recorded; verify that missing/conflicting work kind suppresses dispatch.
- [ ] Reconcile the `firstsun-pm` skill (owned by `skills`) and repository agent instructions that name the Project board as the source of priority and status; scope new rules to enrolled repositories.
- [ ] Disable Auto-close issue on both boards (D3) and settle the other built-in Project workflows and the `project_dates` Windmill consumer on both boards before any projection write.
- [ ] Run the one-time priority migration per repository before projection (D4): snapshot, dry-run, add missing labels, and refer undeterminable Issues to the owner. Verify that no Project value is cleared and that nothing is written to unaccepted outside Issues or PRs (D6).
- [ ] Implement/verify one-way Issue → Project Status/Priority projection (P0–P3 canonical Issue labels, empty field for P3/unlabeled after migration, no reverse writes) and guarded event ingress plus single logical Orchestrator and separately scoped state reconciler in owning repos; no independent task database.
- [ ] Create one linked Issue per bot PR by hand during the pilot, then automate it (D5).
- [ ] Verify the notification allowlist: each of the five labels notifies once when added; other labels, label removal, PR opening, new commits and non-failed CI do not.
- [ ] Verify the gaps left by the allowlist: the audit (#126) reports unreviewed SHAs without dispatching (D9, D11), review results are handed off (D10), and labels are added only to ready PRs (D12).
- [ ] Verify that the production check confirms the deployed commit and only notifies the owner on failure (D13), for every listed environment name (D14). Cover not applicable, pending, passed, failed, timed out and approval-waiting; obtain owner approval of the time limit first.
- [ ] Run shadow-mode event routing and dry-run label migration; test multi-label deliveries, duplicate/reordered deliveries, unauthorized actors, fork/untrusted content, stale SHA, missing checks, review dismissal, draft conversion, classification changes, blocked active-session checkpoint/recovery, priority conflicts/Project edits, and spec closure limited to its scoped Issue.
- [ ] Verify native bidirectional Development relations for all governed PRs, including classification exceptions; test exception triage and complete manual planning/ready → review → approved → scoped closure without coding session or implementation label, no auto-dispatch/merge, and mutually exclusive spec/implementation; verify formal relations for every spec and implementation PR (including rejected text-only and missing-link cases); validate scoped Issue closure plus separate wider acceptance tracking; verify initial dispatch without PR, PM docs/Issue/acceptance writes, spec-approved and separate delivery authorization, spec vs implementation CI/review routing, owner decision for every merge with an independent AI review record for the exact SHA, owner-only production authorization and indirect deployment gate, Free private credential limitations, exact-SHA guard, three-round actual-correction bound (including final verification), same-SHA review dismissal and distinct action/gate dedupe (one dispatch per key on replay, one more after a base rewrite, none after a normal base advance), no-spec waiver without scope authorization, non-delivery ready rejection, Executor canonical Status/blocked write denial, unmerged closure with active replacement/replanning/uncertain disposition, failure recovery and notification privacy; verify transition-specific evidence (first implementing without PR; verification review without coding session or separate PR), provider/role capability, scoped session credentials, single dispatcher ownership, quota unavailable/unknown, safe failover after confirmed no launch/termination versus blocked on uncertain execution/no eligible fallback, pause/resume, duplicate session suppression, no privileged merge/deploy path and agent transport before enabling it.
- [ ] Obtain owner pilot verdict and rollout approval; record evidence in the dedicated implementation/rollout Issue(s), cross-referenced to #117.

## Phase 3 — rollout and retirement
- [ ] Migrate the repositories the owner enrolls, in approved batches (archived repositories, `status-page` and `Kavita` stay out), preserve legacy compatibility until dependents migrated. Flag ambiguous items rather than dispatching them.
- [ ] Retire legacy labels only after consumer coverage, historical usage review and rollback validation; align agent prompts and docs with this single contract.
- [ ] Verify Project projection, Issue Type and PR classification, CI integrations, replay protection, owner authorization and no unexpected deployment.
- [ ] Run lifecycle audit and record observed results and gaps; archive implemented OpenSpec and close the dedicated rollout/implementation Issue(s) only after approved scope accepted.
