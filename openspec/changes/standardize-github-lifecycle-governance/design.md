# Design: GitHub lifecycle governance

## Authority and invariants

**Applicability.** These rules bind a repository only after the owner records its enrollment in a pilot or rollout batch (see [rollout-plan.md](./rollout-plan.md)). A *managed Issue* is an open Issue and a *governed PR* is an open PR in an enrolled repository, except outside contributions that have not been accepted. Elsewhere only read-only inventory and separately owner-approved read-only notification or diagnosis are allowed. Creating a label definition does not enroll a repository. `status-page` and `Kavita` are excluded (owner decision D7, 2027-01-01).

In an enrolled public repository, Issues and PRs from outside contributors are exempt until Owner or PM accepts them for work; they become managed or governed on acceptance (D6, 2027-01-01). Before acceptance, nothing is written to an exempt item: no label, Issue Type, work kind, Development relation or Project change, including during backfill and migration. Exempt items are never dispatched, and an outside PR cannot merge before acceptance.

An issue is the work item; every governed PR SHALL have a formal native GitHub Development relation to its scoped Issue. Text references are supplemental, not an alternative. A broader work item may track several independently mergeable child Issues. On every managed open Issue exactly one status label is desired. During migration an unlabeled or conflicting issue is unclassified: report, do not dispatch. Native Issue closed state/reason is terminal; closed issues need no status label. A reopened issue starts in backlog unless an authorized reconciliation proves a later stage. A Project entry is optional and never an authorization source. No status labels on PRs.

### Canonical label dictionary

| Label | Applies to | Color (hex) | Semantics |
| --- | --- | --- | --- |
| status:backlog | Issue | 6e7781 | Not selected for work |
| status:planning | Issue | 1d76db | Requirement / design being prepared |
| status:spec-review | Issue | 8250df | Spec ready for independent review and approval |
| status:spec-approved | Issue | 0e8a16 | Independently reviewed spec approved for its exact SHA; awaiting authorized merge |
| status:ready | Issue | 0e8a16 | Authorized delivery scope ready for coding dispatch |
| status:implementing | Issue | 1d76db | Authorized implementation / fixes |
| status:review | Issue | fbca04 | Review, CI or acceptance pending |
| status:approved | Issue | 0e8a16 | Implementation accepted for explicitly authorized merge; not deployment approval |
| blocked | Issue | b60205 | Orthogonal impediment; preserve lifecycle status; reason and resolution criteria required |
| priority:P0 | Issue | b60205 | Urgent security / outage / critical blocker |
| priority:P1 | Issue | d93f0b | High |
| priority:P2 | Issue | fbca04 | Normal |
| priority:P3 | Issue | 6e7781 | Low |
| spec | PR | 8250df | Normative design/requirements only |
| implementation | PR | 1d76db | Delivery or implementation change |
| documentation | Issue/PR | 0075ca | Documentation work |
| dependencies | Issue/PR | 0366d6 | Dependency maintenance (including existing bots) |
| breaking-change | Issue/PR | b60205 | Compatibility/migration risk |
| security | Issue/PR | b60205 | Security relevance, not permission to inspect secrets |
| area:ci / area:infra / area:ui / area:seo | Issue/PR | c5def5 | Optional technical scope; multiple allowed |
| good first issue / help wanted | Issue | 7057ff / 008672 | Optional community contribution markers |

Labels outside this dictionary (for example `github-actions`, `javascript`, `released`, `known-issue`) stay repository-local, carry no lifecycle meaning and are not changed by this contract.

Use exactly zero or one of priority:P0–P3; absence means untriaged, not P3. Issue priority labels are the sole canonical priority source; Project Priority is a read-only projection written only from verified Issue labels. `security` is canonical (migrate `area:security` if applicable); technical labels are orthogonal and optional. OpenSpec/normative specification PRs MUST use spec; ordinary implementation/delivery PRs MUST use implementation. They are mutually exclusive. Bot, routine maintenance and non-normative documentation PRs may omit both after explicit authorized triage records the exception and reason in GitHub. Documentation/dependencies/security/breaking-change may coexist. An exception is classification-only: it never waives the Development relation, applicable review/checks or the owner's merge decision, and does not dispatch the spec/implementation agent flow or receive automatic merge. Unclassified or conflicting non-exempt PRs are flagged and blocked from governed handoffs until triaged. PRs have no Issue Type; `bug`/`enhancement` may remain for existing PR classification or compatibility, but are not workflow triggers. New Issue Type assignments map bug -> Bug, enhancement/feature -> Feature, task/quick task -> Task; enhancement is a refinement of existing capability, not a separate type. Never infer from title alone where ambiguous.

### Lifecycle transition table

The status vocabulary is shared, but specification, implementation and verification Issues are distinct scoped work items where a PR merge will close its linked Issue. Only an open Issue transitions. Every state change requires an authorized actor and verified evidence; Project is derived. PM determines whether OpenSpec is required during planning; no-spec work requires a documented owner-approved waiver or an explicitly delegated bounded low-risk waiver. Waiver exempts only the specification requirement, never grants implementation authorization. The work kind (specification, delivery, verification, or non-dispatch tracking) must be explicitly recorded in the structured Issue body and confirmed by an authorized Owner/PM decision; verify actor and scope from trusted audit/decision evidence, never infer kind from title, status or arbitrary text. Missing/conflicting kind suppresses dispatch. Only delivery Issues may enter status:ready or trigger coding. After selection from backlog, verification Issues use planning → review → closed. Tracking Issues use only backlog and planning until closure. A spec merge is a cross-Issue handoff, never a transition of the closed spec Issue.

| From | To | Evidence / initiator | Handoff |
| --- | --- | --- | --- |
| Creation / reopen | backlog | Authorized triage; native state open; invalidate old approvals on reopen | PM notified as needed |
| backlog | planning | Owner selects scope or delegates bounded triage | PM plans, writes Issue and determines spec requirement |
| planning (spec Issue) | spec-review | PM opens docs-only spec PR from linked Development branch; formal PR relation, ready for review and criteria complete | Independent reviewer; PM coordinates |
| spec-review | planning | Changes requested / abandoned unmerged spec | PM revises docs; no coding dispatch |
| spec-review | spec-approved | Independent review and applicable checks pass; owner approves the exact SHA | Merge on the owner's recorded decision for that SHA |
| spec-approved | spec-review / planning | New SHA, changed scope/base, stale/revoked approval, draft or failed gate | Invalidate approval; re-review or revise |
| spec-approved (spec Issue) | closed (completed) | Authorized spec PR merged to default branch; verify native closure | Reconcile separately linked delivery Issue; no automatic closure of broader work |
| backlog / planning (ordinary delivery Issue) | ready | (Approved merged spec OR documented authorized no-spec waiver) AND independently authorized implementation scope AND no blocker | Executor eligibility |
| ready (ordinary delivery Issue only) | implementing | Authorized dispatch and verified linked Development branch / active session | Coding worker implements; PR need not exist yet |
| implementing | review | Implementation PR non-draft, native Development relation verified, review/check evidence tied to current SHA | Independent reviewer; PM records pre-merge acceptance |
| review (ordinary implementation) | implementing | Changes requested, actionable CI failure or failed pre-merge acceptance | Executor corrects within approved scope/budget |
| planning / ready (authorized classification-exception delivery Issue only) | review | PM manually verifies recorded exception, authorized delivery scope, approved merged spec or authorized waiver, no blocker, non-draft PR, native Development relation and current SHA; no implementation label or coding session required | PM manually coordinates applicable review/checks/acceptance; no automated spec/implementation dispatch |
| review / approved (exception delivery Issue) | review / planning / same stage + blocked | Changes, stale or withdrawn approval, actionable failure or uncertain disposition; PM manually reconciles evidence, revokes invalid approval and records blocker if needed | No automated coding dispatch; all approval/merge gates retained |
| review (ordinary or exception delivery Issue) | approved | Independent review, required checks, pre-merge acceptance and risk decision satisfied; owner approves the exact SHA | Merge on the owner's recorded decision for that SHA |
| approved (ordinary delivery Issue) | review / implementing | New SHA, changed scope/base, stale/revoked approval, draft or failed gate | Re-review / correct |
| implementing / review / approved (ordinary delivery Issue) | implementing / planning / same stage + blocked | PR closed without merge: revoke prior PR approval and merge eligibility; return to implementing only when an authorized active replacement exists, to planning if replanning is needed, otherwise preserve stage with blocked pending authorized decision | No coding dispatch from closure alone |
| review / approved (exception delivery Issue) | planning / same stage + blocked | Exception PR closed without merge: revoke prior approval; PM manually replans or records unresolved blocker; no coding session or automatic dispatch | No completion from closure alone |
| approved (ordinary or exception delivery Issue) | closed (completed) | Authorized implementation or explicitly approved exception PR merged, scoped pre-merge criteria met; verify native closure | Keep outstanding rollout/verification work on separate Issue created before merge |
| planning (verification Issue) | review | Authorized operational verification is pending; linked delivery evidence available | PM evaluates post-merge evidence, no deployment authorization implied |
| review (verification Issue) | closed (completed) | Required post-merge acceptance/deployment evidence recorded; PM or owner confirms scoped acceptance and authorized closure | Notify; incomplete criteria remain open |
| backlog / planning (tracking Issue) | closed (completed) | Owner or PM records that all tracked child scope is resolved | No dispatch at any stage |
| Any open stage | Same stage + blocked | Unsafe action, missing authority, conflicting evidence, quota/attempt limit, dependency or unavailable integration | Preserve status; record reason, resolution criteria and required decision |
| Any stage + blocked | Same or independently verified valid stage, remove blocked | Authorized resolution; fresh evidence and approval revalidated | No dispatch/merge on removal alone |
| Any open | closed (duplicate / not planned) | Owner or explicitly delegated PM decision; preserve remaining scope if duplicate | No dispatch |

The blocked label is orthogonal. Suppress automatic dispatch, correction, review handoff and merge while blocked; allow read-only investigation, notifications and authorized resolution. For an active coding session, request a safe checkpoint/pause, prevent new mutations/merge/deploy, record uncertain or noninterruptible work and escalate instead of assuming cancellation; resume only after revalidation. Status labels are derived handoffs, not authority tokens. Spec approval/merge never alone authorizes implementation, production changes or final acceptance. Pre-merge acceptance covers deliverable scope; deployment/operational acceptance that can occur only after merge belongs to a separate open verification/rollout Issue. Do not require post-merge evidence before merge; require the outstanding scope and authorization plan before merge.

### Mandatory native Development relation

Every specification, implementation, documentation or other governed PR MUST be formally linked to an Issue through GitHub Development relation. Create the Issue before the branch; prefer gh issue develop for the branch. After opening the PR, verify the native bidirectional association on Issue and PR (GitHub Development UI or GraphQL closedByPullRequestsReferences / closingIssuesReferences). The gate is the relation GitHub reports, however it was created: a closing keyword in the PR description satisfies it only when GitHub reports the resulting relation. Refs text, an issue number in a branch name, or a timeline cross-reference does not. GitHub ignores closing keywords when the PR base is not the default branch, and the PR sidebar links only same-repository Issues (the Issue sidebar can link across repositories), so verify stacked and cross-repository PRs explicitly and again after retargeting ([GitHub documentation](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)). An Issue may have multiple formally linked PRs only when scope and native closure timing are compatible; verify every Issue that the PR would close. If permissions or tooling cannot establish the formal relation, block PR review/merge handoff and report the problem. Creating the initial linked branch or PR to establish the relation is allowed within authorized scope; re-verify every linked Issue before merge, including any Issue that GitHub would close. Never silently detach the relation to avoid automatic closure. Bot PRs are not exempt: during the pilot PM creates one scoped Issue per bot PR by hand, and creation is automated afterwards (D5, 2027-01-01).

GitHub can close an Issue when a linked PR merges to the default branch, even when the text says Refs. Design Issue scope around that native behavior: spec PRs link a scoped specification Issue; implementation PRs link their own delivery Issue; any wider epic, remaining rollout or post-merge verification has a separate open Issue (native parent/sub-issue where available, plus explicit cross-references). For multiple independently mergeable PRs, split into scoped delivery Issues when necessary so an early merge cannot close unfinished work. Keep the formal Development relation on each PR. If a scope mismatch is found, block merge until the owner confirms the scope and linked Issue structure; never unlink and fall back to text only. Use qualified references for cross-repo context, but still require a supported formal relation to at least one scoped Issue.

### Project projection

Observed on 2027-01-01 on both Project #6 (default) and Project #9 (`heaven-monorepo`, `heaven-www`): Status Backlog / Ready / In progress / In review / Done, Priority P0 / P1 / P2. Reuse them; no new column required. The mapping below applies to both boards.

Two existing automations conflict with or react to projection and must be settled first:

- Six built-in workflows are enabled on each board, including **Auto-close issue**, which closes an Issue when its Project Status becomes Done. That is a Project → Issue write and contradicts one-way projection. The owner decided to disable it (D3, 2027-01-01); it has not been disabled yet. Workflow targets are not exposed by the API and need a check in the UI.
- `infra-config` `windmill/f/infra/github/project_dates.py` reacts to Status edits: Ready / In progress sets Start date; Done sets End date and effort. Projecting `status:planning` to In progress, or backfilling many items, would therefore write dates.

| Issue | Project Status |
| --- | --- |
| status:backlog | Backlog |
| status:planning, status:implementing | In progress |
| status:spec-review, status:spec-approved, status:review, status:approved | In review |
| status:ready | Ready |
| closed | Done (native state reason distinguishes completed/duplicate/not planned) |

Labels are canonical for workflow, native Issue state wins for closed/reopened. A blocked Issue retains the Project Status derived from its status:* label; show blocked independently in views/filters, never change the Status column just because it is blocked. One-way sync only, Issue → Project; inventory and disable or reconcile competing built-in Project workflows before enabling the projector; Project edits never write back to Issue labels (the one-time priority migration is not a sync) or dispatch; reconcile mismatches and report permissions failures.

Issue priority labels are the only write authority for priority. Authorized triage changes the Issue label; the projector reads the latest canonical label and writes the Project Priority field, never the reverse. The one-time priority migration below is the only exception and ends before projection starts. Both boards currently support P0/P1/P2: map matching P0–P2, after migration, leave the field empty for an Issue without a priority label and for P3 until a separately approved P3 field option exists (P3 remains canonical on the Issue). If projection is disabled or access is unavailable, report drift/gaps; multiple priority labels are ambiguous and require triage, not a guess. No Project membership is also valid; do not auto-add every repo before opt-in.

## Roles, permissions and approval

| Role | Responsibility | GitHub/runtime boundary |
| --- | --- | --- |
| Owner | Decide scope/priority, approve spec and exact-SHA merges, production actions, exceptional closure | May merge; authenticated decisions recorded in GitHub; revocable |
| Firstsun PM | Plan, decide spec need, create/update Issues, write docs-only spec PRs, evaluate risk, review independently only where it qualifies as an independent reviewer, write acceptance evidence/status; request authorized handoffs via Orchestrator | Scoped GitHub writes for docs and governance; never decides a merge; may execute a low-risk merge only on the owner's recorded decision for that PR and SHA; no implementation code writes, production authorization or deployment |
| Orchestrator | Single logical event eligibility/dispatch coordinator: selects and assigns independent reviewers, provider/engine routing, quota and availability checks, session launch/monitor/pause/resume, idempotency, bounded retries and notifications | Read GitHub and approved operational evidence; may invoke only allowlisted role-scoped sessions and append minimal operational execution references through an authorized writer; no Issue status/priority/blocked or Project writes, source code, approval, merge, deployment or permission grants |
| Engineering Executor | Create/update linked implementation branch/PR, implement approved work, direct coding tasks within a dispatched session, write execution evidence; request additional eligible sessions only via Orchestrator; no canonical Issue status writes | Least-privilege implementation access; never merge or approve own work; no production mutation |
| Coding worker | Implement/test in isolated branch/session | No self-approval, no unrelated repos, no direct default-branch writes, no merge/deploy |
| Independent reviewer | Review exact SHA, request changes, verify evidence | Read diff/checks, post a review record; must come from a different AI vendor than every AI that authored or implemented that change; assigned by Orchestrator; no merge |
| Dot / coordinator | Read status, notify, remind, recommend next handoff | No state writes, merge or privileged execution |
| Event ingress / state reconciler / GitHub Actions | Ingress authenticates events and forwards to Orchestrator; a separately scoped reconciler verifies canonical derived transitions and projects Issue status/priority to Project; existing Actions runs CI | No second dispatcher, no autonomous merge, permission elevation or production authorization; only the reconciler identity may write validated derived state and Project projection; no arbitrary implementation writes |

**Merge (owner decision D1, 2027-01-01).** The owner decides every merge, at every risk level, by a recorded decision that names the PR and exact head SHA. There is no standing PM merge delegation. The owner executes the merge; PM may execute it only for low-risk work and only on that recorded decision. No other agent may execute a merge, even with owner authorization, and agents never push directly to a default branch. Immediately before merging, revalidate the review record, required checks, target/base, scope, mergeability, approval revocation, blocker and Development relation.

**Independent review (D1).** An AI from a different vendor performs the review, for example OpenAI reviewing work by Anthropic. What counts is the vendor of the model, not the tool that runs it: another session, model or tool from the same vendor does not qualify. If AIs from several vendors worked on the change, the reviewer must differ from all of them; if no AI did, any vendor qualifies. Orchestrator selects and assigns the reviewer, including for exception PRs when PM asks. If no other vendor is available, stop and notify the owner; never fall back to the same vendor.

No separate GitHub App or account is required for reviewers. GitHub does not let an author approve their own PR, and these agents share the author's account, so the review is not a native approving review. It is recorded as a PR comment or a comment-type review containing:

- reviewer vendor, model and session reference, and the same for the author;
- the exact head SHA reviewed;
- the base branch, the base SHA at review time and the gate/approval revision;
- the conclusion: pass, or changes requested;
- the evidence: what was checked, findings, and check results.

A record that lacks a field, covers another head SHA, base branch or gate revision, names a base SHA that is no longer in the base history, or comes from an authoring vendor does not count. A new commit makes the record stale. **This is a process control that GitHub does not enforce:** on a shared account the reviewer's identity is self-declared, so compare it with the Orchestrator's execution record where one exists. Never claim a review that did not take place. The separate least-privilege identity for the Orchestrator (`infra-config` #520) is a different decision and still applies.

**Gate/approval revision.** A number kept in the GitHub-visible review assignment together with the head SHA, base branch and base SHA, starting at 1. It goes up by one for each verified change of these kinds: the PR moves to another base branch; the same base branch is rewritten so that the recorded base SHA is no longer in its history; the PR returns to draft or is reclassified; its approved scope or required checks change; or an approval or review is dismissed or withdrawn. Moving to another base and back also raises it, so the old record stays invalid. Orchestrator records it with the assignment; PM does so while handoffs are manual.

A higher revision invalidates the earlier review record, owner approval and merge decision, and it changes the deduplication key, so the same head SHA can be reviewed again exactly once for that revision. It does not start the review by itself: the normal handoff and its gates still apply. Recording the change also records the current base SHA, so a replayed event or a repeated check of the same change finds nothing new and does not raise the revision again.

**When the base moves.** New commits on the same base branch do not invalidate a review by themselves. The record stays valid while the head SHA and gate revision are unchanged and the recorded base SHA is still in the history of that branch. A normal advance does not raise the gate revision. If the base history was rewritten so that the recorded base SHA is no longer in it, the revision goes up and a new review is required, even though the head SHA and branch name are unchanged. The merge check still confirms mergeability and required checks against the current base; resolving a conflict creates a new head SHA and therefore needs a new review.

No label, prompt, issue text or notification is a credential.

| Risk | Examples | Who executes the owner's merge decision |
| --- | --- | --- |
| Low | Docs-only spec other than those listed as High, presentation text, non-normative documentation with no runtime, security or deployment side effects | Owner, or PM on the owner's recorded decision |
| Medium | Functional/API changes, routine dependency upgrades, uncertain impact | Owner only |
| High | Specifications about authentication, permissions or production authority, even when docs-only (D8, 2027-01-01); Terraform, DB migration, secrets, permissions, auth/security, production or destructive changes | Owner only |
| Unknown | Incomplete evidence or uncertain downstream effect | Owner only; PM does not execute |

Assess actual diff, affected systems, executable files and downstream CI/CD, not label/title alone. An approved decision records actor, scope, PR, head SHA, risk, CI/review evidence, target, deployment impact and expiry/revocation if applicable. PM records acceptance conclusions directly; Executor records tests and execution evidence; reviewers record independent review. Owner and PM may update canonical Issue status under verified rules; a narrowly authorized state reconciler may perform validated derived transitions, never originate approval. Executor and coding workers write execution evidence only, SHALL NOT modify canonical Issue status or blocked label, and cannot grant authority. PM or state reconciler verifies evidence required by the applicable work kind and transition. Entering implementing requires authorized delivery scope, linked Development branch and authorized active session, not a pre-existing PR. Entering ordinary implementation review requires a non-draft PR, formal Development relation, implementation classification and current-SHA evidence. For an explicitly authorized classification exception only, PM may manually transition its scoped delivery Issue from planning or ready to review after verifying recorded exception, independently authorized delivery scope, approved merged spec or authorized waiver, no blocker, non-draft PR, formal Development relation and current SHA; the recorded exception satisfies classification evidence, without implementation label or coding session. All applicable independent review, checks, acceptance, risk, exact-SHA approval and deliberate merge gates remain mandatory. Entering verification review requires authorized verification scope and linked delivery evidence, not a coding session or separate PR. Orchestrator submits observed evidence or a reconciliation request, never writes these labels itself. Owner alone authorizes production deployment, infrastructure apply, DB migration and secret/privilege changes; if merge necessarily triggers an authorized production change, obtain that specific authorization before merge and owner executes the merge. CI/CD must enforce its own deployment gate or the merge must be blocked pending an owner decision; a deployment status event is evidence, not permission.

GitHub Free private repositories lack native branch protection/rulesets. Do not require paid features for rollout: use isolated least-privilege identities, a guarded merge path that requires the owner's recorded decision, no shared owner token or merge capability exposed to workers, preflight checks and audit/default-branch reconciliation. Native protection is recommended where available. GitHub repository write access may technically permit merge/push even without an exposed merge tool; policy/tool restrictions are compensating controls, not guaranteed server-side prevention. If credentials or tools cannot provide adequate isolation, disable autonomous mutation or require an owner-mediated path, document residual risk and do not claim native enforcement.

## Orchestrator dispatch and role handoff

Orchestrator is the only logical coordinator of automated AI session launch, pause/resume, monitoring and retry for this governed system; it is a scheduler, not an authority to approve work. Owner/PM can explicitly request a handoff through it, but a request, label or email never grants scope. Executors and reviewers report evidence or request further work through the same coordinator, not a second autonomous session tree. An authorized human can use a manual path when transport is unavailable, with the same gates, evidence and duplicate-session check; automated dispatch remains paused until reconciled.

| Work handoff | Decision owner | Orchestrator action | Receiver / evidence |
| --- | --- | --- | --- |
| Issue planning or spec requirement | Owner / PM within delegated scope | Validate planning eligibility; route planning/spec work | PM writes Issue and formally linked spec PR; records criteria |
| Spec PR ready, spec changes or approval invalidated | PM coordinates; independent reviewer posts a review record (not merge authorization) | Route independent review or PM spec correction according to current phase | Reviewer records independent result; PM revises docs; Owner decides approval and merge separately |
| Delivery Issue ready | Owner or explicitly authorized scope decision; PM records validated stage | Verify delivery kind, independent implementation authorization, merged spec or waiver, linked branch, blocker and active-session eligibility | Executor / coding worker implements; execution reference, branch, PR and tests |
| Implementation PR ready / CI or review update | Independent reviewer; PM acceptance; correction only within already authorized scope | Route review, scoped correction or PM acceptance per PR and current SHA | Reviewer, Executor or PM records evidence; no implicit merge |
| Verification / deployment evidence | Owner authorizes production; PM evaluates acceptance | Route PM verification/notification only; no deployment command | PM records acceptance and authorized closure |
| Blocker, exhausted quota, uncertain or missing transport | PM / Owner resolution, state reconciler for verified derived blocker | Stop new dispatch; safe pause/checkpoint existing session if supported; report evidence; request reconciler/PM action | PM records blocker and resolution; Owner resolves authority/budget; Dot notifies |
| Merge at any risk level | Owner exclusively | Notify the owner that a PR is ready for a decision; never execute merge | Owner records the decision and exact SHA |

Choose a configured, allowlisted eligible engine/session provider (for example Claude Code, Codex, Antigravity, local or cloud) according to requested role, permitted capabilities, task needs, available quota and transport. Do not override user-selected provider constraints or escalate to a broader credential/model/tool scope. Provider availability or quota is not authorization; unavailable/unknown quota can defer or request a bounded manual decision. Confirm identity and current role permission at each handoff; a reviewer must come from a different AI vendor than the authors, as defined under Independent review. A failover or quota limit never relaxes this.

Use per-role isolated credentials and session/worktree scope; never share PM merge or owner production tokens with Orchestrator, Executor or coding/review sessions. Automatically dispatched PM planning/spec/acceptance sessions have no callable merge path; the deliberate merge workflow, which needs the owner's recorded decision, uses a separately guarded identity/action and is never a nested dispatch. Orchestrator dispatch credentials allow only configured role invocation, not arbitrary shell/remote execution using a privileged identity. Session launch requests bind work item, approved scope revision, role/action kind, current SHA or branch, gate/approval revision and least-privilege capability. Recheck authorization, blocker and session ownership immediately before execution or resume; if a capability cannot enforce the needed isolation, do not dispatch autonomously.

Orchestrator tracks only operational execution metadata (provider, opaque session reference, action key, lifecycle observation, quota availability, timestamps and bounded retry evidence); record durable handoff and outcome references in GitHub through an authorized operational evidence writer. Do not introduce a second canonical task/status database or a new Issue Status for provider sessions. A running or completed session does not prove an Issue transition: PM or state reconciler verifies evidence before updating GitHub, and Project derives from Issue. Never store secrets or raw prompts in execution metadata. Reconcile missed events and active sessions before restart; no duplicate active session for the same authorized action. Failover to another allowed engine is permitted only after confirmed no session was launched or confirmed safe failure/termination, revalidated scope, provider/role/identity isolation and remaining applicable correction budget; uncertain or noninterruptible execution pauses retry and escalates. An engine switch is not a new approved work cycle and never resets the three-correction limit. A transport incapable of safe pause/resume or identity enforcement must fail closed; no claim that every provider can expose quota or remote session controls.

## Trigger and event routing

Use authenticated organization webhook, Windmill or equivalent GitHub App/Actions ingress adapter, forwarding to a single logical Orchestrator. Orca is a candidate implementation, not a mandatory platform. GitHub remains authoritative. An event requests reconciliation, not unconditional action. The ingress validates authenticity and delivery metadata; Orchestrator re-reads GitHub and verifies repository, actor, approved scope, current native Issue/PR state, work kind, status, blocker and applicable evidence before dispatch. The same logical coordinator handles manual requests and, once separately approved (D11), audit findings; no second router launches agents independently. First planning needs an open Issue and authorized scope, not a PR. Spec creation and first coding dispatch need the scoped Issue and authorization, and a linked Development branch before writing code/docs; no PR is required beforehand. After PR creation, verify formal bidirectional relation and classification before review/merge handoff. PR-specific gates apply only once there is a PR. Review/merge must use current SHA; never dispatch from drafts or closed Issues into code correction without checking current authorized phase.

### What notifies an Agent

Owner decision, 2027-01-01 ([record](https://github.com/firstsun-dev/.github/pull/118#issuecomment-8286408643)). Notification is an allowlist; everything not listed is ignored.

| Signal | Applies to | Trigger | Purpose | State on 2027-01-01 |
| --- | --- | --- | --- | --- |
| `status:planning` | Issue | Label added | PM planning and specification | Label exists; notification not connected |
| `status:ready` | Issue | Label added | Authorized work may start | Label exists; notification not connected |
| `blocked` | Issue | Label added | Pause; no new work | Label exists; notification not connected |
| `spec` | PR | Label added | Specification review | Label exists; notification not connected |
| `implementation` | PR | Label added | Implementation review | Label exists; notification not connected |
| `workflow_run.completed` | Repository | Conclusion is a failure; successful, cancelled and skipped runs do not notify | Failed CI | Live, diagnosis only: it inspects and changes nothing (`infra-config` #522, #523, #526) |
| Merged PR | Production deployment | After merge | Check the production deployment | Read-only check configured with an Orca built-in event; not yet triggered in practice |

All other labels are ignored: the remaining `status:*`, `priority:*`, `bug`, `enhancement` and any label the owner uses for identification. New identification labels need no exclusion. Opening a PR or marking it ready does not notify by itself.

The production check covers environments named `production`, `heaven-production` and `<app>/prod`. Preview and dev are out of scope. The list of names is maintained by hand; a repository adopts one standard name only when it changes its deployment anyway (D14, 2027-01-01).

The check must show that the deployed commit contains the merge; a successful status alone is not enough. On failure it notifies the owner and never redeploys or rolls back (D13, 2027-01-01).

| Result | When | Effect |
| --- | --- | --- |
| Not applicable | The recorded merge effect shows that the repository has no production deployment, or that this change does not start one | Record the reason; no notification; deployment evidence is not required for acceptance |
| Pending | A deployment is expected and has not finished, or the last one does not yet contain the merge | Not a failure and not acceptance evidence |
| Passed | A successful production deployment contains the merge, including a later deployment that replaced a cancelled one | Usable as acceptance evidence |
| Failed | The deployment failed, or the time limit passed while pending (reason: timed out) | Notify the owner once; a later success may change the result to Passed |

Missing deployment data is never read as "not applicable"; without a recorded merge effect the result is Pending. The time limit runs from the merge and is paused while the deployment waits for a required manual approval, which is shown to the owner as pending. **Proposed limit: 60 minutes, not yet approved by the owner.** Most recent main-branch workflow runs finished within about 16 minutes. The existing Orca event fires only when a deployment finishes, so detecting a timeout needs a separate read-only timed check, which does not exist yet.

A notification is not authorization to dispatch, merge or deploy. Ignored events still change GitHub state, so Orchestrator re-reads the current Issue, PR, labels, SHA, reviews and checks before every dispatch and never relies on having been notified of each change. The current CI diagnosis does not start the correction work described below; that needs separate approval.

### Handling of observed state

"Notifies" means the event itself wakes an Agent. For "No", the row describes what applies when the state is re-read, not an automatic trigger. States that do not notify are noticed as follows (D9–D12, 2027-01-01):

- **New commit, draft change, retarget or base rewrite after review (D9):** the periodic audit finds PRs with no valid review for the current head SHA, base branch and gate revision. When it is urgent, PM removes and re-adds `spec` or `implementation`.
- **Review result (D10):** the reviewing session reports its result to Orchestrator, and the audit covers reviews by people. During the pilot PM hands off manually.
- **Missed and ignored events (D11):** the audit planned in #126 only reports during the pilot, and runs at most daily at first. Passing findings to Orchestrator comes later and needs its own approval; the normal gates then apply.
- **Drafts and exceptions (D12):** add `spec` or `implementation` only when the PR is ready for review. PM handles exception PRs manually.

| Event / verified condition | Notifies | Spec PR | Implementation PR | Exception / unclassified |
| --- | --- | --- | --- | --- |
| issues.labeled status:planning | Yes | Orchestrator routes PM triage/planning if authorized; PM chooses spec or authorized no-spec path | No coding dispatch | No automatic work |
| issues.opened / reopened / assigned | No | PM triage when next reviewed | No coding dispatch | No automatic work |
| issues.labeled status:ready | Yes | Not a spec route | Executor eligibility only for verified delivery Issue with independently authorized scope, linked branch and merged spec or authorized waiver | No automatic work |
| pull_request.labeled spec / implementation (non-draft, classification verified) | Yes | Independent spec review, PM coordinates | Independent review | PM triage / flag unknown |
| pull_request.opened / ready_for_review / synchronize / edited / reopened / converted_to_draft; other label changes | No | Invalidate affected approval, reconcile classification/target/draft; re-review when eligible | Same, re-review when eligible | PM reassesses; unknown blocked |
| Other check results (success, cancelled, skipped, check_run / check_suite / status) | No | Re-read before approval; passing checks await approval | Re-read before approval; passing checks plus review allow PM acceptance | Re-read; PM assesses manually |
| Review record or pull_request_review.submitted: changes requested | No | PM revises spec under approved scope | Executor corrects actionable findings | PM assesses manually |
| Review record: pass; or pull_request_review.submitted (approved) / dismissed | No | Re-read independent review, checks and SHA; invalidate on dismissal | Same; PM checks pre-merge acceptance | PM reassesses |
| workflow_run.completed (failure) | Yes | PM evaluates actionable spec/check failure | Executor corrects actionable failure only when scoped and separately enabled | PM manually assesses; unknown blocked |
| Verified owner approval of the exact SHA | No | status:spec-approved | status:approved | Manual owner decision only |
| pull_request.closed (merged) | Production check only | Verify authorized scoped spec closure; reconcile separate delivery Issue if implementation authorized | Verify scoped delivery closure; retain separate verification Issue | PM reconciles manually |
| pull_request.closed (unmerged) | No | Reconcile to planning or blocked/owner decision | Revoke prior PR approval/merge eligibility; reconcile delivery Issue via unmerged-closure transition; no completion or dispatch from closure alone | PM triage |
| Production deployment result (passed / failed / timed out) | Production check only | No spec/coding dispatch | PM verifies environment, SHA and post-merge acceptance on separate Issue; request owner decision for failure | PM evaluates only |
| issues.labeled blocked | Yes | Pause only | Same | Same |
| issues.labeled / unlabeled: priority:P0–P3 | No | Project projection only | Same | Same |
| issues.unlabeled (including blocked) / edited / closed; other labels; Project item update | No | Reconcile only; removing blocked never dispatches; Project edits cannot authorize | Same | Same |

Merge is a separate deliberate action on the owner's recorded decision through the guarded path; Orchestrator must not call the merge path or possess its credentials; CI/review/approval/label events alone never execute a merge. A merged spec event cannot bypass implementation authorization. A required check from an unrelated PR, stale SHA, unexpected source or non-actionable infra failure cannot launch a fix. Review dismissal, PR draft conversion, reclassification and changed target/base invalidate applicable approvals; verify exact event types on the chosen adapter (including pull_request_review.dismissed). For approved exception PRs, PM manually triages their scoped delivery Issue using the explicit manual exception lifecycle above, including manual review/fix/approval and scoped closure; no spec/implementation agent dispatch or automatic merge; unclassified/conflicting PRs remain blocked pending authorized triage.

Orchestrator coalesces multiple label/check/review deliveries and re-reads final verified state; never trust transient payload labels. Use authenticated actor allowlists, webhook HMAC and delivery ID, replay/stale detection, per-work-item serialization and scoped credentials. Ignore automation feedback loops without dropping legitimate authorized events. Durable idempotency uses GitHub-visible work item (Issue/PR), scope revision, head SHA where applicable, action kind, applicable gate/approval revision and execution references, not a second task database. One eligible equivalent action per complete key; a verified change listed under Gate/approval revision, including a base-history rewrite, creates one new revision and therefore a new key, while duplicate deliveries and normal base advances do not. Verify active sessions and suppress duplicate actions; uncertain dispatch outcomes pause retries and reconcile before resuming.

Review once per distinct head SHA and gate/approval revision; a new revision requires a fresh review even at the same SHA. Coalesce equivalent failures; count only actual launched automated correction rounds, at most three per approved work cycle across events and SHAs. Initial review, post-correction verification (including final review after the third correction), duplicate events and read-only reconciliation do not consume this budget. New SHA, changed scope or gate revision resets relevant approval as applicable, not correction budget. If the third correction still fails verification, stop, request that PM or the state reconciler apply blocked, and request Owner decision; no fourth automated correction without explicit Owner authorization of a new cycle. If all eligible engines have exhausted quota or no authorized safe fallback exists, or transport outcome/evidence remains unresolved, request blocker reconciliation with reason and owner decision. Normal pending checks/review remain in the correct workflow stage; do not mark blocked solely because a check is running. Missing required checks or review is not pass. A periodic read-only audit detects missed events (D11); recovery uses the same authorization/idempotency rules. Its design is planned separately in #126.

Email/Slack/Dot notifications may include event kind, repo, Issue/PR number, SHA, URL and sanitized summary only. No secrets, tokens, private endpoints, raw prompts or untrusted commands. Verify agent transport before enabling it.

## Legacy migration

Inventory on 2027-01-01 found no legacy `stage:*` or `status:*` label in any non-archived repository. The same day `status:planning`, `status:ready`, `blocked`, `spec` and `implementation` were created in all 33 with owner approval. The status and stage rows below therefore matter mainly for archived history and prompts. Existing `priority:*` labels differ from Project Priority on some Issues; they are settled by the one-time priority migration below. Evidence is in [rollout-plan.md](./rollout-plan.md).

Inventory definitions and current use (open and closed issues/PRs), existing issue types and Project fields, shared forms/template, CI filters, runner labels (distinct namespace; do not touch), Terraform-managed GitHub resources, bots, webhooks and agent prompts. Current shared forms use bug/enhancement; change them only after native Type availability and compatibility verified; PR template presently permits closing links; revise to require a verified formal Development relation and appropriately scoped Issue; a closing keyword is enough only when GitHub reports the relation. Existing labels may be owned by infra-config or consumer tooling; coordinate with owner rather than creating drift. Terraform in `infra-config` will own the canonical label definitions (D2, 2027-01-01), one `github_issue_label` resource per label with existing labels imported. Never use `github_issue_labels`: it deletes undeclared labels, and the owner's own labels must be preserved.

### One-time priority migration (D4, 2027-01-01)

It runs once per repository for managed Issues, as part of an authorized rollout stage and before projection starts. Nothing has been changed yet. An outside Issue accepted later is triaged by PM on acceptance, using the same table.

| Issue label | Project Priority | Action |
| --- | --- | --- |
| One | Any or none | Keep the label; it wins without case-by-case confirmation |
| None | One value with a matching `priority:*` label, or the same value on several boards | Add the matching label |
| None | None | Leave untriaged |
| None | Different values on several boards, or a value with no matching label | Ask the owner |
| Several | Any | Ask the owner |

Until the owner answers, the Issue is not projected and its Project value is not changed or cleared. Record each added label. After migration the label is the only source, and Project edits never write back. `priority:P3` stays on the Issue; the Project field stays empty while it has no P3 option.

| Legacy | Proposed action after audit |
| --- | --- |
| stage:spec | status:spec-review if linked ready spec PR; otherwise planning |
| stage:approved | status:spec-approved only with verified current spec approval; status:ready only on separately authorized delivery Issue after merged spec / waiver |
| stage:dev | status:implementing if actual active work verified |
| stage:review | status:review; never infer approval |
| stage:blocked / status:blocked / blocked | blocked with reason; preserve or derive a single verified lifecycle status; if unknown flag for triage and suppress dispatch |
| stage:done / done | native closed only if acceptance confirmed; open issue flagged, never auto-close |
| ready-to-merge | status:approved only if exact-SHA owner approval + checks/review evidence; otherwise review |
| old status:code-review, changes-requested, ci-pending, preview, user-review, deploying | derive from native evidence: review or implementing; no parallel labels |
| wip/in-progress/review | verify real work then canonical status; ambiguous stays unclassified |
| duplicate/wontfix/invalid | native closure reason only after verified owner decision; preserve history |
| bug/enhancement/feature/task | native Issue Type migration if supported; retain PR or compatibility uses until verified |
| area:security | security (after consumer audit) |

Add canonical labels without deleting old ones initially; shadow reconcile; snapshot metadata and consumer dependencies; pilot a small approved repo, dry-run proposed diff, pause route during migration, validate no unintended dispatch and rollback. Only after verified cutover remove redundant labels (including legacy status aliases), never delete shared definitions while historical filtering or active consumers depend on them. Do not migrate archives or assume labels absent from open issues are unused. Do not change runner labels or unrelated CI policies. Rollback disable dispatch, restore prior metadata from reviewed snapshot, reconcile in-flight work and do not re-run completed actions.
