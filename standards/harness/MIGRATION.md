# Adopting the Harness Standard

How to bring a repository to [SPEC.md](SPEC.md). Requirements are cited by ID, not repeated.

## Repository with an existing `init.sh`

> **Main hazard:** many existing scripts verify when called as bare `./init.sh`. Under this standard the bare command only prepares the
> environment, so an unchanged caller stays green while its gate no longer runs. Every caller that wants the gate MUST switch to
> `./init.sh --full` **in the same change** as the script.

1. **Record the baseline.** On the unmodified default branch, list every gate the script runs, with its command, result and exit code. Include
   arguments and environment variables it accepts. Mark what you could not run as `NOT RUN`.

2. **Inventory the callers.** Search all tracked files, including CI, docs, hooks and scripts:

   ```bash
   git grep -nE '(^|[^[:alnum:]_-])init\.sh' -- ':(top)' ':(top,exclude)init.sh'
   ```

   Also check what that search cannot see:

   - untracked git hooks, in the directory printed by `git rev-parse --git-path hooks`;
   - indirect callers, such as a package script or Makefile target that wraps the script;
   - callers in other repositories, such as reusable workflows, and required check names that depend on the job.

3. **Map old behaviour to modes.**

   | Old behaviour | New place |
   | --- | --- |
   | Install dependencies, generate types | default mode |
   | File, symlink and tool presence checks | `--check` |
   | Fast lint, type check, unit tests | `--verify`, with scopes if useful |
   | Everything else that can fail, including security scans | `--full` |
   | Existing flag | the same flag as a documented addition (HS-CLI-3) |
   | Existing positional argument | a `--verify` scope or a documented flag; update its callers |
   | Terraform `init` against the real backend, plan | a separate documented command (HS-INIT-6, HS-INIT-9) |
   | Starting a service, deploy | a separate documented command (HS-CLI-8) |

4. **Change the script.** Do not overwrite a customized script with a template. Move its logic into the repository-owned section and add the
   managed core, or keep it hand-written and conforming (HS-TPL-8). Review the diff for every baseline gate.

5. **Update every caller in the same change.** In CI, prefer `./init.sh` followed by `./init.sh --full`. A job that keeps its own install has no
   marker, so verification exits 3 unless that step attests the install (HS-ENV-6, HS-ENV-7):

   ```yaml
   - run: pnpm install --frozen-lockfile
   - run: ./init.sh --full
     env:
       HARNESS_EXTERNAL_ENV: "1" # the step above completed in this job
   ```

6. **Check history scans.** A secret scan over git history passes trivially on a shallow clone. Keep or add full history in the CI checkout
   (`fetch-depth: 0` for `actions/checkout`), and see HS-VER-5.

7. **Compare before and after.** Put this in the pull request. Every baseline gate needs a row, and a gate without a new location blocks the
   change (HS-CI-3).

   | Gate | Before: command and result | After: mode and result | CI job |
   | --- | --- | --- | --- |

   Confirm at least once that a deliberately broken gate makes `--full` and the CI job fail. Then run the default mode twice; the second run
   should do nothing.

**Rollback.** Revert the pull request as a whole. Reverting only the script leaves callers passing `--full` to a script that may ignore or
reject it; reverting only the callers removes the gate. The marker lives in ignored directories and needs no cleanup.

## Repository without an `init.sh`

Add one when HS-SCOPE-3 applies: worktrees need dependencies or generated files before work can start, or the gates are spread over several
commands with no single entry.

Do not add one when an existing standard command already covers setup and verification, when the repository has no environment and no composite
gate, or when it is archived. Document the existing commands in `AGENTS.md` instead. No exemption is needed.

## Exemption record

Keep exemptions in a "Harness exemptions" section of `AGENTS.md`, or of a document it links to. In a public repository, leave out private
details.

| Requirement | Scope | Reason | Compensating control | Approved by | Review by |
| --- | --- | --- | --- | --- | --- |
| HS-RT-2 | `init.sh` | Example: the toolchain exists only on Linux | CI runs on Linux | maintainer | YYYY-MM-DD |

HS-EXM-2 and HS-EXM-3 define approval, expiry and what cannot be exempted.

## Pilot order

Migrate one repository at a time and start the next only after the previous one has passed its gate comparison in CI. Order by:

1. no existing `init.sh`, or few callers, and one package manager;
2. good CI coverage, so that a lost gate is visible;
3. a customized `init.sh` with several callers;
4. several dependency kinds or generated bindings;
5. last, repositories whose gates protect infrastructure, production data or shared delivery workflows.
