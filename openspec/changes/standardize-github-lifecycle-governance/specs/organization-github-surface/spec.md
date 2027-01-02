## MODIFIED Requirements

### Requirement: Organization issue creation uses structured templates

The repository SHALL provide structured issue forms for bugs, enhancements, feature requests and quick tasks. On supported repositories, forms SHALL use native Issue Type Bug, Feature or Task; legacy bug/enhancement labels MAY remain during compatibility migration. The canonical status vocabulary SHALL be independent of Issue Type.

#### Scenario: A bug is reported
- **WHEN** a contributor selects the bug report form
- **THEN** the issue is classified Bug when supported
- **AND** bug details are required and logs/screenshots remain optional
- **AND** compatibility labels are retained only as needed

#### Scenario: An existing capability is refined
- **WHEN** a contributor selects the enhancement form
- **THEN** the issue is classified Feature when supported
- **AND** the affected component and requested improvement are required

#### Scenario: A new idea is proposed
- **WHEN** a contributor selects the feature request form
- **THEN** the issue is classified Feature when supported
- **AND** the goal is required; an implementation idea is optional

#### Scenario: A lightweight task is recorded
- **WHEN** a contributor selects the quick-task form
- **THEN** the issue is classified Task when supported and task details are required

### Requirement: Pull requests use one organization engineering checklist

The shared PR template SHALL prompt for concise description, change type, engineering-standard checks, acceptance evidence and related issues. Governed PRs SHALL distinguish spec-only from implementation changes, allow explicitly authorized classification exceptions, and use native draft/review/check state. Every governed PR SHALL have a verified formal GitHub Development relation to an appropriately scoped Issue.

#### Scenario: A pull request is opened using the shared template
- **WHEN** the template is applied
- **THEN** the author can classify feature, bug fix, performance, documentation, refactor, CI/CD or agent-skill work
- **AND** it asks about Conventional Commits, documentation, local tests and applicable agent-skill validation
- **AND** it requires the formal Development relation, appropriate Issue scope and applicable evidence; Refs/Closes text is supplemental

## ADDED Requirements

### Requirement: Governance applies only to enrolled repositories

A repository SHALL be enrolled only by a recorded owner decision for its pilot or rollout batch. In this specification a managed Issue is an open Issue, and a governed PR is an open PR, in an enrolled repository, except unaccepted outside contributions. Archived repositories SHALL NOT be enrolled. Before enrollment these rules SHALL NOT block, relabel or dispatch work in that repository.

#### Scenario: A repository has not been enrolled
- **WHEN** an Issue or PR event comes from a repository without a recorded enrollment decision
- **THEN** no status, priority, classification or dispatch action SHALL be performed
- **AND** read-only inventory and separately owner-approved read-only notification or diagnosis remain allowed
- **AND** the existence of a label definition SHALL NOT count as enrollment

### Requirement: Outside contributions are exempt until accepted

In an enrolled public repository, an Issue or PR from an outside contributor SHALL be exempt from these rules until Owner or PM accepts it for work. On acceptance it SHALL become a managed Issue or governed PR. An exempt item SHALL NOT be dispatched, and an outside PR SHALL NOT merge before acceptance.

#### Scenario: An outside contributor opens a PR
- **WHEN** the PR has not been accepted for work
- **THEN** missing labels or a missing Development relation SHALL NOT be reported as a violation
- **AND** after acceptance all governed PR requirements SHALL apply before merge

#### Scenario: Backfill meets an unaccepted outside contribution
- **WHEN** backfill, priority migration or projection runs in the repository
- **THEN** it SHALL write nothing to that item: no label, Issue Type, work kind, Development relation or Project change
- **AND** a comparison with the metadata snapshot SHALL show no change made by the rollout

### Requirement: Managed open Issues use one canonical status label

Managed open Issues SHALL use exactly one of status:backlog, status:planning, status:spec-review, status:spec-approved, status:ready, status:implementing, status:review or status:approved. Closed Issue state/reason is terminal and no status:done is required. PRs SHALL NOT maintain competing status labels.

#### Scenario: An issue has two statuses or no canonical status
- **WHEN** reconciliation detects inconsistent or missing status on a managed open issue
- **THEN** dispatch SHALL be suppressed and the inconsistency reported
- **AND** state SHALL be repaired only using verified evidence and authorized writes

#### Scenario: A design is approved
- **WHEN** a spec PR passes independent review and applicable checks and the owner records exact-SHA approval
- **THEN** the open specification Issue SHALL move to status:spec-approved; merge SHALL follow the owner's recorded decision
- **AND** after authorized merge the scoped spec Issue closes natively; only a separate open delivery Issue with separately authorized implementation scope MAY move to status:ready
- **AND** a documented authorized no-spec waiver SHALL exempt only the specification requirement; a delivery Issue MAY enter status:ready only with (approved merged spec OR authorized waiver) AND independently authorized implementation scope AND no blocker; neither path authorizes deployment

### Requirement: Work kind is recorded and limits the lifecycle

Work kind (specification, delivery, verification or non-dispatch tracking) SHALL be explicitly recorded on the Issue and verified against an authorized decision, not inferred from title, status or untrusted text. Only delivery Issues SHALL enter status:ready and qualify for coding dispatch.

#### Scenario: A verification or tracking Issue progresses
- **WHEN** a verification Issue has been selected from backlog
- **THEN** it SHALL use planning → review → closed
- **AND** a tracking Issue SHALL use only backlog and planning until closure, and SHALL close only when Owner or PM records that its tracked scope is resolved

#### Scenario: Work kind is missing or conflicting
- **WHEN** work kind is absent, conflicting or not backed by an authorized decision
- **THEN** dispatch SHALL be suppressed and the Issue reported for triage

### Requirement: Blocked is orthogonal to lifecycle status

The blocked label, priority and optional area/risk labels SHALL be orthogonal to status. blocked SHALL preserve the existing lifecycle status and suppress automated handoffs. Only Owner, PM or the authorized state reconciler SHALL add or remove blocked.

#### Scenario: Work is blocked or reopened
- **WHEN** authorization, dependencies, quota or evidence prevents progress
- **THEN** blocked SHALL be applied alongside the existing status:* label, with the reason and resolution criteria recorded
- **AND** automated dispatch, correction, review handoff and merge execution SHALL stop; active sessions SHALL be requested to checkpoint/pause safely and uncertain outcomes SHALL be escalated
- **AND** removing blocked SHALL require authorized resolution and fresh evidence; removal alone SHALL NOT authorize dispatch or merge
- **WHEN** a closed issue is reopened
- **THEN** it defaults to backlog unless evidence supports another authorized stage

### Requirement: Governed PRs have one classification or a recorded exception

OpenSpec/normative specification PRs SHALL classify as spec; ordinary implementation/delivery PRs SHALL classify as implementation. The two labels SHALL be mutually exclusive. Bot, routine maintenance and non-normative documentation PRs MAY omit both only after authorized triage records an exception and reason.

#### Scenario: A bot or routine non-normative PR is a classification exception
- **WHEN** authorized triage records the classification exception and reason in GitHub
- **THEN** spec and implementation labels MAY both be absent
- **AND** formal Development relation, applicable checks/review and the owner's recorded merge decision SHALL still be required, and an exception SHALL NOT receive automated spec/implementation dispatch or automatic merge; PM SHALL reconcile the scoped Issue manually
- **AND** Orchestrator SHALL NOT dispatch spec/implementation agents or automatically merge the PR
- **AND** PM MAY manually move the scoped delivery Issue from planning or ready to review after verifying recorded exception, independently authorized scope, approved merged spec or authorized no-spec waiver, no blocker, non-draft PR, formal Development relation and current SHA; the exception satisfies classification evidence, with no implementation label or coding session required
- **AND** applicable independent review, CI, acceptance, risk, exact-SHA approval and deliberate merge gates SHALL remain mandatory; changes or failures SHALL be handled manually by PM, without automatic coding dispatch; on unmerged closure revoke approval and return to planning or record blocked pending disposition; authorized exception merge SHALL follow scoped native closure

### Requirement: Governed PRs have a verified native Development relation

Specification PRs SHALL formally link to a scoped specification Issue, and implementation PRs SHALL formally link to scoped delivery Issues. The gate SHALL be the relation GitHub itself reports, not the text or tool used to create it. If merging can close the linked Issue before broader acceptance, the broader work SHALL be tracked separately; the relation SHALL NOT be removed as a workaround.

#### Scenario: A PR lacks a formal Development relation
- **WHEN** a governed PR has only a body reference, branch naming convention, or timeline cross-reference, or lacks a verified native Issue relationship
- **THEN** the workflow SHALL block readiness/dispatch/merge and require the native Development relation
- **AND** it SHALL verify the association in both directions via GitHub UI or API after opening the PR

#### Scenario: A bot opens a PR
- **WHEN** a dependency or other bot opens a governed PR
- **THEN** a scoped Issue SHALL be created and formally linked for that PR, manually during the pilot and automatically afterwards

#### Scenario: A closing keyword created the relation
- **WHEN** a closing keyword in the PR description has caused GitHub to report the Issue in closingIssuesReferences and the PR in closedByPullRequestsReferences
- **THEN** the relation SHALL be accepted as formal
- **AND** keyword text that GitHub does not report as a relation, including on a PR whose base is not the default branch, SHALL be treated as missing

#### Scenario: Scope requires separate specification and delivery PRs
- **WHEN** an independently merged PR can automatically close its linked Issue before broader work is accepted
- **THEN** each PR SHALL retain its formal Development relation to an appropriately scoped Issue
- **AND** wider implementation, deployment or acceptance SHALL remain tracked in a separate open Issue
- **AND** the workflow SHALL NOT detach a Development relation as an alternative to appropriate scope

### Requirement: Native PR evidence determines readiness and completion

Draft/ready state, independent review records, required checks, mergeability, deployment evidence and latest SHA SHALL determine the next transition. A merged implementation SHALL NOT be treated as fully accepted when outstanding criteria remain.

#### Scenario: A head SHA changes after review
- **WHEN** a spec or implementation PR receives a new head commit or a relevant approval is revoked, target/scope changes or the PR returns to draft
- **THEN** prior SHA-bound review/merge authorization SHALL be invalidated
- **AND** required checks and independent review SHALL be re-evaluated

#### Scenario: An implementation PR closes without merge
- **WHEN** a linked implementation PR is closed without merge
- **THEN** approval and merge eligibility for the old PR SHALL be revoked; the delivery Issue SHALL NOT be marked completed
- **AND** the Issue SHALL return to implementing only if an authorized active replacement exists, to planning if replanning is necessary, or retain its stage with blocked when disposition is uncertain
- **AND** closure alone SHALL NOT trigger new coding dispatch

#### Scenario: Merge is not final acceptance
- **WHEN** an implementation PR merges and operational validation remains
- **THEN** a separately scoped broader or verification Issue established before merge SHALL remain open for post-merge acceptance
- **AND** the PM SHALL write verification evidence and acceptance conclusion; authorized closure requires the outstanding criteria to be satisfied

### Requirement: Project is a derived view

Project Status SHALL project the Issue's canonical status and native state, using the mapping in design.md; blocked SHALL NOT change the projected stage. Project edits SHALL NOT write back to Issue labels, except in the one-time priority migration, and SHALL NOT close or reopen Issues, or authorize agent actions. Conflicting built-in Project workflows SHALL be inventoried and reconciled or disabled before projection is enabled.

#### Scenario: An open issue is shown as Done
- **WHEN** a Project status conflicts with native Issue state and the canonical label
- **THEN** the projector SHALL derive the correct status or report missing evidence
- **AND** it SHALL NOT close the issue merely because the Project shows Done

#### Scenario: A built-in Project workflow writes to the Issue
- **WHEN** a board has a built-in workflow that closes an Issue because its Project Status changed
- **THEN** projection SHALL NOT be enabled on that board until the workflow is disabled

### Requirement: Issue priority labels are the only priority source

Issue priority:P0–P3 labels SHALL be the sole canonical priority source (at most one; none means untriaged). When enabled, Project Priority SHALL be projected one-way from the verified Issue label. P0–P2 map directly; after migration the field SHALL be empty for an Issue without a label, and for P3 until a separately authorized P3 option is available. Mismatches, ambiguous priority and unavailable access SHALL be reported without guessing.

#### Scenario: Project Priority is changed or an Issue has conflicting priority labels
- **WHEN** a Project edit disagrees with the Issue priority or multiple priority labels exist
- **THEN** the projector SHALL NOT modify Issue labels from Project edits
- **AND** the Issue label SHALL win without case-by-case confirmation; multiple priority labels SHALL be reported for authorized Issue triage
- **AND** priority edits SHALL NOT trigger execution

### Requirement: Existing priorities are migrated once

Before projection starts in a repository, an authorized one-time migration SHALL settle the priority of its managed Issues. An existing Issue label SHALL win. An Issue without a priority label SHALL receive the label matching its Project Priority. The migration SHALL NOT clear a Project value and SHALL NOT become a continuing Project-to-Issue sync.

#### Scenario: Only the Project has a priority
- **WHEN** a managed Issue has no priority label and its boards give one value that has a matching label
- **THEN** that label SHALL be added once and recorded
- **AND** the label SHALL be the only source afterwards

#### Scenario: The priority cannot be determined
- **WHEN** boards disagree, the Project value has no matching label, or the Issue has several priority labels
- **THEN** the owner SHALL decide
- **AND** until then the Issue SHALL NOT be projected and its Project value SHALL NOT be changed

### Requirement: AI handoffs enforce role and approval boundaries

A GitHub event SHALL trigger only a verified eligible action. Notifications and labels SHALL NOT grant authority. Independent reviewers SHALL NOT approve their own changes. Each role SHALL act only within the following requirements.

#### Scenario: Initial planning and coding dispatch precede PR creation
- **WHEN** authorized planning begins
- **THEN** PM SHALL determine whether OpenSpec is required and create a docs-only spec PR on a formally linked branch if required
- **AND** authorized delivery SHALL require a verified delivery work kind, scoped open Issue, independently approved implementation scope, approved merged spec or authorized no-spec waiver, no blocker and Development branch before code writes, not a pre-existing PR
- **AND** once a PR exists, formal bidirectional relation, classification and current SHA SHALL be verified before PR-specific review/merge handoff

#### Scenario: A label requests execution without approval
- **WHEN** status:ready, status:spec-approved or status:approved is added without verified scope/approval or by an unauthorized actor
- **THEN** Orchestrator SHALL NOT dispatch or merge
- **AND** it SHALL report the discrepancy and request verified blocker reconciliation where needed

### Requirement: Canonical state has restricted writers

Only Owner, PM or a narrowly authorized state reconciler SHALL write verified canonical transitions; the reconciler SHALL NOT originate approval. Engineering Executor and coding workers SHALL implement approved scope and write execution evidence but SHALL NOT merge or write canonical Issue status or blocked. PM SHALL own planning, Issue and docs-only spec PR writes, risk assessment and acceptance evidence/status, and SHALL NOT write implementation code.

#### Scenario: Canonical transitions use phase-specific evidence
- **WHEN** Owner, PM or state reconciler writes a canonical transition
- **THEN** delivery implementing SHALL require authorized active session and linked Development branch, not a pre-existing PR
- **AND** ordinary implementation review SHALL require non-draft implementation PR, native Development relation and current-SHA evidence; explicitly authorized classification exceptions SHALL use the manual PM-only path defined above
- **AND** verification review SHALL require authorized verification scope and linked delivery evidence, not a coding session or separate PR

### Requirement: Independent review comes from a different AI vendor

Every governed PR SHALL have an independent review by an AI from a different vendor than every AI that authored or implemented it. Orchestrator SHALL select and assign the reviewer. A separate GitHub account or native approving review SHALL NOT be required. The record SHALL be a PR comment or comment-type review. It SHALL be described as a process control that GitHub does not enforce.

#### Scenario: A review is recorded
- **WHEN** an independent AI finishes its review
- **THEN** the record SHALL state the reviewer vendor, model and session, the same for the author, the exact head SHA, the base branch and base SHA, the gate/approval revision, the conclusion and the evidence

#### Scenario: A review record is not valid
- **WHEN** a field is missing, the head SHA, base branch or gate/approval revision is not current, the recorded base SHA is no longer in the base history, or the reviewer comes from an authoring vendor, even with another model, tool or session
- **THEN** the review gate SHALL remain unmet

#### Scenario: The PR moves to another base branch
- **WHEN** a reviewed PR is retargeted while its head SHA stays the same
- **THEN** the gate/approval revision SHALL increase and the earlier review record and merge decision SHALL be invalid
- **AND** returning to the original base SHALL NOT make them valid again

#### Scenario: The same base branch moves forward
- **WHEN** new commits land on the base branch while the head SHA and gate/approval revision stay the same
- **THEN** the gate/approval revision SHALL NOT increase and the review record SHALL remain valid as long as the recorded base SHA is in the history of that branch
- **AND** mergeability and required checks SHALL be confirmed against the current base before merge

#### Scenario: The same base branch is rewritten
- **WHEN** the recorded base SHA is no longer in the history of the base branch, while the branch name and head SHA stay the same
- **THEN** the gate/approval revision SHALL increase once, the current base SHA SHALL be recorded with it, and the earlier review record, owner approval and merge decision SHALL be invalid
- **AND** the new revision SHALL permit one new review handoff for the same head SHA through the normal gates

#### Scenario: No other vendor is available
- **WHEN** quota, availability or failover leaves no reviewer from a different vendor
- **THEN** Orchestrator SHALL stop the review handoff and notify the owner
- **AND** it SHALL NOT fall back to an authoring vendor or claim a review

### Requirement: The owner decides every merge

Every merge SHALL require a recorded owner decision naming the PR and exact head SHA, at every risk level. PM MAY execute a merge only for demonstrably low-risk work and only on that decision. Medium, high and unknown risk merges SHALL be executed by the owner. No other agent SHALL merge. No CI, review or label event SHALL itself execute merge.

#### Scenario: A specification concerns authority
- **WHEN** a spec PR concerns authentication, permissions or production authority
- **THEN** it SHALL be high risk and only the owner SHALL merge it, even when it changes documentation only

#### Scenario: A PM executes a merge
- **WHEN** PM is asked to execute the owner's merge decision
- **THEN** PM SHALL verify actual diff/risk, scope, current SHA, target, formal Development relation, independent review record, checks, blocker and the owner's decision
- **AND** PM SHALL stop if any of these is missing or stale, or if the risk is not low
- **AND** PM SHALL NOT decide a merge or count its own review of a change it authored
- **AND** the merge SHALL be a deliberate action, not an event-triggered autonomous merge

### Requirement: Only the owner authorizes production changes

Owner alone SHALL authorize production changes. PM SHALL NOT authorize or execute production changes. Where native protection is unavailable, compensating controls SHALL be documented as such and SHALL NOT be described as native enforcement.

#### Scenario: A privileged action or merge with deployment side effects is requested
- **WHEN** a proposed action would deploy, apply, expose resources or touch secrets, including a merge that necessarily triggers production deployment
- **THEN** it SHALL require explicit scoped owner authorization and established execution gates before the action; production-triggering merge SHALL be owner-only
- **AND** PM, Executor, labels or CI events SHALL NOT bypass those gates

#### Scenario: Native branch protection is unavailable
- **WHEN** a GitHub Free private repository lacks enforceable rulesets or branch protection
- **THEN** rollout SHALL use scoped credentials, a guarded merge path that requires the owner's recorded decision, preflight checks and audit, without claiming native enforcement
- **AND** if isolation cannot be achieved, automated mutation SHALL be disabled or owner-mediated

### Requirement: Orchestrator is the single logical dispatch and session coordinator

The Orchestrator SHALL be the only dispatcher of automated sessions. It SHALL receive authenticated eligible requests from the event ingress, PM/Owner and, once separately approved, the periodic audit, re-read authoritative GitHub evidence, validate eligibility, then choose a configured authorized role/engine with available capability and quota. The event ingress SHALL NOT independently dispatch.

#### Scenario: A handoff is eligible
- **WHEN** a verified planning, specification, delivery, review or verification handoff is requested
- **THEN** Orchestrator SHALL validate work kind, scope, role, status, blocker, action and relevant SHA/branch/gate against current GitHub state
- **AND** Orchestrator SHALL route it to the correct role with bounded scope and isolated role credentials after validating authorization, current evidence, engine eligibility, quota and absence of duplicate active execution
- **AND** no provider, notification, quota availability or session result SHALL itself authorize a GitHub transition, merge or deployment

#### Scenario: An engine is unavailable or a session fails
- **WHEN** quota, transport or execution fails
- **THEN** Orchestrator SHALL defer or safely fail over within the same approved scope/action and remaining correction budget only after confirmed no session launched or confirmed safe failure/termination and revalidation of scope, provider eligibility, identity and credential isolation
- **AND** unknown delivery, noninterruptible execution or inadequate role isolation SHALL pause automatic retry and escalate to PM/Owner; request verified blocker reconciliation
- **AND** a provider switch, new SHA or new session SHALL NOT reset correction budget

#### Scenario: A blocked or duplicate active session is discovered
- **WHEN** GitHub shows blocked or an equivalent action already has active execution
- **THEN** Orchestrator SHALL suppress new dispatch, request safe checkpoint/pause for blocked execution where supported and record minimal operational evidence via an authorized writer; PM or state reconciler SHALL verify status changes
- **AND** manual recovery SHALL use the same authorization, idempotency and active-session checks; no second autonomous dispatcher or extra canonical status database

### Requirement: Orchestrator holds no governance authority

Orchestrator SHALL NOT grant scope, approve, merge, deploy, write implementation code, write canonical Issue status, priority, blocked or Project fields, or use privileged merge/production credentials. A separately scoped reconciler MAY write verified derived state, never originate authority. Provider/session observations SHALL remain operational metadata and SHALL NOT replace GitHub as the canonical task store.

#### Scenario: A PM session is dispatched automatically
- **WHEN** Orchestrator launches a PM planning, specification or acceptance session
- **THEN** that session SHALL NOT have a callable merge path
- **AND** merge SHALL remain a separate deliberate guarded action on the owner's decision
- **AND** PM retains governance decisions, Executor and coding workers record execution evidence, independent reviewers record reviews, and Dot only notifies

### Requirement: Event routing is authenticated, idempotent and bounded

The event ingress SHALL authenticate events by verifying a webhook signature or equivalent and allowlist sources; Orchestrator SHALL validate actor/eligibility, re-read current GitHub state, serialize actions per work item and deduplicate deliveries/equivalent actions. GitHub SHALL remain the authoritative task store; no separate status database SHALL be required. Notifications SHALL be sanitized.

#### Scenario: Multiple label events or duplicate deliveries arrive
- **WHEN** multiple labels are changed or deliveries replay/out of order
- **THEN** Orchestrator SHALL reconcile the final verified state and execute at most one equivalent eligible handoff per work item + scope revision + head SHA (where applicable) + action kind + applicable gate/approval revision
- **AND** each verified gate change listed in design.md, including a base-history rewrite or approval dismissal, SHALL create one new gate/approval revision permitting required same-SHA re-review; duplicate deliveries SHALL NOT create a new revision or reset correction budget; transient or untrusted events SHALL NOT authorize dispatch

#### Scenario: A review event is replayed before and after a base rewrite
- **WHEN** the same review event is delivered again with an unchanged key
- **THEN** no second review SHALL be dispatched
- **WHEN** a base rewrite has created a new gate/approval revision and a review handoff is eligible
- **THEN** exactly one review SHALL be dispatched for the new key
- **AND** replaying that event, or observing the same rewrite again, SHALL NOT raise the revision or dispatch another review

### Requirement: Agent notification uses an allowlist

Adding a label SHALL notify an Agent only for status:planning, status:ready or blocked on an Issue, and spec or implementation on a PR. CI SHALL notify only when a run fails. A merged PR SHALL lead to a check of its production deployment where one applies. Every other label or event SHALL NOT notify. A notification SHALL NOT be treated as authorization.

#### Scenario: A label outside the allowlist is added
- **WHEN** another status:* label, a priority:* label or any other label, including a new owner identification label, is added
- **THEN** no Agent SHALL be notified

#### Scenario: A PR is opened and later classified
- **WHEN** a PR is opened or marked ready without an allowlisted label being added
- **THEN** no Agent SHALL be notified
- **AND** spec or implementation SHALL be added only when the PR is ready for review, and adding it SHALL notify for review, subject to draft state, classification and the other review gates

#### Scenario: A CI run completes
- **WHEN** a run completes successfully, is cancelled or is skipped
- **THEN** no Agent SHALL be notified
- **AND** a failed run SHALL notify for diagnosis, which SHALL NOT change anything unless correction is separately authorized

#### Scenario: A PR has merged
- **WHEN** the merge leads to a deployment in an environment named production, heaven-production or <app>/prod
- **THEN** the production deployment SHALL be checked read-only
- **AND** the check SHALL confirm that the deployed commit contains the merge, not only that a deployment succeeded
- **AND** a failure SHALL notify the owner without automatic redeployment or rollback
- **AND** preview and dev environments SHALL be ignored

#### Scenario: A merge has no production deployment
- **WHEN** the recorded merge effect shows that the repository or change starts no production deployment
- **THEN** the result SHALL be not applicable, with the reason recorded and no notification
- **AND** missing deployment data without a recorded merge effect SHALL be pending, not not-applicable

#### Scenario: A production deployment has not finished
- **WHEN** an expected deployment is unfinished or does not yet contain the merge, and the owner-approved time limit has not passed
- **THEN** the result SHALL be pending, which SHALL NOT be a failure or acceptance evidence
- **AND** the time limit SHALL be paused while a required manual approval is outstanding

#### Scenario: A production deployment exceeds the time limit
- **WHEN** the result is still pending when the time limit passes
- **THEN** the result SHALL be failed with the reason timed out, and the owner SHALL be notified once
- **AND** a later successful deployment that contains the merge MAY change the result to passed

#### Scenario: An ignored event changed relevant state
- **WHEN** a dispatch is considered after events that did not notify
- **THEN** Orchestrator SHALL re-read current Issue, PR, label, SHA, review and check state before dispatch
- **AND** stale or invalidated approval SHALL be treated as such even though no notification was sent

### Requirement: A periodic audit covers events that do not notify

A periodic read-only audit SHALL detect missed events and state changes that do not notify, including a PR with no valid review for its current head SHA, base branch and gate/approval revision. During the pilot it SHALL only report and SHALL run at most daily. Passing findings to Orchestrator SHALL require separate owner approval and SHALL use the normal gates.

#### Scenario: A commit is pushed after review
- **WHEN** a labeled PR receives a new commit after its review
- **THEN** the audit SHALL report that the current SHA has no valid review
- **AND** PM MAY remove and re-add spec or implementation to request review sooner

#### Scenario: A review requests changes
- **WHEN** an assigned reviewer finishes with changes requested
- **THEN** the reviewing session SHALL report the result to Orchestrator, and during the pilot PM SHALL hand off manually
- **AND** the audit SHALL cover reviews submitted by people

### Requirement: Automated correction is limited to three rounds

Only launched automated correction rounds SHALL count toward the maximum of three per approved work cycle across events and SHAs. New SHA or approval/gate revision SHALL NOT reset the budget. A fourth correction SHALL require explicit owner approval of a new cycle.

#### Scenario: An activity does not launch a correction
- **WHEN** initial review, post-correction verification (including final review after the third correction), a duplicate event or read-only reconciliation occurs
- **THEN** it SHALL NOT consume the correction budget

#### Scenario: Review or transport fails repeatedly
- **WHEN** the third correction fails verification, an execution outcome remains uncertain, or no authorized safe transport/provider fallback remains after eligibility and isolation checks
- **THEN** automation SHALL pause, report/request verified blocker reconciliation and request Owner decision; a single provider failure with confirmed no launch or safe termination and a verified eligible fallback SHALL NOT alone force global stop
- **AND** read-only reconciliation SHALL detect missed events without duplicate actions

### Requirement: PR events route by classification, SHA and phase

Notified events and re-read state SHALL route by PR classification, current SHA and authorized phase. PM SHALL handle spec corrections, Executor SHALL handle scoped implementation corrections, approved exceptions SHALL be manually triaged by PM, and unknown/conflicting classifications SHALL NOT dispatch.

#### Scenario: CI or review events arrive for different PR types
- **WHEN** a current, actionable failure or review change is verified
- **THEN** spec work SHALL return to PM, implementation work to Executor within scope and budget, and exception PRs to manual PM triage
- **AND** stale, unrelated, draft, blocked or unclassified work SHALL NOT start a correction session; normal pending checks SHALL NOT be treated as failure; passing CI or review alone SHALL NOT authorize merge

### Requirement: Migration is additive, scoped and reversible

Before changing live label or routing state, the migration SHALL audit existing consumers, ownership and historical usage, document a rollback, and obtain separate owner approval for a pilot and rollout. Archived repos SHALL be excluded. Legacy labels SHALL NOT be deleted until consumers have migrated.

#### Scenario: Label definitions are applied
- **WHEN** canonical label definitions are applied
- **THEN** Terraform SHALL manage each label individually
- **AND** labels that are not declared, including the owner's own labels, SHALL NOT be deleted or changed

#### Scenario: A migration candidate is ambiguous
- **WHEN** old labels conflict or acceptance evidence is incomplete
- **THEN** the migration SHALL flag the issue for triage rather than assigning an execution-ready state
- **AND** no archived repository or runner-label set SHALL be modified by the migration
