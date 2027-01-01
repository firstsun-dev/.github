# Rollout plan: GitHub lifecycle governance

> **Status: proposal. Execution is NOT authorized.** Approving or merging the specification PR does not authorize any stage below. Each stage needs its own recorded owner decision in the dedicated rollout Issue (to be created after specification approval; #117 covers only the specification).

This repository is public. Keep credentials, private endpoints and security weaknesses found during inventory out of this file; report them to the owner privately.

## 1. Preliminary inventory (read-only, 2027-01-01)

Method: GitHub API metadata and a search of each default branch. This does not complete Phase 1 in [tasks.md](./tasks.md).

There are 33 non-archived repositories, 3 of them empty (`firstsun-core`, `git-files-sync-e2e`, `kestra-flows`). Excluded as archived: `anas-mcp`, `firstsun-bot`, `general-workflows`, `obsidian-releases`.

| Surface | Evidence | Consequence |
| --- | --- | --- |
| Status labels | No `status:*` or `stage:*` label in any non-archived repository | Status labels are purely additive |
| Priority labels | Some of `priority:P0`–`P3` exist in `blog`, `.github`, `heaven-www`, `git-files-sync`, `infra-config`, `innovation-apps`, `skills`, `watermark-bucket-uploader`, `code-insights`; all use color `ededed`, not the dictionary colors | Reconcile existing definitions; do not recreate |
| Label and Project disagreement | Checked `blog`, `.github`, `infra-config`, `windmill-flows`: 4 open Issues have a priority label that differs from Project Priority; 3 open Issues show Project Done | One-time authorized triage before projection |
| Issue Type | Task, Bug and Feature are enabled for the organization; no form sets `type` | Forms can adopt Issue Type |
| Shared forms and PR template | `.github`: `.github/ISSUE_TEMPLATE/*.yml`, `.github/PULL_REQUEST_TEMPLATE.md` (`Closes #123` prompt) | Defaults for every repository without its own; changing them is an organization-wide change, not a pilot |
| Local forms and PR templates | `blog`, `code-insights`, `Kavita` (forms and PR template); `status-page` (forms only) | Need separate changes; shared changes do not reach them |
| Labels written by automation | Dependabot `dependencies`, `github-actions` in 15 repositories (`.github/dependabot.yml`); `skills` `.github/workflows/update-external-skills.yml` writes `automated`, `external-skills` | Keep these labels; bot PRs need an exception and a linked Issue |
| Workflows triggered by labels | None found in `.github/workflows` | No CI filter migration known |
| Terraform | `infra-config` `terraform/github/` manages repository settings, not labels, Projects, webhooks or rulesets. Every non-archived repository except `Kavita` is in `inventory.tf` | Label ownership is undecided |
| Projects | #6 (235 items) and #9 (35 items), same Status and Priority options; six built-in workflows enabled on each, including Auto-close issue | Conflicts with one-way projection |
| Project webhook consumer | `infra-config` `windmill/f/infra/github/project_dates.py` writes dates and effort on Status edits | Projection triggers it |
| Issue and PR event ingress | The two organization webhooks subscribe only to `projects_v2_item` and `push`/`repository` | Ingress for Issue/PR/review/check events does not exist yet |
| PM skill | `skills` `custom/basic/firstsun-pm/SKILL.md` makes the Project board the source of priority and status (line 13), lets small changes skip an Issue (19–21), offers only P0–P2 (72) and uses `Refs` for partial delivery (113) | Contradicts this contract; agents follow it in every repository |
| Agent instructions naming a board for priority/status | `AGENTS.md` and/or `CLAUDE.md` in `ai-governance`, `blog`, `git-files-sync`, `heaven-www`, `infra-config`, `innovation-apps`, `meeting-drowsiness`, `skills`, `watermark-bucket-uploader` | Update at enrollment |
| Development relation today | Among the last 30 merged PRs (or all, if fewer): `.github` 0/30, `innovation-apps` 1/30, `blog` 7/30, `infra-config` 8/30; none of the 6 Dependabot PRs in the 17-repository sample was linked | Large change in practice, especially for bots |
| Native approval today | No approved review in the last 30 merged PRs of any of those 17 repositories | Independent approval needs a distinct reviewer identity |
| Server-side enforcement | Rulesets return HTTP 403 on the sampled private repository; sampled public default branches are unprotected | Private repositories need compensating controls |

Not verified: targets of built-in Project workflows (not exposed by the API), live configuration and permissions of installed GitHub Apps, provider quota interfaces, prompts installed outside Git, labels on closed Issues/PRs, and deployment side effects in every repository.

## 2. Constraints that decide the order

1. **Shared forms, the PM skill and Project workflows are global.** They cannot be piloted per repository by editing them in place. Pilot with repository-local templates, skill text that applies only to enrolled repositories, and a separate pilot Project.
2. **Repositories that deploy on merge come late.** Merging there is an owner-only production action, so they cannot exercise PM low-risk merge.
3. **Identity comes before automation.** Roles that share one GitHub login cannot provide native independent approval or actor allowlisting.
4. **Labels, then projection, then dispatch.** Each depends on the earlier one being correct. Dispatch is a separate authorization.

## 3. Repository order

| Order | Repositories | Reason | Depends on |
| --- | --- | --- | --- |
| Foundation (not enrollment) | `infra-config` (label ownership, webhook consumer, identities), `skills` (PM skill), `.github` (contract) | They own what every later batch uses | Decisions D1–D5 |
| Pilot A | `ai-governance` | Private, so it tests compensating controls; 2 open Issues; workflows only verify; no deployment workflow found | Foundation |
| Pilot B | `skills` | Public; 2 open Issues; has an automated PR, so it tests exceptions. A merge touching `custom/`, `external/` or `gem/` syncs to Google Drive, so pilot PRs must avoid those paths or be owner-merged | Pilot A accepted |
| Batch 1 | `.github`, `codegraph-service`, `content-core` | Shared forms/template become organization-wide here. `.github` has consumers on `@main`, so workflow/action merges stay owner-only | Both pilots accepted |
| Batch 2 | `git-files-sync`, `watermark-bucket-uploader`, `obsidian-plugin-template`, `code-insights` | Public plugins/tools with external authors and release automation | D6; Batch 1 |
| Batch 3 | `blog`, `innovation-apps`, `news-getter`, `windmill-flows`, `books-mgmt`, `heaven-video-summary`, `my-apple-health` | Deployment or data synchronization; verify the merge effect of each first | Batch 1 |
| Batch 4 | `heaven-www`, `heaven-monorepo` | Separate board #9; production delivery | Batch 3; board #9 settled |
| Batch 5 | `infra-config` | Most open Issues (26) and highest production risk | All earlier batches |
| Enroll only on request | `agent-mcp`, `grafana-mcp`, `kilo-plugin-smart-web`, `kaggle-workbench`, `meeting-drowsiness`, `wordpress-plugins`, `obsidian-sync-test`, `cf-v2-scratch-caller`, `cf-v2-fork-canary`, and the 3 empty repositories | No open Issues | Owner request |
| Proposed exclusion | `status-page`, `Kavita` | Upptime uses Issues and the `status` label as incident data; `Kavita` is a fork with Issues disabled | D7 |

## 4. Stages and gates

Every stage also requires the previous stage's evidence in the rollout Issue and a recorded owner authorization for that stage.

### Stage 0 — Specification
- **Entry:** strict OpenSpec validation and PR checks pass.
- **Acceptance:** independent review of the exact SHA; owner approval and merge; #117 closes natively; a rollout Issue is open.
- **Rollback:** revert the documentation PR.

### Stage 1 — Complete inventory and foundation design
- **Entry:** Stage 0 accepted; D1–D5 answered.
- **Acceptance:** every "Not verified" item above is resolved or accepted by the owner; label definitions, usage and owners are recorded per repository; implementation PRs for the foundation exist but are not applied.
- **Rollback:** none needed; read-only and drafts.

### Stage 2 — Pilot metadata, manual operation (A, then B)
- **Entry:** reviewed dry-run diff; metadata snapshot of labels, Issue labels/Types and Project values, with a tested restore; pilot Project ready; PM skill change limited to enrolled repositories; independent reviewer identity works.
- **Acceptance, per pilot repository:**
  - 100% of open Issues have exactly one status, at most one priority and a recorded work kind.
  - At least one specification, one delivery, one exception and one verification Issue complete their lifecycle manually.
  - 100% of pilot PRs report the relation in both directions; a text-only PR is shown to be held.
  - A push after approval, a blocked Issue and an unmerged closure each give the specified result.
  - No unexpected Issue closure, deployment or change outside the repository.
- **Rollback:** restore the snapshot, remove only labels added by the pilot, restore local templates, end enrollment.

### Stage 3 — Projection and shadow routing (pilot repositories only)
- **Entry:** Stage 2 accepted; built-in workflows and the date automation settled on the target board; signed Issue/PR ingress approved; reconciler identity cannot merge or deploy.
- **Acceptance:** 14 consecutive days with no unexplained projection mismatch; a manual Project edit never changes an Issue; replayed, reordered, unsigned, unauthorized, fork and stale-SHA events all produce the expected shadow decision; nothing is dispatched.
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
| Label, Issue Type and template writes | Named repositories and reviewed diff |
| Board workflow or field changes, pilot Project creation | Per board; affects every repository on it |
| Terraform apply in `infra-config` | Separate approval of the reviewed plan |
| Webhook, GitHub App, credentials and Windmill deployment | Explicit production/security approval |
| PM low-risk merge | Written delegation with scope, expiry and revocation |
| Enabling dispatch | Per repository, separate from enrollment |
| Deleting legacy labels | Per label after Stage 6 entry |

## 6. Open owner decisions

| ID | Decision | Options | Recommendation |
| --- | --- | --- | --- |
| D1 | How independent approval is given | (a) separate GitHub App/account for reviewers; (b) owner records every approval; (c) second human collaborator | (a), with (b) until it exists |
| D2 | Owner of label definitions | (a) Terraform `github_issue_label` per label in `infra-config`; (b) reviewed sync from `.github`; (c) manual | (a), importing existing labels. Avoid the authoritative `github_issue_labels`, which removes undeclared labels |
| D3 | Built-in Auto-close issue workflow | (a) disable on both boards; (b) keep and accept Project → Issue closure | (a), since (b) contradicts the contract; use a pilot Project first |
| D4 | Initial value when label and Project Priority differ | (a) triage each; (b) label wins; (c) Project wins | (a); 4 found so far |
| D5 | Bot PRs need a linked Issue | (a) one scoped Issue per PR; (b) automate creating it; (c) amend the specification to exempt bots | (b) after the pilot, (a) until then; one long-lived Issue fails because the first merge closes it |
| D6 | Outside contributors' Issues and PRs in public repositories | (a) PM triages and links them; (b) exempt until accepted for work | (b), then apply the rules on acceptance |
| D7 | `status-page` and `Kavita` | (a) exclude; (b) enroll with special handling | (a) |
| D8 | Merging specs about authentication, permissions or production authority | (a) owner only; (b) any docs-only spec can be low risk | (a); the risk table currently lists docs-only specs as low and auth/security as high |

D1–D5 gate Stage 1 entry and the pilots, D6 gates Batch 2, D7 gates only those repositories, and D8 gates any PM merge delegation.
