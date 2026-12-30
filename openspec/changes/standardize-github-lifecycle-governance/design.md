# Design: GitHub lifecycle governance

## Authority and invariants

An issue is the work item; every governed PR SHALL have a formal native GitHub Development relation to its scoped Issue. Text references are supplemental, not an alternative. A broader work item may track several independently mergeable child Issues. On every managed open Issue exactly one status label is desired. During migration an unlabeled or conflicting issue is unclassified: report, do not dispatch. Native Issue closed state/reason is terminal; closed issues need no status label. A reopened issue starts in backlog unless an authorized reconciliation proves a later stage. A Project entry is optional and never an authorization source. No status labels on PRs.

### Canonical label dictionary

| Label | Applies to | Color (hex) | Semantics |
| --- | --- | --- | --- |
| status:backlog | Issue | 6e7781 | Not selected for work |
| status:planning | Issue | 1d76db | Requirement / design being prepared |
| status:spec-review | Issue | 8250df | Spec ready for owner review |
| status:ready | Issue | 0e8a16 | Approved scope ready for dispatch |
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

Use exactly zero or one of priority:P0–P3; absence means untriaged, not P3. Issue priority labels are the sole canonical priority source; Project Priority is a read-only projection written only from verified Issue labels. `security` is canonical (migrate `area:security` if applicable); technical labels are orthogonal and optional. OpenSpec/normative specification PRs MUST use spec; ordinary implementation/delivery PRs MUST use implementation. They are mutually exclusive. Bot, routine maintenance and non-normative documentation PRs may omit both after explicit authorized triage records the exception and reason in GitHub. Documentation/dependencies/security/breaking-change may coexist. An exception is classification-only: it never waives the Development relation, applicable review/checks or explicit owner merge authorization, and does not dispatch the spec/implementation agent flow or receive automatic merge. Unclassified or conflicting non-exempt PRs are flagged and blocked from governed handoffs until triaged. PRs have no Issue Type; `bug`/`enhancement` may remain for existing PR classification or compatibility, but are not workflow triggers. New Issue Type assignments map bug -> Bug, enhancement/feature -> Feature, task/quick task -> Task; enhancement is a refinement of existing capability, not a separate type. Never infer from title alone where ambiguous.

### Lifecycle transition table

| From | To | Evidence / initiator | Handoff |
| --- | --- | --- | --- |
| Creation / reopen | backlog | Authorized triage, current native state open | PM notified as needed (no job by default) |
| backlog | planning | Owner selects scope | Firstsun PM prepares proposal / acceptance criteria read-only |
| planning | spec-review | Spec PR formally Development-linked to its scoped specification Issue and ready for review; complete scope and criteria | PM reviews; owner decides |
| spec-review | planning | Owner requests design changes or closes unmerged spec | Executor updates spec on owner direction; PM advises |
| spec-review | ready | Owner-approved spec PR merged into default branch; verify formal relation on the specification Issue, then transition the separate implementation Issue | Engineering Executor eligible for dispatch |
| planning | ready | Explicit documented owner no-spec waiver for bounded work | Engineering Executor eligible for dispatch |
| ready | implementing | Authorized dispatch succeeds; scope, quota, linked branch and active work verified | Coding worker implements |
| implementing | review | Linked implementation PR ready (not draft); review/check evidence tied to head SHA | Independent reviewer; PM accepts result |
| review | implementing | Changes requested, actionable CI failure or failed acceptance | Executor corrects; bounded rounds |
| review | approved | Latest implementation head reviewed, required checks passed, acceptance criteria met (or explicit documented exception), owner grants merge authorization for exact SHA | Executor may merge only within approval |
| approved | review / implementing | New commits, stale approval, failed/revoked gate | Invalidate approval, re-review / correct |
| approved | closed (completed) | Approved implementation merged and all applicable acceptance fulfilled | Owner-authorized close; notify |
| approved | review | Implementation merged but broader deployment/acceptance remains | Continue review in the separate broader/verification Issue; merge closes only the scoped delivery Issue |
| review | closed (completed) | All required post-merge acceptance/deployment evidence recorded and owner-authorized closure | Notify |
| Any open stage | Same stage + blocked | Unsafe action, missing authority, conflicting evidence, quota/attempt limit, dependency or unavailable integration | Preserve status; record reason, resolution criteria and required decision in Issue; suppress automated work |
| Any stage + blocked | Same or independently verified valid stage, remove blocked | Authorized resolution; fresh evidence and approval revalidated | No dispatch/merge on removal alone; re-evaluate ordinary gates |
| Any open | closed (duplicate / not planned) | Owner decision; preserve remaining scope on retained issue if duplicate | No dispatch |

The blocked label is orthogonal to the single status:* label. While blocked, suppress automated dispatch, correction, review handoff and merge execution; allow read-only investigation, notifications, and authorized resolution. Removing blocked requires independently verified resolution and fresh authorization; removal alone never restarts work. An approved label is a derived handoff, not an approval token. Spec PR merge authorizes only the agreed implementation scope, not production changes. Ordinary owner-authorized task implementation still requires final merge approval; narrow exception (e.g. low-risk presentation changes) must be explicit, auditable and bounded, never inferred from label. PR merged or CI green alone does not prove deployment or user acceptance.

### Mandatory native Development relation

Every specification, implementation, documentation or other governed PR MUST be formally linked to an Issue through GitHub Development relation. Create the Issue before the branch; prefer gh issue develop for the branch. After opening the PR, verify the native bidirectional association on Issue and PR (GitHub Development UI or GraphQL closedByPullRequestsReferences / closingIssuesReferences). A body Refs/Closes mention, issue number in a branch name, or timeline cross-reference alone does not satisfy this gate. If permissions or tooling cannot establish the formal relation, block handoff and report the problem. Never silently detach the relation to avoid automatic closure.

GitHub can close an Issue when a linked PR merges to the default branch, even when the text says Refs. Design Issue scope around that native behavior: spec PRs link a scoped specification Issue; implementation PRs link their own delivery Issue; any wider epic, remaining rollout or post-merge verification has a separate open Issue (native parent/sub-issue where available, plus explicit cross-references). For multiple independently mergeable PRs, split into scoped delivery Issues when necessary so an early merge cannot close unfinished work. Keep the formal Development relation on each PR. If a scope mismatch is found, block merge until the owner confirms the scope and linked Issue structure; never unlink and fall back to text only. Use qualified references for cross-repo context, but still require a supported formal relation to at least one scoped Issue.



### Project projection

Observed Project #6 Status values: Backlog / Ready / In progress / In review / Done. Reuse them; no new column required.

| Issue | Project Status |
| --- | --- |
| status:backlog | Backlog |
| status:planning, status:implementing | In progress |
| status:spec-review, status:review, status:approved | In review |
| status:ready | Ready |
| closed | Done (native state reason distinguishes completed/duplicate/not planned) |

Labels are canonical for workflow, native Issue state wins for closed/reopened. A blocked Issue retains the Project Status derived from its status:* label; show blocked independently in views/filters, never change the Status column just because it is blocked. One-way sync only, Issue → Project; Project edits never write back to Issue labels or dispatch; reconcile mismatches and report permissions failures.

Issue priority labels are the only write authority for priority. Authorized triage changes the Issue label; the projector reads the latest canonical label and writes the Project Priority field, never the reverse. Project #6 currently supports P0/P1/P2: map matching P0–P2, clear the field for unassigned priority and for P3 until a separately approved P3 field option exists (P3 remains canonical on the Issue). If projection is disabled or access is unavailable, report drift/gaps; multiple priority labels are ambiguous and require triage, not a guess. No Project membership is also valid; do not auto-add every repo before opt-in.

## Roles, permissions and approval

| Role | Responsibility | GitHub/runtime boundary |
| --- | --- | --- |
| Owner | Decide priority, approve spec and exact-SHA merge, production actions, exceptional closure | Explicit authenticated approval recorded in GitHub; revocable |
| Firstsun PM | Requirements, planning, OpenSpec review, evidence/acceptance, recommendations | Read-only GitHub and infrastructure; no create/edit, dispatch, merge, apply/deploy |
| Engineering Executor | Open/update linked issue/branch/PR and implement approved work, coordinate coding workers, write evidence | Least-privilege scoped writing; may execute approved merge only after independent review, checks and owner gate; deployment only separately authorized |
| Coding worker | Implement/test in isolated branch/session | No self-approval, no unrelated repos, no direct default-branch writes, no production mutation |
| Independent reviewer | Review exact SHA, request changes, verify evidence | Read diff/checks, submit review with scoped identity if authorized; no implementation self-approval |
| Dot / coordinator | Read status, notify, remind and recommend next handoff | No state writes, merge or privileged execution; no requirement to use one vendor |
| Event router / GitHub Actions | Validate/routable events, sync label/Project via authorized identity, run existing CI | No autonomous authority elevation; existing CI/CD and separate production approval gates preserved |

Agents cannot use a prompt, issue body, email, label or untrusted PR content to grant themselves permissions. Owner approval may be a trusted native review/merge or explicit authenticated GitHub comment/decision referencing action, target and SHA; validate actor identity and current authorization, not display name. If authorization or identity is unavailable fail closed. Spec author and reviewer should be independent. On conflicting past proposals, the stricter owner approval and PM read-only roles are the proposed contract.

## Trigger and event routing

A transport (organization webhook to a Windmill router, or an equivalent GitHub app/Actions adapter) is replaceable. All actions derive from canonical GitHub reads; use verified API calls rather than message contents. Dispatch means request eligible work, not automatic permission to launch every job.

| GitHub event / verified condition | Destination / action |
| --- | --- |
| issues.opened / reopened / assigned | Triage; notify PM, do not dispatch by default |
| issues.labeled: status:planning | PM planning request if authorized |
| pull_request.opened / ready_for_review (spec) | PM spec review, notify owner pending approval |
| pull_request.closed (merged, spec; verified owner scope/merge and native Development link) | Scoped specification Issue can close; validate separate implementation Issue and evaluate status:ready → Executor; do not close broader work |
| issues.labeled: status:ready | Executor eligibility check; one dispatch per approved scope revision, only if not blocked |
| issues.labeled / unlabeled: blocked | Re-read Issue; when blocked pause automated handoffs; when removed validate resolution and current gates, never dispatch/merge solely on removal |
| issues.labeled / unlabeled: priority:P0–P3 | Reconcile validated Issue priority to Project only; no agent dispatch |
| pull_request.opened / updated (approved classification exception) | Manual/authorized triage and normal review/checks; no spec/implementation dispatch or automatic merge |
| pull_request.opened / ready_for_review / synchronize (implementation) | Re-read head SHA, when non-draft and ready request independent review; synchronize invalidates stale approvals |
| pull_request_review.submitted (changes_requested) | Executor fix request; increment review round once per distinct reviewed SHA/decision |
| check_run.completed / check_suite.completed / workflow_run.completed | Re-read required checks for current SHA; actionable failure → Executor; successful gate + review → PM acceptance / owner approval request |
| pull_request_review.submitted (approved) | Re-read latest review, CI, conflicts and owner authorization; never merge on event alone |
| Authorized owner approval, all gates satisfied | status:approved; Executor may execute approved exact-SHA merge |
| pull_request.closed (merged, implementation) | Verify scoped delivery criteria and native closure; keep separate broader/verification Issue open in review/blocked until accepted |
| deployment_status (success/failure) | Verify correct environment and SHA; PM acceptance/owner close decision or blocked; notify coordinator |
| issues.unlabeled / edited / closed; Project item update | Reconcile only; no dispatch from transient/untrusted labels or Project edits |

Multiple label changes may produce multiple deliveries: process only final re-read state after coalescing. Before every agent dispatch or merge execution, re-read the linked Issue status and blocked label, and the PR classification and Development relation; a blocked Issue or classification exception cannot gain automatic dispatch/merge authority. Ignore bot feedback loops; use authenticated source identity, allowlisted repos, event types, action and actors. Validate webhook HMAC and delivery ID, reject stale/replayed or untrusted requests, scope credentials per recipient. Use transport-level short-lived dedupe/retry metadata, not another task/status database; durable idempotency uses GitHub-visible issue/PR/head SHA, existing execution references and explicit action evidence. Serialize per issue/PR, re-read state immediately before dispatch/write, suppress duplicate active sessions, allow retries only after verified safe failure. If delivery is uncertain, stop automatic retries that could duplicate mutations, reconcile GitHub and ask owner if needed.

Review once per distinct head SHA and gate; cap automatic correction at three rounds per approved work cycle (including repeated same finding; no endless restart). Missing CI or review is not pass. A stale SHA or changed scope resets relevant approval but never silently resets retry budget. Quota exhausted, unclear authorization, unknown agent delivery, or limit reached => blocked with reason and owner decision. Use existing periodic read-only lifecycle audit to detect missed events; recovery routes through same authorization/idempotency checks, not a second orchestrator.

Email/Slack/Dot notification may include only event kind, repo, issue/PR number, SHA, URL and sanitized summary. No secret values, tokens, private endpoints, raw prompts or untrusted commands. Do not assume email/API can wake an agent; verify each transport during pilot. GitHub remains authoritative if transport is offline.

## Legacy migration

Inventory definitions and current use (open and closed issues/PRs), existing issue types and Project fields, shared forms/template, CI filters, runner labels (distinct namespace; do not touch), Terraform-managed GitHub resources, bots, webhooks and agent prompts. Current shared forms use bug/enhancement; change them only after native Type availability and compatibility verified; PR template presently permits closing links; revise to require a verified formal Development relation and appropriately scoped Issue, with Refs/Closes only as supplementary text. Existing labels may be owned by infra-config or consumer tooling; coordinate with owner rather than creating drift.

| Legacy | Proposed action after audit |
| --- | --- |
| stage:spec | status:spec-review if linked ready spec PR; otherwise planning |
| stage:approved | status:ready only if owner-approved merged spec / waiver verified |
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
