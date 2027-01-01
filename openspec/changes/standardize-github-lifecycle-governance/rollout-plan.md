# Rollout plan: GitHub lifecycle governance

> **Status: proposal. Execution is NOT authorized.** Approving or merging the specification PR does not authorize any stage below. Each stage needs its own recorded owner decision in the dedicated rollout Issue (to be created after specification approval and before merge; #117 covers only the specification). Work the owner has already approved separately is listed in section 1.

This repository is public. Keep credentials, private endpoints and security weaknesses found during inventory out of this file; report them to the owner privately.

## 1. Preliminary inventory (read-only, 2027-01-01)

Method: GitHub API metadata and a search of each default branch. This does not complete Phase 1 in [tasks.md](./tasks.md).

There are 33 non-archived repositories, 3 of them empty (`firstsun-core`, `git-files-sync-e2e`, `kestra-flows`). Excluded as archived: `anas-mcp`, `firstsun-bot`, `general-workflows`, `obsidian-releases`.

Already done with separate owner approval, outside this rollout:

- The labels `status:planning`, `status:ready`, `blocked`, `spec` and `implementation` exist in all 33 repositories with the dictionary colors. Existing labels were not changed. Their notifications are not connected, and no repository is enrolled.
- Failed CI notifies a diagnosis-only automation that changes nothing (`infra-config` #523, #526; open work in #522).
- A read-only production deployment check after merge is configured with an Orca built-in event. It has not yet been triggered in practice.

| Surface | Evidence | Consequence |
| --- | --- | --- |
| Status labels | `status:planning` and `status:ready` in all 33; the other six canonical `status:*` and all legacy `stage:*` are absent | Remaining status labels are additive; a managed Issue cannot complete the lifecycle until they exist |
| `blocked`, `spec`, `implementation` | In all 33, including `status-page` and `Kavita` | Definitions only; both stay excluded (D7) |
| Priority labels | Some of `priority:P0`–`P3` exist in `blog`, `.github`, `heaven-www`, `git-files-sync`, `infra-config`, `innovation-apps`, `skills`, `watermark-bucket-uploader`, `code-insights`; all use color `ededed`, not the dictionary colors | Reconcile existing definitions; do not recreate |
| Label and Project disagreement | Checked `blog`, `.github`, `infra-config`, `windmill-flows`: 4 open Issues have a priority label that differs from Project Priority; 3 open Issues show Project Done | One-time priority migration before projection (D4) |
| Issue Type | Task, Bug and Feature are enabled for the organization; no form sets `type` | Forms can adopt Issue Type |
| Shared forms and PR template | `.github`: `.github/ISSUE_TEMPLATE/*.yml`, `.github/PULL_REQUEST_TEMPLATE.md` (`Closes #123` prompt) | Defaults for every repository without its own; changing them is an organization-wide change, not a pilot |
| Local forms and PR templates | `blog`, `code-insights`, `Kavita` (forms and PR template); `status-page` (forms only) | Need separate changes; shared changes do not reach them |
| Labels written by automation | Dependabot `dependencies`, `github-actions` in 15 repositories (`.github/dependabot.yml`); `skills` `.github/workflows/update-external-skills.yml` writes `automated`, `external-skills` | Keep these labels; bot PRs need an exception and a linked Issue |
| Workflows triggered by labels | None found in `.github/workflows` | No CI filter migration known |
| Terraform | `infra-config` `terraform/github/` manages repository settings, not labels, Projects, webhooks or rulesets. Every non-archived repository except `Kavita` is in `inventory.tf` | Terraform will own label definitions (D2); the five labels created directly must be imported |
| Projects | #6 (235 items) and #9 (35 items), same Status and Priority options; six built-in workflows enabled on each, including Auto-close issue | Conflicts with one-way projection |
| Project webhook consumer | `infra-config` `windmill/f/infra/github/project_dates.py` writes dates and effort on Status edits | Projection triggers it |
| Event ingress | The Orca organization webhook subscribes only to `workflow_run` (`infra-config` #526). Two older webhooks serve `projects_v2_item` and `push`/`repository` | No Issue or PR label events are delivered yet |
| PM skill | `skills` `custom/basic/firstsun-pm/SKILL.md` makes the Project board the source of priority and status (line 13), lets small changes skip an Issue (19–21), offers only P0–P2 (72) and uses `Refs` for partial delivery (113) | Contradicts this contract; agents follow it in every repository |
| Agent instructions naming a board for priority/status | `AGENTS.md` and/or `CLAUDE.md` in `ai-governance`, `blog`, `git-files-sync`, `heaven-www`, `infra-config`, `innovation-apps`, `meeting-drowsiness`, `skills`, `watermark-bucket-uploader` | Update at enrollment |
| Development relation today | Among the last 30 merged PRs (or all, if fewer): `.github` 0/30, `innovation-apps` 1/30, `blog` 7/30, `infra-config` 8/30; none of the 6 Dependabot PRs in the 17-repository sample was linked | Large change in practice, especially for bots |
| Independent approval | Native approving reviews are not yet part of the usual flow | Use AI review records on the PR (D1) |
| Server-side enforcement | GitHub Free does not offer rulesets for private repositories | Private repositories need compensating controls |

Not verified: targets of built-in Project workflows (not exposed by the API), live configuration and permissions of installed GitHub Apps, provider quota interfaces, prompts installed outside Git, labels on closed Issues/PRs, and deployment side effects in every repository.

## 2. Constraints that decide the order

1. **Shared forms, the PM skill and Project workflows are global.** They cannot be piloted per repository by editing them in place. Pilot with repository-local templates, skill text that applies only to enrolled repositories, and a separate pilot Project.
2. **Repositories that deploy on merge come late.** Merging there is an owner-only production action, so PM cannot execute a merge there.
3. **Review records and the Orchestrator identity come before automation.** Reviewers share the author's account, so GitHub cannot enforce review independence. Reviews by a different AI vendor and their records must work first, and the Orchestrator still needs its own least-privilege identity (`infra-config` #520).
4. **Labels, then priority migration, then projection, then dispatch.** Each depends on the earlier one being correct. Dispatch is a separate authorization.

## 3. Repository order

| Order | Repositories | Reason | Depends on |
| --- | --- | --- | --- |
| Foundation (not enrollment) | `infra-config` (label ownership, webhook consumer, identities), `skills` (PM skill), `.github` (contract) | They own what every later batch uses | Stage 0 |
| Pilot A | `ai-governance` | Private, so it tests compensating controls; 2 open Issues; workflows only verify; no deployment workflow found | Foundation |
| Pilot B | `skills` | Public; 2 open Issues; has an automated PR, so it tests exceptions. A merge touching `custom/`, `external/` or `gem/` syncs to Google Drive, so pilot PRs must avoid those paths or be owner-merged | Pilot A accepted |
| Batch 1 | `.github`, `codegraph-service`, `content-core` | Shared forms/template become organization-wide here. `.github` has consumers on `@main`, so workflow/action merges stay owner-only | Both pilots accepted |
| Batch 2 | `git-files-sync`, `watermark-bucket-uploader`, `obsidian-plugin-template`, `code-insights` | Public plugins/tools with external authors and release automation | Batch 1; outside contributions follow D6 |
| Batch 3 | `blog`, `innovation-apps`, `news-getter`, `windmill-flows`, `books-mgmt`, `heaven-video-summary`, `my-apple-health` | Deployment or data synchronization; verify the merge effect of each first | Batch 1 |
| Batch 4 | `heaven-www`, `heaven-monorepo` | Separate board #9; production delivery | Batch 3; board #9 settled |
| Batch 5 | `infra-config` | Most open Issues (26) and highest production risk | All earlier batches |
| Enroll only on request | `agent-mcp`, `grafana-mcp`, `kilo-plugin-smart-web`, `kaggle-workbench`, `meeting-drowsiness`, `wordpress-plugins`, `obsidian-sync-test`, `cf-v2-scratch-caller`, `cf-v2-fork-canary`, and the 3 empty repositories | No open Issues | Owner request |
| Excluded (D7) | `status-page`, `Kavita` | Upptime uses Issues and the `status` label as incident data; `Kavita` is a fork with Issues disabled | None |

## 4. Stages and gates

Every stage also requires the previous stage's evidence in the rollout Issue and a recorded owner authorization for that stage.

### Stage 0 — Specification
- **Entry:** strict OpenSpec validation and PR checks pass.
- **Acceptance:** independent review of the exact SHA; owner approval and merge; a rollout Issue is opened before the merge; #117 closes natively.
- **Rollback:** revert the documentation PR.

### Stage 1 — Complete inventory and foundation design
- **Entry:** Stage 0 accepted.
- **Acceptance:** every "Not verified" item above is resolved or accepted by the owner; label definitions, usage and owners are recorded per repository; implementation PRs for the foundation exist but are not applied.
- **Rollback:** none needed; read-only and drafts.

### Stage 2 — Pilot metadata, manual operation (A, then B)
- **Entry:** the missing `status:*` and `priority:*` labels are authorized and created; reviewed dry-run diff; metadata snapshot of labels, Issue labels/Types and Project values, with a tested restore; pilot Project ready; PM skill change limited to enrolled repositories; a complete review record from a different AI vendor has been produced and checked (D1); label definitions are in Terraform with a plan that deletes nothing (D2).
- **Acceptance, per pilot repository:**
  - 100% of managed Issues (accepted outside Issues included, unaccepted ones excluded) have exactly one status, at most one priority and a recorded work kind.
  - The priority migration is complete, every added label is recorded and no Project value was cleared (D4).
  - Nothing was written to an unaccepted outside Issue or PR: a comparison with the snapshot shows no change to labels, Type, relation or Project values. If the pilot has none, verify this in the first Batch 2 repository that does, before its backfill is accepted.
  - At least one specification, one delivery, one exception and one verification Issue complete their lifecycle manually.
  - 100% of governed pilot PRs report the relation in both directions; a text-only PR is shown to be held.
  - Retargeting a reviewed PR without a new commit invalidates its review, also after returning to the original base; a normal advance of the same base does not. Rewriting the same base so that the recorded base SHA leaves its history raises the gate revision once and invalidates the review; test this on a disposable branch, never on a default branch.
  - The production check reports "not applicable" with a recorded reason, because the pilots have no production deployment.
  - A push after approval, a blocked Issue and an unmerged closure each give the specified result.
  - Every merge has an owner decision and an independent review record for the merged SHA.
  - No unexpected Issue closure, deployment or change outside the repository.
- **Rollback:** restore the snapshot, remove only labels added by the pilot (not the five that existed before it), restore local templates, end enrollment.

### Stage 3 — Projection and shadow routing (pilot repositories only)
- **Entry:** Stage 2 accepted; Auto-close issue disabled on the target board (D3); other built-in workflows and the date automation settled on the target board; signed Issue/PR label ingress approved; the audit design (#126) is approved as report-only (D11); reconciler identity cannot merge or deploy.
- **Acceptance:** 14 consecutive days with no unexplained projection mismatch; a manual Project edit never changes an Issue; replayed, reordered, unsigned, unauthorized, fork and stale-SHA events all produce the expected shadow decision; replaying one review event yields one shadow dispatch decision; after a base rewrite the new gate revision yields exactly one more, also when that event is replayed; a normal base advance raises no revision and yields no new decision; only allowlisted signals notify; nothing is dispatched.
- **Rollback:** disable projector and ingress; restore Project values from the snapshot.

### Stage 4 — Limited dispatch (pilot repositories only)
- **Entry:** Stage 3 accepted; role credentials are isolated; duplicate-session suppression and pause are demonstrated; a kill switch is tested.
- **Acceptance:** one session at most per eligible action, with the Stage 3 replay and base-rewrite cases repeated against real dispatch; removing `blocked` alone starts nothing; the third failed correction stops; uncertain launch does not retry; no dispatched session can merge or deploy.
- **Rollback:** kill switch, reconcile running sessions, continue manually as in Stage 2. Never re-run completed actions.

### Stage 5 — Batches 1 to 5
- **Entry, per batch:** owner names the repositories; per-repository diff, snapshot, merge effect (whether and when a merge deploys to production) and responsible owner are recorded; no open incident from the previous batch. Dispatch is opted into separately.
- **Acceptance, per batch:** Stage 2 metadata criteria hold; ambiguous Issues are listed and not dispatched; required CI checks behave as before; in a batch with production deployments, one real merge is checked to a passed result, and pending, failed, timed-out and approval-waiting cases are verified from recorded or simulated data without causing a production failure; 7 days without unexpected closure or deployment.
- **Rollback:** per repository as in Stage 2. Shared forms/template are reverted by PR, which affects every repository using the defaults.

### Stage 6 — Retirement and close-out
- **Entry:** all approved batches accepted; no consumer of the label in code, prompts, saved views or history that matters.
- **Acceptance:** legacy labels removed only where approved; lifecycle audit recorded; capability spec updated and change archived; rollout Issue closed by an authorized person.
- **Rollback:** recreate definitions and assignments from the snapshot.

The 14-day, 7-day and one-per-type figures are proposals the owner can change when authorizing the stage.

## 5. Required authorizations

| Action | Needed from the owner |
| --- | --- |
| Specification approval and merge | Exact-SHA decision on #118 |
| Label, Issue Type and template writes | Named repositories and reviewed diff. Given on 2027-01-01 only for creating the five labels |
| Connecting label notifications | Separate change to the webhook subscription and receiver |
| Board workflow or field changes, pilot Project creation | Per board; affects every repository on it |
| One-time priority migration | Named repositories and reviewed dry-run |
| Starting the audit (#126), and later letting it pass findings to Orchestrator | Two separate approvals |
| Timed check for deployments that never finish | Approval of the time limit (60 minutes proposed) and of the check itself, before Batch 3 |
| Terraform apply in `infra-config` | Separate approval of the reviewed plan |
| Webhook, GitHub App, credentials and Windmill deployment | Explicit production/security approval |
| Every merge | Recorded decision naming the PR and exact SHA; PM may execute it only for low-risk work |
| Enabling dispatch | Per repository, separate from enrollment |
| Deleting legacy labels | Per label after Stage 6 entry |

## 6. Owner decisions (2027-01-01)

| ID | Subject | Decision |
| --- | --- | --- |
| D1 | Independent review and merge | An AI from a different vendor reviews, selected and assigned by Orchestrator. If none is available, stop and notify the owner; never use the same vendor. No separate reviewer App or account. The result is a review record on the PR, not a native approval. The owner decides every merge; PM may execute low-risk ones, and the owner executes the rest. GitHub does not enforce this |
| D2 | Label definitions | Terraform in `infra-config`, one `github_issue_label` per label. `github_issue_labels` is prohibited because it deletes undeclared labels; the owner's own labels stay |
| D3 | Auto-close issue | Disable on both boards. Not yet done; needs authorization when the stage starts |
| D4 | Label and Project Priority differ | The label wins. If only the Project has a priority, add the matching label once, never clear it; afterwards the label is the only source. Undeterminable cases go to the owner. Not yet run |
| D5 | Bot PRs need a linked Issue | During the pilot, create one scoped Issue per bot PR by hand; automate that after the pilot. No exemption from the Development relation |
| D6 | Outside contributors' Issues and PRs in public repositories | Exempt until accepted for work; the rules apply on acceptance |
| D7 | `status-page` and `Kavita` | Excluded from enrollment |
| D8 | Merging specs about authentication, permissions or production authority | Owner only, even when the PR is docs-only; PM does not execute these merges |
| D9 | New commit, draft change, retarget or base rewrite after review | The periodic audit finds PRs with no valid review for the current head SHA, base branch and gate revision. When urgent, PM removes and re-adds the label |
| D10 | Review results do not notify | The reviewing session reports to Orchestrator, and the audit covers reviews by people. PM hands off manually during the pilot |
| D11 | What the audit (#126) may do | Report only during the pilot, at most daily at first. Passing findings to Orchestrator needs a later, separate approval |
| D12 | Draft and exception PRs | Add `spec` or `implementation` only when the PR is ready. PM handles exceptions manually |
| D13 | Production check | Confirm that the deployed commit contains the merge. On failure notify the owner; no automatic redeploy or rollback |
| D14 | Production environment names | Maintain a list of names. Standardize only when a repository changes its deployment anyway |

No owner decision blocks the specification. The time limit for the production check is a proposal (60 minutes) to approve before Batch 3. These decisions set policy; carrying them out still needs the authorizations in section 5.
