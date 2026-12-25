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
| `./init.sh --check` | Structural and readiness report | nothing | never |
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
- **HS-OUT-3** Output SHOULD be concise. A successful `--check` SHOULD be a few lines. Output of a failing tool MUST remain available.
- **HS-OUT-4** Output MUST NOT contain secret values or the contents of machine-local configuration files. Names are allowed.

## 4. Environment state

A *dependency kind* is one package manager's environment, with one *dependency directory* (`node_modules/`, `.venv/`, `.terraform/`).
Several kinds MAY coexist. *Declared generated outputs* are the files the repository says its generators produce.

- **HS-ENV-1** Each kind has exactly one state, the first that matches:

| State | Condition |
| --- | --- |
| `not isolated` | The dependency directory is a symlink |
| `missing` | The dependency directory does not exist |
| `unconfirmed` | The directory exists without a marker, for example because CI ran its own install |
| `stale` | The marker is unreadable or its fingerprint differs from the current one, the fingerprint cannot be computed, or a declared generated output is absent |
| `ready` | None of the above |

- **HS-ENV-2** The repository's state is the worst state of its kinds, in the order of the table. Existence of a dependency directory alone
  MUST NOT count as `ready`.
- **HS-ENV-3** Each mode MUST respond to the state as follows:

| State | default | `--check` | `--verify`, `--full` |
| --- | --- | --- | --- |
| `ready` | Do nothing, say so, exit 0 | `PASS` | Proceed |
| `unconfirmed` | Initialize | `WARN` | `WARN` and proceed |
| `stale` | Initialize | `WARN` | `NOT RUN`, "run ./init.sh", exit 3 |
| `missing` | Initialize | `WARN` | `NOT RUN`, "run ./init.sh", exit 3 |
| `not isolated` | `FAIL` with the fix, install nothing, exit 1 | `WARN` with the fix | `NOT RUN` with the fix, exit 3 |

- **HS-ENV-4** A repository with neither a dependency kind nor generated outputs needs no environment. The default mode MUST say so, point to
  `--verify` and `--full`, and exit 0; the other modes proceed.
- **HS-ENV-5** A repository with generated outputs but no dependency kind has no marker. It is `ready` when all declared outputs exist and
  `missing` otherwise. Content staleness is not detected in this case and SHOULD be covered by a check.

### Readiness marker

- **HS-MARK-1** The marker is a file named `.harness-ready` inside each dependency directory. It MUST NOT be placed in `.git` or `$HOME`.
- **HS-MARK-2** The marker holds a fingerprint, a cryptographic hash over all of the following that exist:
  1. lockfiles;
  2. manifests, including workspace member manifests;
  3. repository-tracked package manager configuration (`.npmrc`, `pnpm-workspace.yaml`);
  4. runtime pins (`.nvmrc`, `.node-version`, `.python-version`);
  5. the actual runtime version;
  6. operating system and architecture;
  7. the absolute worktree root;
  8. extra inputs declared by the repository, such as generator inputs.
- **HS-MARK-3** `.env` files and secrets MUST NOT be hashed or recorded. Tracked package manager configuration MUST refer to credentials by
  environment variable, never by value.
- **HS-MARK-4** Initialization MUST compute the fingerprint before installing, invalidate every marker before installing or generating, and
  write valid markers atomically only after every install and generator succeeded and all declared outputs exist. When it fails or is
  interrupted by a catchable signal, it MUST leave an invalid marker in every dependency directory that exists, so that the state is `stale`:
  the next default run retries, and verification is blocked instead of running on a partial environment.
- **HS-MARK-5** The marker format is private to the implementation. Deleting the marker MUST be sufficient to force re-initialization.

An invalid marker is any content that cannot equal a fingerprint. If the process is killed outright during a first install, the directory can
remain without a marker and reads as `unconfirmed`; rerun `./init.sh` in that case.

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
| Terraform | `terraform init -backend=false -input=false -lockfile=readonly` |

- **HS-INIT-6** Initialization MUST NOT run a Terraform plan or apply, or reach a remote state backend.
- **HS-INIT-7** A mode MUST NOT download an executable on each invocation. Tools come from the lockfile, the machine or a cache.
- **HS-INIT-8** With `HARNESS_OFFLINE=1`, installs MUST use the tool's offline flag and nothing in the script may use the network. If
  the cache is insufficient, initialization fails with exit 1; a gate that needs the network is `NOT RUN`, exit 3. Other values have no effect.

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
- **HS-RT-1** A runtime that differs from the repository's pin MUST be reported as `WARN`. Rejecting it is left to the package manager's own
  engine enforcement. The script MUST NOT install or switch runtimes.
- **HS-RT-2** The script MUST run on macOS with bash 3.2 and on Linux.
- **HS-CFG-1** An absent machine-local file, such as `.env`, that the repository declares MUST be a `WARN` in `--check`, naming the file and
  its example or documentation. It MUST NOT be a structural failure.
- **HS-CFG-2** The script MUST NOT overwrite a machine-local configuration file, invent secret values, or fetch secrets.

## 7. Health check (`--check`)

- **HS-CHECK-1** `--check` MUST be read-only: it creates and modifies nothing, including caches and the git index.
- **HS-CHECK-2** It MUST NOT use the network, install, run tests or scan git history.
- **HS-CHECK-3** It MUST NOT run a command that can download itself. Package managers are detected with `command -v`, not executed, because
  a corepack shim can use the network even for `--version`. `node -v` is allowed.
- **HS-CHECK-4** Only these are structural failures (`FAIL`, exit 1): a declared required file or path is absent; a tracked symlink is
  broken; the managed core markers are malformed (HS-TPL-3).
- **HS-CHECK-5** Everything else it finds is `WARN` with exit 0, including an absent tool, any state other than `ready`, an absent `.env`,
  and a locally modified managed core.
- **HS-CHECK-6** Structure MUST be validated deterministically, not by asking a language model to inspect files.
- **HS-CHECK-7** It SHOULD finish in under one second. This is a target, not a gate.

## 8. Verification (`--verify`, `--full`)

- **HS-VER-1** Verification MUST NOT install or initialize. It follows HS-ENV-3; an added mode that needs the environment does the same.
- **HS-VER-2** `--verify` MUST contain only cheap checks. It is evidence for the scopes it ran and nothing broader.
- **HS-VER-3** `--full` MUST be a superset of `--verify` and MUST contain every gate the repository had before adoption, including security.
- **HS-VER-4** A gate whose tool or prerequisite is missing is `NOT RUN` with exit 3, never `PASS` or a silent omission.
- **HS-VER-5** A gate that needs git history MUST detect a shallow clone and report `NOT RUN` instead of passing on partial history.
- **HS-VER-6** Verification SHOULD NOT modify tracked files. Formatters run in check mode.

## 9. Templates, versioning and drift

- **HS-TPL-1** A template-based `init.sh` is one file with a repository-owned section and a managed core. The core is byte-identical in every
  repository and profile using the same template version. Repository-specific behaviour MUST stay outside it.
- **HS-TPL-2** The core is delimited by these lines, where `<version>` is the template version and `<hash>` is the lowercase hexadecimal
  SHA-256 of every byte after the opening line's newline and before the closing line:

  ```text
  # >>> firstsun-harness core <version> sha256:<hash> >>>
  # <<< firstsun-harness core <<<
  ```

- **HS-TPL-3** Markers are malformed when there is not exactly one of each, they are out of order, or the opening line cannot be parsed. A
  file with neither marker is *unmanaged*, which is allowed and is not malformed.
- **HS-TPL-4** The core MUST state the template version and the specification `major.minor` it implements.
- **HS-TPL-5** Tooling MUST classify a file as `modified` (hash mismatch), `outdated` (intact, other template version), `current` or
  `unmanaged`. `modified` takes precedence over `outdated`.
- **HS-TPL-6** An update MUST replace only the core, and MUST refuse a `modified`, `unmanaged` or malformed file.
- **HS-TPL-7** Status, update and the script itself MUST NOT download template code.
- **HS-TPL-8** A hand-written `init.sh` MAY conform without the template.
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
- **HS-EXM-3** HS-OUT-2, HS-OUT-4, HS-MARK-3, HS-CFG-2 and HS-CI-3 MUST NOT be exempted.
