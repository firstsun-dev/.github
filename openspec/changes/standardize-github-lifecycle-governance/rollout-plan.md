# Rollout plan: GitHub lifecycle governance

> **Status: proposal. Execution is NOT authorized.** Approving or merging the specification PR does not authorize any stage below. Each stage needs its own recorded owner decision in the dedicated rollout Issue (to be created after specification approval; #117 covers only the specification). Work the owner has already approved separately is listed in section 1.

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
| Label and Project disagreement | Checked `blog`, `.github`, `infra-config`, `windmill-flows`: 4 open Issues have a priority label that differs from Project Priority; 3 open Issues show Project Done | The label wins (D4); snapshot Project values before projection |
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
3. **Review records and the Orchestrator identity come before automation.** Reviewers share the author's account, so GitHub cannot enforce review independence. The record format must work first, and the Orchestrator still needs its own least-privilege identity (`infra-config` #520).
4. **Labels, then projection, then dispatch.** Each depends on the earlier one being correct. Dispatch is a separate authorization.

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
- **Acceptance:** independent review of the exact SHA; owner approval and merge; #117 closes natively; a rollout Issue is open.
- **Rollback:** revert the documentation PR.

### Stage 1 — Complete inventory and foundation design
- **Entry:** Stage 0 accepted.
- **Acceptance:** every "Not verified" item above is resolved or accepted by the owner; label definitions, usage and owners are recorded per repository; implementation PRs for the foundation exist but are not applied.
- **Rollback:** none needed; read-only and drafts.

### Stage 2 — Pilot metadata, manual operation (A, then B)
- **Entry:** the six missing `status:*` labels are authorized and created; reviewed dry-run diff; metadata snapshot of labels, Issue labels/Types and Project values, with a tested restore; pilot Project ready; PM skill change limited to enrolled repositories; a complete independent AI review record has been produced and checked (D1); label definitions are in Terraform with a plan that deletes nothing (D2).
- **Acceptance, per pilot repository:**
  - 100% of open Issues have exactly one status, at most one priority and a recorded work kind.
  - At least one specification, one delivery, one exception and one verification Issue complete their lifecycle manually.
  - 100% of pilot PRs report the relation in both directions; a text-only PR is shown to be held.
  - A push after approval, a blocked Issue and an unmerged closure each give the specified result.
  - Every merge has an owner decision and an independent review record for the merged SHA.
  - No unexpected Issue closure, deployment or change outside the repository.
- **Rollback:** restore the snapshot, remove only labels added by the pilot (not the five that existed before it), restore local templates, end enrollment.

### Stage 3 — Projection and shadow routing (pilot repositories only)
- **Entry:** Stage 2 accepted; Auto-close issue disabled on the target board (D3); other built-in workflows and the date automation settled on the target board; signed Issue/PR label ingress approved; D9–D12 answered; reconciler identity cannot merge or deploy.
- **Acceptance:** 14 consecutive days with no unexplained projection mismatch; a manual Project edit never changes an Issue; replayed, reordered, unsigned, unauthorized, fork and stale-SHA events all produce the expected shadow decision; only allowlisted signals notify; nothing is dispatched.
- **Rollback:** disable projector and ingress; restore Project values from the snapshot.

### Stage 4 — Limited dispatch (pilot repositories only)
- **Entry:** Stage 3 accepted; role credentials are isolated; duplicate-session suppression and pause are demonstrated; a kill switch is tested.
- **Acceptance:** one session at most per eligible action; removing `blocked` alone starts nothing; the third failed correction stops; uncertain launch does not retry; no session can merge or deploy.
- **Rollback:** kill switch, reconcile running sessions, continue manually as in Stage 2. Never re-run completed actions.

### Stage 5 — Batches 1 to 5
- **Entry, per batch:** owner names the repositories; per-repository diff, snapshot, merge effect and responsible owner are recorded; no open incident from the previous batch. Dispatch is opted into separately.
- **Acceptance, per batch:** Stage 2 metadata criteria hold; ambiguous Issues are listed and not dispatched; required CI checks behave as before; 7 days without unexpected closure or deployment.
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
| Terraform apply in `infra-config` | Separate approval of the reviewed plan |
| Webhook, GitHub App, credentials and Windmill deployment | Explicit production/security approval |
| Every merge | Recorded decision naming the PR and exact SHA; PM may execute it only for low-risk work |
| Enabling dispatch | Per repository, separate from enrollment |
| Deleting legacy labels | Per label after Stage 6 entry |

## 6. Owner decisions

### Decided on 2027-01-01

| ID | Subject | Decision |
| --- | --- | --- |
| D1 | Independent review and merge | A different AI reviews; no separate reviewer App or account. The result is a review record on the PR, not a native approval. The owner decides every merge. GitHub does not enforce this |
| D2 | Label definitions | Terraform in `infra-config`, one `github_issue_label` per label. `github_issue_labels` is prohibited because it deletes undeclared labels; the owner's own labels stay |
| D3 | Auto-close issue | Disable on both boards. Not yet done; needs authorization when the stage starts |
| D4 | Label and Project Priority differ | The label always wins, without case-by-case confirmation. Project data is not changed yet |
| D5 | Bot PRs need a linked Issue | During the pilot, create one scoped Issue per bot PR by hand; automate that after the pilot. No exemption from the Development relation |
| D6 | Outside contributors' Issues and PRs in public repositories | Exempt until accepted for work; the rules apply on acceptance |
| D7 | `status-page` and `Kavita` | Excluded from enrollment |
| D8 | Merging specs about authentication, permissions or production authority | Owner only, even when the PR is docs-only; PM does not execute these merges |

### Undecided

Recommendations are proposals, not adopted policy.

| ID | Decision | Options | Recommendation |
| --- | --- | --- | --- |
| D9 | New commit, draft change or retarget after review. The approval becomes invalid, but nothing notifies because the label is already present | (a) the periodic audit finds PRs whose current SHA lacks review; (b) PM removes and re-adds the label; (c) notify on new commits for PRs that carry the label | (a), with (b) when it is urgent; (c) widens the allowlist |
| D10 | Review submitted or dismissed is not on the allowlist, yet changes requested should return work to PM or Executor | (a) the reviewing session reports its result to Orchestrator, and the audit covers human reviews; (b) add review events; (c) PM hands off manually | (a); use (c) during the pilot |
| D11 | What the missed-event audit (#126) may do, now that it also covers ignored events | (a) report only; (b) pass findings to Orchestrator, which applies the normal gates; how often it runs | (a) during the pilot, then (b); daily at most at first. #126 excludes automatic dispatch, so (b) needs its own approval |
| D12 | A label added to a draft PR, and exception PRs that carry neither label, never lead to a review notification | (a) add the label only when the PR is ready, and PM handles exceptions manually; (b) also notify on ready_for_review | (a) |
| D13 | What the production check must prove, and what happens on failure | (a) the deployed commit contains the merge, and failure notifies the owner with no automatic redeploy or rollback; (b) check deployment status only | (a) |
| D14 | Production environment names differ | (a) keep a maintained list of names; (b) standardize on one name | (a) now; (b) only when a repository changes its deployment anyway |

D9–D12 gate Stage 3, and D13–D14 gate relying on the production check as acceptance evidence.
