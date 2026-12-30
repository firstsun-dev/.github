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

The shared PR template SHALL prompt for concise description, change type, engineering-standard checks, acceptance evidence and related issues. Governed PRs SHALL distinguish spec-only from implementation changes, allow explicitly authorized classification exceptions for bot or routine non-normative work, and use native draft/review/check state. Every governed PR SHALL have a verified formal GitHub Development relation to an appropriately scoped Issue. Text references alone SHALL NOT satisfy that requirement.

#### Scenario: A pull request is opened using the shared template
- **WHEN** the template is applied
- **THEN** the author can classify feature, bug fix, performance, documentation, refactor, CI/CD or agent-skill work
- **AND** it asks about Conventional Commits, documentation, local tests and applicable agent-skill validation
- **AND** it requires the formal Development relation, appropriate Issue scope and applicable evidence; Refs/Closes text is supplemental

## ADDED Requirements

### Requirement: Managed open Issues use one canonical status label

Managed open issues SHALL use exactly one of status:backlog, status:planning, status:spec-review, status:ready, status:implementing, status:review or status:approved. The blocked label, priority and optional area/risk labels SHALL be orthogonal. blocked SHALL preserve the existing lifecycle status and suppress automated handoffs. Closed Issue state/reason is terminal and no status:done is required. PRs SHALL NOT maintain competing status labels.

#### Scenario: An issue has two statuses or no canonical status
- **WHEN** reconciliation detects inconsistent or missing status on a managed open issue
- **THEN** dispatch SHALL be suppressed and the inconsistency reported
- **AND** state SHALL be repaired only using verified evidence and authorized writes

#### Scenario: A design is approved
- **WHEN** an owner-approved specification PR is merged to the default branch or an explicit no-spec waiver is recorded
- **THEN** the issue MAY move to status:ready for the authorized scope
- **AND** no deployment, final merge or closure is authorized solely by that event

#### Scenario: Work is blocked or reopened
- **WHEN** authorization, dependencies, quota or evidence prevents progress
- **THEN** blocked SHALL be applied alongside the existing status:* label, with the reason and resolution criteria recorded
- **AND** automated dispatch, correction, review handoff and merge execution SHALL stop
- **AND** removing blocked SHALL require authorized resolution and fresh evidence; removal alone SHALL NOT authorize dispatch or merge
- **WHEN** a closed issue is reopened
- **THEN** it defaults to backlog unless evidence supports another authorized stage

### Requirement: Native PR evidence determines readiness and completion

OpenSpec/normative specification PRs SHALL classify as spec; ordinary implementation/delivery PRs SHALL classify as implementation. The two labels SHALL be mutually exclusive. Bot, routine maintenance and non-normative documentation PRs MAY omit both only after authorized triage records an exception and reason. Exceptions SHALL retain formal Development links, applicable review/checks and explicit owner merge authorization, and SHALL NOT receive automated spec/implementation dispatch or automatic merge. Draft/ready, review decisions, required checks, mergeability, deployment evidence and latest SHA SHALL determine the next transition. Specification PRs SHALL formally link to a scoped specification Issue, and implementation PRs SHALL formally link to scoped delivery Issues. If merging can close the linked Issue before broader acceptance, the broader work SHALL be tracked separately; the native Development relation SHALL NOT be removed as a workaround. A merged implementation SHALL NOT be treated as fully accepted when outstanding criteria remain.

#### Scenario: A bot or routine non-normative PR is a classification exception
- **WHEN** authorized triage records the classification exception and reason in GitHub
- **THEN** spec and implementation labels MAY both be absent
- **AND** formal Development relation, applicable checks/review and explicit owner merge authorization SHALL still be required
- **AND** the router SHALL NOT dispatch spec/implementation agents or automatically merge the PR

#### Scenario: A PR lacks a formal Development relation
- **WHEN** a governed PR has only a body reference, branch naming convention, or timeline cross-reference, or lacks a verified native Issue relationship
- **THEN** the workflow SHALL block readiness/dispatch/merge and require the native Development relation
- **AND** it SHALL verify the association in both directions via GitHub UI or API after opening the PR

#### Scenario: Scope requires separate specification and delivery PRs
- **WHEN** an independently merged PR can automatically close its linked Issue before broader work is accepted
- **THEN** each PR SHALL retain its formal Development relation to an appropriately scoped Issue
- **AND** wider implementation, deployment or acceptance SHALL remain tracked in a separate open Issue
- **AND** the workflow SHALL NOT detach a Development relation as an alternative to appropriate scope

#### Scenario: A head SHA changes after review
- **WHEN** an implementation PR receives a new head commit
- **THEN** prior SHA-bound review/merge authorization SHALL be invalidated
- **AND** required checks and independent review SHALL be re-evaluated

#### Scenario: Merge is not final acceptance
- **WHEN** an implementation PR merges and operational validation remains
- **THEN** the separate broader or verification Issue remains open for acceptance
- **AND** the final decision requires evidence and authorized closure

### Requirement: Project is a derived view

Project Status SHALL project the Issue's canonical status and native state, using the mapping in design.md; blocked SHALL NOT change the projected stage. Issue priority:P0–P3 labels SHALL be the sole canonical priority source (at most one; none means untriaged). When enabled, Project Priority SHALL be projected one-way from the verified Issue label. P0–P2 map directly; P3 and unassigned clear the field until a separately authorized P3 option is available. Project edits SHALL NOT write back to Issue labels or authorize agent actions; mismatches, ambiguous priority and unavailable access SHALL be reported without guessing.

#### Scenario: An open issue is shown as Done
- **WHEN** a Project status conflicts with native Issue state and the canonical label
- **THEN** the projector SHALL derive the correct status or report missing evidence
- **AND** it SHALL NOT close the issue merely because the Project shows Done

#### Scenario: Project Priority is changed or an Issue has conflicting priority labels
- **WHEN** a Project edit disagrees with the Issue priority or multiple priority labels exist
- **THEN** the projector SHALL NOT modify Issue labels from Project edits
- **AND** a verified single priority MAY be projected back to Project; ambiguity SHALL be reported for authorized Issue triage
- **AND** priority edits SHALL NOT trigger execution

### Requirement: AI handoffs enforce role and approval boundaries

A GitHub event SHALL trigger only a verified eligible action. Firstsun PM SHALL remain read-only; coding workers and Engineering Executor SHALL act only within approved scope and least privilege; independent reviewers SHALL NOT self-approve implementation. Owner or explicitly delegated authorized identity SHALL approve exact-SHA merges and separate production changes. Notifications SHALL NOT grant authority. Before automated dispatch or merge execution, the router SHALL re-read the linked Issue status and blocked label, PR classification and Development relation; a blocker or classification exception SHALL suppress automated handoff/merge.

#### Scenario: A label requests execution without approval
- **WHEN** status:ready or status:approved is added by an unauthorized actor or lacks verified scope/approval evidence
- **THEN** the router SHALL NOT dispatch or merge
- **AND** it SHALL record a safe blocker or report the discrepancy

#### Scenario: A privileged action is requested
- **WHEN** a proposed action would deploy, apply, expose resources or touch secrets
- **THEN** it SHALL require separate explicit scoped authorization and established execution gates
- **AND** label changes SHALL NOT bypass those gates

### Requirement: Event routing is authenticated, idempotent and bounded

The router SHALL authenticate events, allowlist eligible sources and actors, re-read current GitHub state, serialize actions per work item and deduplicate deliveries/equivalent actions. GitHub SHALL remain the authoritative task store; no separate status database SHALL be required. Notifications SHALL be sanitized. Automated fix/review cycles SHALL stop at three rounds unless owner explicitly approves a new cycle.

#### Scenario: Multiple label events or duplicate deliveries arrive
- **WHEN** multiple labels are changed or deliveries replay/out of order
- **THEN** the router SHALL reconcile the final verified state and execute at most one eligible handoff per scope revision/head SHA
- **AND** transient or untrusted events SHALL NOT authorize dispatch

#### Scenario: Review or transport fails repeatedly
- **WHEN** correction budget is exhausted, an event outcome is uncertain or transport/auth is unavailable
- **THEN** automation SHALL pause, report/record blocker and request owner decision
- **AND** read-only reconciliation SHALL detect missed events without duplicate actions

### Requirement: Migration is additive, scoped and reversible

Before changing live label or routing state, the migration SHALL audit existing consumers, ownership and historical usage, document a rollback, and obtain separate owner approval for a pilot and rollout. Archived repos SHALL be excluded. Legacy labels SHALL NOT be deleted until consumers have migrated.

#### Scenario: A migration candidate is ambiguous
- **WHEN** old labels conflict or acceptance evidence is incomplete
- **THEN** the migration SHALL flag the issue for triage rather than assigning an execution-ready state
- **AND** no archived repository or runner-label set SHALL be modified by the migration
