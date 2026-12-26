# Firstsun Harness Standard

**Version:** 1.0.0 · **Status:** Draft until the introducing pull request is merged · **History:** [CHANGELOG.md](CHANGELOG.md)

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are to be interpreted as described in RFC 2119.
Requirement IDs are stable: a removed ID is never reused. Text without an ID is explanatory.

## 1. Scope and applicability

- **HS-SCOPE-1** This standard applies to Firstsun repositories in which people or coding agents make changes. Sections 2 to 9 bind a
  repository only if it provides an `init.sh` that claims this standard; sections 10 to 14 apply regardless.
- **HS-SCOPE-2** `init.sh` is not mandatory. Its absence MUST NOT by itself be reported as noncompliance.
- **HS-SCOPE-3** A repository SHOULD provide `init.sh` when it needs a prepared environment (dependencies or generated artifacts), or when
  its gates have no single documented command. Otherwise it SHOULD document its existing commands instead.
- **HS-SCOPE-4** The entry point is `init.sh` at the repository root. A parallel entry point such as `harness.sh` MUST NOT be added.
- **HS-SCOPE-5** Conformance MUST NOT require a vendor-specific hook, a new framework or service, or a state file that duplicates issues,
  pull requests or git history.

## 2. Command line

| Invocation | Purpose | May write | Network |
| --- | --- | --- | --- |
| `./init.sh` | Initialize the environment if it is not ready | dependency directories, generated outputs, marker, tool caches | only when initializing |
| `./init.sh --check` | Structural and readiness report, not a compliance audit | nothing | never |
| `./init.sh --verify [scope...]` | Cheap repository-defined checks | build outputs, tool caches | SHOULD NOT need it |
| `./init.sh --full` | Every gate of the repository | build outputs, tool caches | if a gate needs it |
| `./init.sh --help`, `-h` | Usage | nothing | never |

- **HS-CLI-1** An invocation selects exactly one mode; no argument selects the default mode. Combining modes is a usage error.
- **HS-CLI-2** Only `--verify` accepts operands, each naming a scope the repository defines. An unknown scope is a usage error. Without
  operands, `--verify` runs the repository's default set.
- **HS-CLI-3** A repository MAY add flags, for example `--security`. Each MUST be listed in `--help`, MUST NOT change the meaning of a
  standard mode, and is an additional mode under HS-CLI-1 unless documented otherwise.
- **HS-CLI-4** An unknown flag or bad operand MUST exit 2 before anything is executed. An argument MUST NOT be silently ignored.
- **HS-CLI-5** The script MUST work from any current directory, by resolving the worktree root from its own location.
- **HS-CLI-6** Every mode MUST be non-interactive.
- **HS-CLI-7** `--help` MUST list all modes, scopes, added flags and exit codes, and MUST work without an initialized environment.
- **HS-CLI-8** A mode MUST NOT access production, deploy, start a long-running service, or change git state (HEAD, refs, index, stash).

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success. Warnings are allowed. |
| 1 | A check, initialization or verification failed. For `--check`, a structural failure only. |
| 2 | Usage error. Nothing was executed. |
| 3 | Blocked: a prerequisite is missing or stale, so required work could not run. |

- **HS-EXIT-1** Every mode, including added ones, MUST use these codes with these meanings.
- **HS-EXIT-2** `--check` MUST NOT return 3.
- **HS-EXIT-3** Callers MUST NOT treat 3 as success.
- **HS-EXIT-4** When one run has both failed and blocked work, it MUST exit 1.

## 3. Output

- **HS-OUT-1** Results MUST be printed one per line as `<RESULT> <subject>: <action>`, where the action says what happened or what to do next.

| Result | Meaning | Effect on exit code |
| --- | --- | --- |
| `PASS` | Ran and succeeded | none |
| `WARN` | Needs attention but does not block | none |
| `FAIL` | Ran and failed, or a structural requirement is broken | 1 |
| `SKIP` | Deliberately not applicable, with the reason | none |
| `NOT RUN` | Applies but was not executed, with the reason | 3 if the work was required by the invoked mode |

- **HS-OUT-2** Work that did not run MUST NOT be reported as `PASS`, and MUST NOT be omitted.
- **HS-OUT-3** Output SHOULD be concise. A successful `--check` SHOULD be a few lines. A failure MUST always name the gate, the tool's exit
  status and a command to reproduce it. The tool's own output is shown only as HS-OUT-5 allows.
- **HS-OUT-4** Output MUST NOT contain secret values or the contents of machine-local configuration files. Names are allowed. This rule takes
  precedence over every diagnostic, verbose or CI logging option.
- **HS-OUT-5** Every tool the script runs is *ordinary* or *sensitive*. A tool is sensitive when it can print credentials, machine-local
  configuration or remote data; this includes dependency installs, Terraform, secret scanners and generators that read local
  configuration. A tool that is not classified MUST be treated as sensitive.
  - Ordinary output, such as from a linter or unit tests, MAY be shown, and SHOULD be shown on failure.
  - Sensitive output MUST NOT be printed in any mode, verbose or CI included. Locally it MAY be kept in a new file readable only by the
    user, outside the worktree, whose path is printed. In CI it MUST NOT be kept or uploaded.
- **HS-OUT-6** Pattern-based redaction MAY be an additional measure. It MUST NOT be the reason a sensitive tool's output is treated as safe.

## 4. Environment state

A *dependency kind* is one package manager's environment, with one *dependency directory* (`node_modules/`, `.venv/`, a Terraform data
directory). Several kinds MAY coexist; each Terraform root module counts as its own kind.
*Declared generated outputs* are the files the repository says its generators produce.

- **HS-ENV-1** Each kind has exactly one state, the first that matches:

| State | Condition |
| --- | --- |
| `not isolated` | The dependency directory, or a parent of it inside the worktree, is a symlink |
| `missing` | The dependency directory does not exist |
| `unconfirmed` | The directory exists without a marker: something else installed it, or an initialization was killed. The two are indistinguishable |
| `stale` | The marker is unreadable or its fingerprint differs from the current one, the fingerprint cannot be computed, or a declared generated output is absent |
| `ready` | None of the above |

- **HS-ENV-2** The repository's state is the worst state of its kinds, in the order of the table. Existence of a dependency directory alone
  MUST NOT count as `ready`.
- **HS-ENV-3** Each mode MUST respond to the state as follows:

| State | default | `--check` | `--verify`, `--full` |
| --- | --- | --- | --- |
| `ready` | Do nothing, say so, exit 0 | `PASS` | Proceed |
| `unconfirmed` | Initialize | `WARN` | `NOT RUN`, "run ./init.sh", exit 3, unless attested under HS-ENV-6 |
| `stale` | Initialize | `WARN` | `NOT RUN`, "run ./init.sh", exit 3 |
| `missing` | Initialize | `WARN` | `NOT RUN`, "run ./init.sh", exit 3 |
| `not isolated` | `FAIL` with the fix, install nothing, exit 1 | `WARN` with the fix | `NOT RUN` with the fix, exit 3 |

- **HS-ENV-4** A repository with neither a dependency kind nor generated outputs needs no environment. The default mode MUST say so, point to
  `--verify` and `--full`, and exit 0; the other modes proceed.
- **HS-ENV-5** A repository with generated outputs but no dependency kind has no marker. It is `ready` when all declared outputs exist and
  `missing` otherwise. Its generators MUST write outputs atomically, so that an interrupted run cannot leave a partial file that reads as
  `ready`. Content staleness is not detected in this case and SHOULD be covered by a check.

### Environments installed by the caller

- **HS-ENV-6** A caller that installed the environment itself, typically CI, MAY attest it by setting `HARNESS_EXTERNAL_ENV=1` for the
  verification command. The effect is limited to this: `--verify`, `--full` and added modes treat `unconfirmed` as `WARN` and proceed. The
  attestation MUST NOT change the response to `not isolated`, `missing` or `stale`, and a declared generated output that is absent is
  still `NOT RUN`, exit 3. Other values have no effect. The default mode and `--check` ignore the variable.
- **HS-ENV-7** The caller MUST attest only an environment that a lockfile-frozen install (HS-INIT-4) completed successfully in the same job,
  from the same checkout, with a failed install ending the job. It MUST set the variable on the verification step only, never in a
  shell profile, a repository file read by developers or agents, or an organization-wide setting. An agent MUST NOT set it to get past
  exit 3. A restored cache of a dependency directory is not a completed install.
- **HS-ENV-8** CI that runs `./init.sh` before verification gets a marker and needs no attestation. This is the RECOMMENDED form.
- **HS-ENV-9** A declared generated output that is absent MUST be reported by name whatever the state, including when there is no marker.

### Readiness marker

- **HS-MARK-1** The marker is a file named `.harness-ready` inside each dependency directory. It MUST NOT be placed in `.git` or `$HOME`.
- **HS-MARK-2** The marker holds a fingerprint, a cryptographic hash over all of the following that exist:
  1. lockfiles;
  2. manifests, including workspace member manifests;
  3. repository-tracked package manager configuration (`.npmrc`, `pnpm-workspace.yaml`);
  4. runtime pins (`.nvmrc`, `.node-version`, `.python-version`, `.terraform-version`);
  5. the actual runtime version, where HS-CHECK-3 allows reading it; otherwise the pin alone;
  6. operating system and architecture;
  7. the absolute worktree root;
  8. extra inputs declared by the repository, such as generator inputs;
  9. the package manager or toolchain version, as HS-MARK-8 describes.
- **HS-MARK-3** `.env` files and secrets MUST NOT be hashed or recorded. Tracked package manager configuration MUST refer to credentials by
  environment variable, never by value.
- **HS-MARK-4** Initialization MUST follow this order: compute the fingerprint; replace every existing marker with an invalid one; install;
  generate; confirm that all declared outputs exist; write valid markers atomically (write a temporary file in the same directory, then
  rename). A dependency directory that a successful install did not create, such as for a Terraform root without providers, MUST be
  created to hold its marker. A package manager may delete and recreate the directory together with its marker; no marker then exists until
  success, which is safe because `unconfirmed` is not trusted. On failure or a catchable signal, an invalid marker MUST be left in every dependency directory that exists.
- **HS-MARK-5** The marker format is private to the implementation. Deleting the marker MUST be sufficient to force re-initialization.
- **HS-MARK-6** An empty, truncated or otherwise unparsable marker is invalid, and its state is `stale`. A leftover temporary file MUST NOT
  be read as a marker.
- **HS-MARK-7** Recovery is always to run `./init.sh` again. It MUST succeed from every state in the table below without manual cleanup, unless
  the original cause persists or HS-ISO-4 requires the user to act. No interruption may lead to `ready`, or to verification proceeding without attestation.

| Interruption | What remains | State | `--verify`, `--full` |
| --- | --- | --- | --- |
| Before any install changed the disk, first install | No dependency directory | `missing` | exit 3 |
| Install or generator fails, or catchable signal (INT, TERM, HUP) | Invalid marker, if the directory exists | `stale` or `missing` | exit 3 |
| Killed outright (`SIGKILL`, out of memory, power loss) during the first install | Partial directory, no marker | `unconfirmed` | exit 3 |
| Killed outright during a later install | Invalid marker, or none if the tool recreated the directory | `stale`, `unconfirmed` or `missing` | exit 3 |
| Killed after installing, before or while writing markers | Invalid or no marker, perhaps a temporary file | `stale` or `unconfirmed` | exit 3 |
| With several kinds, killed between marker writes | Some valid markers | worst kind wins (HS-ENV-2) | exit 3 |

- **HS-MARK-8** Initialization MUST record the actual version of each package manager or toolchain it used. Later modes compare it as follows. An
  exact version pinned in a tracked file, such as `packageManager`, is part of the fingerprint and needs no query. Without such a pin,
  the other modes that need the environment query the tool, with its automatic download disabled where it supports that; a different version is `stale`.
  `--check` MUST NOT query it (HS-CHECK-3) and MUST report `WARN` that the version is unverified instead of claiming `ready`.

## 5. Initialization (default mode)

- **HS-INIT-1** When not ready, the default mode MUST install dependencies, then run generators, then write the markers. It MAY skip
  installing a kind that was `ready` at the start.
- **HS-INIT-2** It MUST NOT run tests, builds, lint or scans.
- **HS-INIT-3** A missing runtime or package manager is `NOT RUN` with exit 3. A failed install or generator is `FAIL` with exit 1.
- **HS-INIT-4** Installs MUST be reproducible from the lockfile. A missing or out-of-date lockfile MUST fail and MUST NOT be regenerated.
- **HS-INIT-5** The following tools MUST be invoked with these semantics; other tools use their equivalent:

| Tool | Install |
| --- | --- |
| pnpm | `pnpm install --frozen-lockfile --prefer-offline` |
| npm | `npm ci --prefer-offline` |
| uv | `uv sync --locked` |
| Terraform | `terraform init -backend=false -input=false -lockfile=readonly`, under HS-INIT-9 to HS-INIT-12 |

- **HS-INIT-6** Initialization MUST NOT run a Terraform plan or apply, and MUST NOT contact a state backend or HCP Terraform, for reading or
  writing. `-backend=false` alone does not ensure this (HS-INIT-9).
- **HS-INIT-7** A mode MUST NOT download an executable on each invocation. Tools come from the lockfile, the machine or a cache.
- **HS-INIT-8** `HARNESS_OFFLINE=1` requests *cooperative* offline execution; other values have no effect. The script MUST pass each tool's
  offline option and disable its known update checks and downloads, and MUST NOT start an operation it knows needs the network. Results:
  - an operation known in advance to need the network is `NOT RUN`, exit 3;
  - an install that ran in the tool's offline mode and found the cache or mirror insufficient is `FAIL`, exit 1.

### Terraform

- **HS-INIT-9** `terraform init -backend=false` still contacts the backend when the data directory records an earlier backend
  initialization. Initialization MUST therefore use a data directory without such a record. It SHOULD use a dedicated one, by setting
  `TF_DATA_DIR` to `.terraform/harness` for its own commands and for gates such as `terraform validate`, which also leaves an operator's
  initialized `.terraform/` untouched. Otherwise it MUST check for the record (`terraform.tfstate` in the data directory) and report
  `NOT RUN`, exit 3, when there is one. That data directory is the dependency directory and MUST stay inside the worktree.
- **HS-INIT-10** Provider installation follows the repository's and the machine's configuration. Initialization MUST respect
  `TF_CLI_CONFIG_FILE`, a `provider_installation` block and `TF_PLUGIN_CACHE_DIR`, and MUST NOT override them. A repository MAY add
  `-plugin-dir` or set a tracked, credential-free CLI configuration in its own section. A shared plugin cache is a cache under HS-ISO-2;
  Terraform does not guarantee that concurrent initializations can share it, so a repository that uses one SHOULD serialize them.
- **HS-INIT-11** The lock file MUST hold the checksums for every supported platform and for the mirror in use; a maintainer records them with
  `terraform providers lock`, never initialization. A root that uses no providers needs no lock file. A repository-added option, `TF_CLI_ARGS` or `TF_CLI_ARGS_init` MUST NOT weaken
  `-backend=false`, `-input=false` or `-lockfile=readonly`, or add `-upgrade`, `-reconfigure`, `-migrate-state` or `-backend-config`; the
  script MUST clear both variables for its own commands. An existing gate that needs state, such as a
  plan, stays a separate documented command and keeps running in CI (HS-CI-3); `--full` MUST report it as `SKIP` and name that command.
- **HS-INIT-12** Terraform has no offline option. With `HARNESS_OFFLINE=1`, initialization MUST run only when the repository declares that
  providers come from a local source (`-plugin-dir`, or a filesystem mirror without direct installation) and that all modules are
  local or vendored; otherwise it is `NOT RUN`, exit 3, before Terraform runs. Online, remote modules are installed from the sources the
  configuration names, with the machine's own credentials. Terraform commands MUST run with `CHECKPOINT_DISABLE=1`.

### Limits of offline mode

- **HS-INIT-13** Cooperative offline execution is not network isolation: a lifecycle script, plugin, test or repository hook can still open a
  connection. Documentation and output MUST NOT claim otherwise. A caller that needs a guarantee enforces it outside the script, for
  example with a CI job or container without network. This standard neither requires nor provides a sandbox.
- **HS-INIT-14** A repository-owned hook that needs the network MUST declare it, so that HS-INIT-8 applies. An undeclared hook is assumed to work
  offline and its failure is `FAIL`, exit 1.

### Generated artifacts

- **HS-GEN-1** Artifacts needed to work in the repository, such as type bindings, MUST be generated by the default mode, not by `--check`.
- **HS-GEN-2** The repository MUST declare its generators' outputs and SHOULD declare their inputs as extra fingerprint inputs.
- **HS-GEN-3** Outputs SHOULD be git-ignored. A tracked output MUST be reproducible from committed inputs, and `--full` SHOULD detect drift.
- **HS-GEN-4** Because `.env` is never hashed, a repository whose generator reads it MUST document how to force regeneration (HS-MARK-5).

## 6. Isolation, runtimes and local configuration

- **HS-ISO-1** Every worktree MUST have its own dependency directories. They MUST NOT be symlinked, copied or shared between worktrees.
- **HS-ISO-2** Package manager stores and caches SHOULD be shared between worktrees and MUST NOT be relocated into the worktree by default.
- **HS-ISO-3** Initialization in different worktrees MUST be safe to run concurrently. Concurrent initialization of the same worktree is
  unsupported; callers MUST serialize it.
- **HS-ISO-4** Initialization MUST NOT delete a dependency directory itself unless it has established that the directory is inside the
  worktree, is not a symlink, is git-ignored and untracked, and was created by the package manager for this worktree. It SHOULD use the
  package manager's own recovery instead. When this cannot be established it MUST change nothing and report `FAIL`, exit 1, with the
  directory and the command the user can run.
- **HS-RT-1** A runtime that differs from the repository's pin MUST be reported as `WARN`. Rejecting it is left to the package manager's own
  engine enforcement. The script MUST NOT install or switch runtimes.
- **HS-RT-2** The script MUST run on macOS with bash 3.2 and on Linux.
- **HS-CFG-1** An absent machine-local file, such as `.env`, that the repository declares MUST be a `WARN` in `--check`, naming the file and
  its example or documentation. It MUST NOT be a structural failure.
- **HS-CFG-2** The script MUST NOT overwrite a machine-local configuration file, invent secret values, or fetch secrets.

## 7. Health check (`--check`)

- **HS-CHECK-1** `--check` MUST be read-only: it creates and modifies nothing, including caches and the git index.
- **HS-CHECK-2** It MUST NOT use the network, install, run tests or scan git history.
- **HS-CHECK-3** It MUST execute only shell builtins, standard text and file utilities, git commands that only read (with
  `GIT_OPTIONAL_LOCKS=0`, so the index is not refreshed), and the version query of a language runtime such as `node -v`. It MUST NOT
  execute, even for `--version`:
  - a package manager or package runner (pnpm, npm, npx, corepack, uv, pip) or Terraform. They are detected with `command -v`;
  - a project script or a tool from a dependency directory;
  - a runtime reached through a version-manager shim that can install on demand, unless that is disabled for the call.

  When this prevents computing a fingerprint, `--check` reports `stale` and gives the reason. Other modes MAY query such a runtime.
- **HS-CHECK-4** Only these are structural failures (`FAIL`, exit 1): a declared required file or path is absent; a tracked symlink is
  broken; the managed core markers are malformed (HS-TPL-3).
- **HS-CHECK-5** Everything else it finds is `WARN` with exit 0, including an absent tool, any state other than `ready`, an absent `.env`,
  and a locally modified managed core. The core is examined only against the hash in its own opening line.
- **HS-CHECK-6** Structure MUST be validated deterministically, not by asking a language model to inspect files.
- **HS-CHECK-7** It SHOULD finish in under one second. This is a target, not a gate.
- **HS-CHECK-8** A repository's own additions to `--check` are bound by HS-CHECK-1 to HS-CHECK-3. A check that needs anything else belongs in
  `--verify` or `--full`.

## 8. Verification (`--verify`, `--full`)

- **HS-VER-1** Verification MUST NOT install or initialize. It follows HS-ENV-3; an added mode that needs the environment does the same.
- **HS-VER-2** `--verify` MUST contain only cheap checks. It is evidence for the scopes it ran and nothing broader.
- **HS-VER-3** `--full` MUST be a superset of `--verify` and MUST contain every gate the repository had before adoption, including security.
  The only exception is a gate that needs remote state (HS-INIT-11).
- **HS-VER-4** A gate whose tool or prerequisite is missing is `NOT RUN` with exit 3, never `PASS` or a silent omission.
- **HS-VER-5** A gate that needs git history MUST detect a shallow clone and report `NOT RUN` instead of passing on partial history.
- **HS-VER-6** Verification SHOULD NOT modify tracked files. Formatters run in check mode.

## 9. Templates, versioning and drift

- **HS-TPL-1** A template-based `init.sh` is one file with a repository-owned section and a managed core. The *core body*, meaning the bytes
  between the two marker lines, is identical in every repository using the same template identity (HS-TPL-2). Templates SHOULD share one
  core body, and put technology differences in the repository-owned section. A template MAY have its own core body when that is not
  practical; its documentation MUST give the reason. Repository-specific behaviour MUST stay outside the core.
- **HS-TPL-2** A template's identity is the pair *template ID* and *template version*, written `<id>@<version>`, for example `node@1.0.0`. The ID
  names the profile the file was rendered from and matches `[a-z0-9]+(-[a-z0-9]+)*`. Templates MAY be
  versioned together or separately. Nothing may assume that two IDs with the same version have the same core body.
  The core is delimited by these lines, where `<hash>` is the lowercase hexadecimal SHA-256 of the core body.
  Tooling compares a file only with the template of the same ID:

  ```text
  # >>> firstsun-harness core <id>@<version> sha256:<hash> >>>
  # <<< firstsun-harness core <<<
  ```

- **HS-TPL-3** Markers are malformed when there is not exactly one of each, they are out of order, or the opening line cannot be parsed,
  including a missing ID. A file with neither marker is *unmanaged*, which is allowed and is not malformed.
- **HS-TPL-4** The core MUST state the specification `major.minor` it implements. `--help` MUST show the template identity from the opening line.
- **HS-TPL-5** Tooling MUST report the identity with one status, the first that matches: `malformed`; `unmanaged`; `modified` (hash
  mismatch); `unknown` (the tooling has no template with that ID); `outdated` (other template version); `current`. The status covers the core
  only. The repository-owned section is expected to differ from its template and MUST NOT be reported as drift.
- **HS-TPL-6** An update MUST replace only the core body, version and hash, and MUST preserve the ID and every byte outside the core. It
  MUST refuse a `malformed`, `unmanaged`, `modified` or `unknown` file. Moving to another template ID is a manual migration, not an update.
- **HS-TPL-7** Status, update and the script itself MUST NOT download template code.
- **HS-TPL-8** A hand-written `init.sh` MAY conform without the template.
- **HS-TPL-9** Compliance and drift are audited separately from `--check`, by template tooling or a review, on demand or in CI. Only an audit
  compares a file with released templates, other versions or this specification. It MUST be read-only, MUST NOT be a startup step, and MUST
  NOT be invoked by any `init.sh` mode other than `--full`, where a repository MAY include it.
- **HS-VSN-1** This specification uses semantic versioning. MAJOR changes break a conforming script or its callers; MINOR changes add
  compatible requirements or options; PATCH changes only clarify. Templates and skills are versioned separately.
- **HS-VSN-2** Unmerged work MUST be referenced by full commit SHA, never by branch name.

## 10. Enforcement and evidence

- **HS-CI-1** CI is the mandatory enforcement point for quality and security. Local runs, git hooks and agent hooks are conveniences and
  MUST NOT be the only place a required gate runs.
- **HS-CI-2** CI MUST run `./init.sh --full` or the same underlying gates, and MUST fail on any non-zero exit code.
- **HS-CI-3** Adopting this standard MUST NOT remove or weaken an existing gate, required check or security control.
- **HS-CI-4** Where repository policy permits, a successful CI run of the equivalent gate for the same commit MAY replace a local run. It MUST
  be reported as CI evidence with a link to the run, not as a local result.

## 11. Agent startup protocol

- **HS-AGENT-1** An agent working in a repository follows these steps:
  1. Read the instructions that apply to the task's paths.
  2. Run a lightweight health check (`./init.sh --check` where available) when the environment's condition matters and is unknown.
  3. Load only the documentation relevant to the task.
  4. Initialize only when the work requires the environment and it is not ready.
  5. Do the work.
  6. Run verification appropriate to the change: affected scopes while iterating, the full gate or CI evidence before calling it complete.
  7. Report the actual results in the vocabulary of section 3.
- **HS-AGENT-2** Steps 2 and 4 MUST NOT be required for work that does not need them, such as answering a question or editing prose.
- **HS-AGENT-3** An agent MUST NOT report a check as passed unless it ran or is cited as CI evidence under HS-CI-4.

## 12. Context

- **HS-CTX-1** A repository SHOULD have a concise `AGENTS.md` holding routing, commands and safety boundaries, and linking to details.
- **HS-CTX-2** Existing compatibility files, such as `CLAUDE.md`, MUST be preserved. They SHOULD be a symlink to or an import of the
  canonical file, not a second copy.
- **HS-CTX-3** Instructions MUST NOT tell agents to read every Markdown file, the full history or a whole catalog at startup.

## 13. Engine neutrality

- **HS-ENG-1** The workflow MUST be usable through files and shell commands alone, by Claude Code, Antigravity, Codex, OpenCode and any other
  engine, as well as by people.
- **HS-ENG-2** Engine-specific configuration MAY exist as an optional adapter. It MUST NOT carry a requirement available nowhere else.

## 14. Exemptions

- **HS-EXM-1** A deviation from an applicable MUST or MUST NOT requires a recorded exemption in the format given in
  [MIGRATION.md](MIGRATION.md#exemption-record). Not having an `init.sh` is not a deviation.
- **HS-EXM-2** An exemption MUST be approved by a repository maintainer, not by an agent, and MUST have a review date. After that date it no
  longer applies.
- **HS-EXM-3** HS-ENV-7, HS-INIT-6, HS-ISO-4, HS-OUT-2, HS-OUT-4, HS-MARK-3, HS-CFG-2 and HS-CI-3 MUST NOT be exempted.
