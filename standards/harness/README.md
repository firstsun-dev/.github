# Firstsun Harness Standard

A common protocol for preparing, checking and verifying a repository, usable by people, CI and any coding agent.

**Version 1.0.0**, draft until the introducing pull request is merged. The normative text is [SPEC.md](SPEC.md); this page is a summary.

| Command | Does |
| --- | --- |
| `./init.sh` | Prepares the environment if it is not ready. Does not verify anything. |
| `./init.sh --check` | Fast, read-only, offline health report |
| `./init.sh --verify [scope...]` | Cheap checks, optionally scoped |
| `./init.sh --full` | Every gate, including security |
| `./init.sh --help` | Usage, scopes and extra flags |

| Exit code | Means |
| --- | --- |
| 0 | Success, possibly with warnings |
| 1 | Something failed |
| 2 | Usage error; nothing ran |
| 3 | Blocked by a missing or stale prerequisite; not a success |

Verification needs an environment prepared by `./init.sh`. A CI job that runs its own install attests it with `HARNESS_EXTERNAL_ENV=1`
(HS-ENV-6 to HS-ENV-8). `HARNESS_OFFLINE=1` is a cooperative request, not network isolation (HS-INIT-8, HS-INIT-13).

`init.sh` is standard where a repository needs it, not mandatory. CI remains the enforcement point.

## Ownership

| Repository | Owns |
| --- | --- |
| `.github` (here) | The specification |
| [`skills`](https://github.com/firstsun-dev/skills) | The implementation: the `firstsun-harness` skill, templates and template tooling |
| `ai-governance` | Distribution to machines and coding agents |

## Documents

- [SPEC.md](SPEC.md): requirements, each with a stable ID
- [MIGRATION.md](MIGRATION.md): adopting the standard in a repository, and recording exemptions
- [CHANGELOG.md](CHANGELOG.md): specification history
