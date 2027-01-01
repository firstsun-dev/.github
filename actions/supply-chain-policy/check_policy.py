#!/usr/bin/env python3
"""Firstsun Dev GitHub Actions supply-chain policy validator.

Enforces organization policy on `.github/workflows/*.{yml,yaml}` (and composite
actions under `actions/` or `.github/actions/`):

1. External Actions in workflows MUST use major version tags (`^v[0-9]+$`,
   e.g. `@v6`, `@v7`, `@v4`) backed by `.github/workflows/actions.lock`
   (generated via `gh actions-lock --no-narrow`). Bare commit SHAs, floating
   branches (`@main`, `@master`, `@HEAD`, etc.), and minor/patch tags
   (`@v6.1.0`, `@v4.4.0`) are rejected by default.
   - For rare upstream actions that do not publish a major tag (e.g. pre-1.0
     `v0.x.y` or path-prefixed `verify/v0.x.y`), callers may explicitly opt in
     specific `owner/repo` (or `owner/repo/subpath`) entries via
     `--allow-non-major`; allowlisted actions must still use a valid version
     tag (never a bare SHA or floating branch).
2. Remote Reusable Workflow calls (`jobs.<id>.uses`) MUST be pinned to a full
   40-character lowercase hexadecimal commit SHA (with optional `# vX.Y.Z`
   comment) — tags, short SHAs, and floating branches are rejected.
3. Same-repository `$/...` and `./...` references MUST NOT carry `@ref` and
   MUST resolve to an existing file/action in the repository.
4. `.github/workflows/actions.lock` MUST exist, parse cleanly, and track every
   workflow file under `.github/workflows/`.
5. External Actions inside standalone composite `action.{yml,yaml}` files MUST
   be pinned to a full 40-character lowercase commit SHA because GitHub's
   workflow lockfile does not yet lock standalone composite action manifests
   (github/gh-actions-lock#183, #264) and `zizmor` enforces `unpinned-uses`
   on them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
ANY_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
SHORT_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,39}$")
MAJOR_VERSION_TAG_RE = re.compile(r"^v[0-9]+$")
VERSION_TAG_RE = re.compile(
    r"^(?:[A-Za-z0-9._-]+/)*v?[0-9]+(?:\.[0-9]+){0,2}(?:[-+][A-Za-z0-9._-]+)?$"
)
ALLOWLIST_ENTRY_RE = re.compile(
    r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$"
)
EXTERNAL_ACTION_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)(?:/(?P<subpath>[^\s@]+))?@(?P<ref>[^\s@]+)$"
)
REMOTE_REUSABLE_WF_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+)/\.github/workflows/(?P<file>[^\s@/]+\.ya?ml)@(?P<ref>[^\s@]+)$"
)
FLOATING_REFS = frozenset(
    {
        "main",
        "master",
        "dev",
        "develop",
        "trunk",
        "head",
        "latest",
        "canary",
        "nightly",
        "beta",
        "alpha",
        "edge",
        "next",
        "stable",
    }
)
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__"})


@dataclass
class Violation:
    rule: str
    file: str
    line: int
    message: str


class _LineStr(str):
    """String subclass preserving the 1-based YAML source line number."""

    line: int

    def __new__(cls, value: str, line: int) -> "_LineStr":
        obj = super().__new__(cls, value)
        obj.line = line
        return obj


class _LineLoader(yaml.SafeLoader):
    pass


def _construct_str(loader: yaml.SafeLoader, node: yaml.ScalarNode) -> _LineStr:
    return _LineStr(loader.construct_scalar(node), node.start_mark.line + 1)


_LineLoader.add_constructor("tag:yaml.org,2002:str", _construct_str)


def _line_of(val: Any, default: int = 1) -> int:
    return getattr(val, "line", default)


def _load_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_LineLoader)


def _rel(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def parse_allowlist(entries: Iterable[str] | None) -> frozenset[str]:
    """Parse and validate explicit non-major allowlist entries (`owner/repo[/subpath]`).

    Wildcards (e.g. `*` or `actions/*`) are rejected so major-tag enforcement
    cannot be disabled broadly.
    """
    normalized: set[str] = set()
    for raw in entries or ():
        for part in re.split(r"[\s,]+", raw.strip()):
            if not part or part.startswith("#"):
                continue
            cleaned = part.strip("/")
            if not ALLOWLIST_ENTRY_RE.match(cleaned):
                raise ValueError(
                    f"invalid allow-non-major entry {part!r}: must be an exact "
                    "'owner/repo' or 'owner/repo/subpath' without wildcards"
                )
            normalized.add(cleaned.lower())
    return frozenset(normalized)


def _local_action_exists(root: Path, rel_path: str) -> bool:
    target = (root / rel_path).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return False
    if target.is_file():
        return True
    if target.is_dir():
        return any(
            (target / name).is_file()
            for name in ("action.yml", "action.yaml", "Dockerfile")
        )
    return False


def _local_workflow_exists(root: Path, rel_path: str) -> bool:
    target = (root / rel_path).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        return False
    return target.is_file()


def _validate_job_uses(
    uses: Any, rel_file: str, job_id: str, root: Path, violations: list[Violation]
) -> None:
    line = _line_of(uses)
    if not isinstance(uses, str) or not uses.strip():
        violations.append(
            Violation(
                rule="reusable-workflow-format",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': reusable workflow `uses:` must be a non-empty string",
            )
        )
        return

    raw = uses.strip()
    if "${{" in raw:
        violations.append(
            Violation(
                rule="reusable-workflow-format",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': dynamic expression in `uses: {raw}` is not allowed",
            )
        )
        return

    if raw.startswith("$/") or raw.startswith("./"):
        if "@" in raw:
            violations.append(
                Violation(
                    rule="local-ref-disallowed",
                    file=rel_file,
                    line=line,
                    message=f"job '{job_id}': local reusable workflow `{raw}` must not carry `@ref`",
                )
            )
            return
        local_rel = raw[2:]
        if not _local_workflow_exists(root, local_rel):
            violations.append(
                Violation(
                    rule="local-target-missing",
                    file=rel_file,
                    line=line,
                    message=f"job '{job_id}': local reusable workflow `{raw}` does not exist in this repository",
                )
            )
        return

    m = REMOTE_REUSABLE_WF_RE.match(raw)
    if not m:
        violations.append(
            Violation(
                rule="reusable-workflow-format",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': remote reusable workflow `{raw}` must match "
                    "`owner/repo/.github/workflows/<file>.yml@<40-char-sha>`"
                ),
            )
        )
        return

    ref = m.group("ref")
    if FULL_SHA_RE.match(ref):
        return
    if ANY_SHA_RE.match(ref):
        violations.append(
            Violation(
                rule="reusable-workflow-sha",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': reusable workflow `{raw}` must use lowercase 40-char hex SHA",
            )
        )
    elif ref.lower() in FLOATING_REFS:
        violations.append(
            Violation(
                rule="reusable-workflow-floating-ref",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': reusable workflow `{raw}` uses forbidden floating branch `@{ref}`; "
                    "pin to a full 40-char commit SHA (e.g. `@<40-hex> # vX.Y.Z`)"
                ),
            )
        )
    else:
        violations.append(
            Violation(
                rule="reusable-workflow-sha",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': reusable workflow `{raw}` must be pinned to a full 40-char commit SHA, "
                    f"not `@{ref}` (workflow lockfiles do not lock reusable workflows)"
                ),
            )
        )


def _validate_workflow_step_uses(
    uses: Any,
    rel_file: str,
    job_id: str,
    root: Path,
    allow_non_major: frozenset[str],
    violations: list[Violation],
) -> None:
    line = _line_of(uses)
    if not isinstance(uses, str) or not uses.strip():
        violations.append(
            Violation(
                rule="action-format",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': step `uses:` must be a non-empty string",
            )
        )
        return

    raw = uses.strip()
    if "${{" in raw:
        violations.append(
            Violation(
                rule="action-format",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': dynamic expression in `uses: {raw}` is not allowed",
            )
        )
        return

    if raw.startswith("docker://"):
        return

    if raw.startswith("$/") or raw.startswith("./"):
        if "@" in raw:
            violations.append(
                Violation(
                    rule="local-ref-disallowed",
                    file=rel_file,
                    line=line,
                    message=f"job '{job_id}': local action `{raw}` must not carry `@ref`",
                )
            )
            return
        local_rel = raw[2:]
        if not _local_action_exists(root, local_rel):
            violations.append(
                Violation(
                    rule="local-target-missing",
                    file=rel_file,
                    line=line,
                    message=f"job '{job_id}': local action `{raw}` does not exist in this repository",
                )
            )
        return

    m = EXTERNAL_ACTION_RE.match(raw)
    if not m:
        violations.append(
            Violation(
                rule="action-format",
                file=rel_file,
                line=line,
                message=f"job '{job_id}': external action `{raw}` must match `owner/repo[/subpath]@v<major>`",
            )
        )
        return

    ref = m.group("ref")
    if ANY_SHA_RE.match(ref) or SHORT_SHA_RE.match(ref):
        violations.append(
            Violation(
                rule="external-action-bare-sha",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': external action `{raw}` must use a major version tag backed by "
                    "`.github/workflows/actions.lock`, not a hand-written commit SHA"
                ),
            )
        )
        return

    if ref.lower() in FLOATING_REFS:
        violations.append(
            Violation(
                rule="external-action-floating-ref",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': external action `{raw}` uses forbidden floating ref `@{ref}`; "
                    "use a major version tag (e.g. `@v6`) and run `gh actions-lock --no-narrow`"
                ),
            )
        )
        return

    if MAJOR_VERSION_TAG_RE.match(ref):
        return

    repo_slug = f"{m.group('owner')}/{m.group('repo')}".lower()
    subpath = m.group("subpath")
    full_slug = f"{repo_slug}/{subpath.lower()}" if subpath else repo_slug
    is_allowlisted = full_slug in allow_non_major or repo_slug in allow_non_major

    if is_allowlisted:
        if VERSION_TAG_RE.match(ref):
            return
        violations.append(
            Violation(
                rule="external-action-version-tag",
                file=rel_file,
                line=line,
                message=(
                    f"job '{job_id}': allowlisted external action `{raw}` ref `@{ref}` is not a recognized "
                    "version tag (expected e.g. `v0.10.0` or `verify/v0.5.1`)"
                ),
            )
        )
        return

    violations.append(
        Violation(
            rule="external-action-major-tag",
            file=rel_file,
            line=line,
            message=(
                f"job '{job_id}': external action `{raw}` must use a major version tag matching `^v[0-9]+$` "
                f"(e.g. `@v6`, `@v7`), not `@{ref}`; run `gh actions-lock --no-narrow` to preserve major tags "
                "(or opt in via `policy_allow_non_major` if upstream publishes no major tag)"
            ),
        )
    )


def _validate_composite_step_uses(
    uses: Any, rel_file: str, root: Path, violations: list[Violation]
) -> None:
    line = _line_of(uses)
    if not isinstance(uses, str) or not uses.strip():
        violations.append(
            Violation(
                rule="composite-action-format",
                file=rel_file,
                line=line,
                message="composite action step `uses:` must be a non-empty string",
            )
        )
        return

    raw = uses.strip()
    if "${{" in raw:
        violations.append(
            Violation(
                rule="composite-action-format",
                file=rel_file,
                line=line,
                message=f"composite action: dynamic expression in `uses: {raw}` is not allowed",
            )
        )
        return

    if raw.startswith("docker://"):
        return

    if raw.startswith("$/") or raw.startswith("./"):
        if "@" in raw:
            violations.append(
                Violation(
                    rule="local-ref-disallowed",
                    file=rel_file,
                    line=line,
                    message=f"composite action: local action `{raw}` must not carry `@ref`",
                )
            )
            return
        local_rel = raw[2:]
        if not _local_action_exists(root, local_rel):
            violations.append(
                Violation(
                    rule="local-target-missing",
                    file=rel_file,
                    line=line,
                    message=f"composite action: local action `{raw}` does not exist in this repository",
                )
            )
        return

    m = EXTERNAL_ACTION_RE.match(raw)
    if not m:
        violations.append(
            Violation(
                rule="composite-action-format",
                file=rel_file,
                line=line,
                message=f"composite action: external action `{raw}` must match `owner/repo[/subpath]@<40-char-sha>`",
            )
        )
        return

    ref = m.group("ref")
    if FULL_SHA_RE.match(ref):
        return
    if ref.lower() in FLOATING_REFS:
        violations.append(
            Violation(
                rule="composite-action-sha",
                file=rel_file,
                line=line,
                message=(
                    f"composite action: external action `{raw}` uses forbidden floating ref `@{ref}`; "
                    "pin to a full 40-char commit SHA (actions.lock does not lock standalone action.yml)"
                ),
            )
        )
    else:
        violations.append(
            Violation(
                rule="composite-action-sha",
                file=rel_file,
                line=line,
                message=(
                    f"composite action: external action `{raw}` must be pinned to a full 40-char lowercase "
                    f"commit SHA, not `@{ref}` (actions.lock does not lock standalone action.yml)"
                ),
            )
        )


def _find_action_manifests(root: Path) -> list[Path]:
    found: list[Path] = []
    for base_name in ("actions", ".github/actions"):
        base = root / base_name
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fname in sorted(filenames):
                if fname in ("action.yml", "action.yaml"):
                    found.append(Path(dirpath) / fname)
    return sorted(found)


def check_repository(
    root: Path,
    *,
    check_actions: bool = True,
    require_lockfile: bool = True,
    allow_non_major: Iterable[str] | None = None,
) -> tuple[list[Violation], dict[str, int]]:
    violations: list[Violation] = []
    allowlist = parse_allowlist(allow_non_major)
    wf_dir = root / ".github" / "workflows"
    workflows = (
        sorted(
            p
            for p in wf_dir.iterdir()
            if p.is_file() and p.suffix in (".yml", ".yaml")
        )
        if wf_dir.is_dir()
        else []
    )

    stats = {
        "workflows_checked": len(workflows),
        "actions_checked": 0,
        "reusable_calls_checked": 0,
        "external_actions_checked": 0,
    }

    if not workflows:
        violations.append(
            Violation(
                rule="workflows-missing",
                file=".github/workflows",
                line=1,
                message="no workflow files found under `.github/workflows/`",
            )
        )
        return violations, stats

    workflow_rel_paths: list[str] = []
    for wf_path in workflows:
        rel_file = _rel(wf_path, root)
        workflow_rel_paths.append(rel_file)
        try:
            doc = _load_yaml(wf_path)
        except Exception as exc:
            violations.append(
                Violation(
                    rule="yaml-parse-error",
                    file=rel_file,
                    line=1,
                    message=f"failed to parse YAML: {exc}",
                )
            )
            continue

        if not isinstance(doc, dict):
            violations.append(
                Violation(
                    rule="yaml-structure-error",
                    file=rel_file,
                    line=1,
                    message="workflow root must be a YAML mapping",
                )
            )
            continue

        jobs = doc.get("jobs")
        if not isinstance(jobs, dict):
            continue

        for job_id, job in jobs.items():
            if not isinstance(job, dict):
                continue
            if "uses" in job:
                stats["reusable_calls_checked"] += 1
                _validate_job_uses(job["uses"], rel_file, str(job_id), root, violations)
            steps = job.get("steps")
            if isinstance(steps, list):
                for step in steps:
                    if isinstance(step, dict) and "uses" in step:
                        stats["external_actions_checked"] += 1
                        _validate_workflow_step_uses(
                            step["uses"],
                            rel_file,
                            str(job_id),
                            root,
                            allowlist,
                            violations,
                        )

    if require_lockfile:
        lock_path = wf_dir / "actions.lock"
        if not lock_path.is_file():
            violations.append(
                Violation(
                    rule="lockfile-missing",
                    file=".github/workflows/actions.lock",
                    line=1,
                    message="missing `.github/workflows/actions.lock`; run `gh actions-lock --no-narrow` to generate it",
                )
            )
        else:
            try:
                lock_doc = _load_yaml(lock_path)
            except Exception as exc:
                violations.append(
                    Violation(
                        rule="lockfile-invalid",
                        file=".github/workflows/actions.lock",
                        line=1,
                        message=f"failed to parse `.github/workflows/actions.lock`: {exc}",
                    )
                )
            else:
                if not isinstance(lock_doc, dict) or not lock_doc.get("version"):
                    violations.append(
                        Violation(
                            rule="lockfile-invalid",
                            file=".github/workflows/actions.lock",
                            line=1,
                            message="`.github/workflows/actions.lock` must be a YAML mapping with a `version` field",
                        )
                    )
                else:
                    locked_wfs = lock_doc.get("workflows")
                    if not isinstance(locked_wfs, dict):
                        violations.append(
                            Violation(
                                rule="lockfile-invalid",
                                file=".github/workflows/actions.lock",
                                line=1,
                                message="`.github/workflows/actions.lock` is missing a `workflows` mapping",
                            )
                        )
                    else:
                        locked_keys = {str(k) for k in locked_wfs}
                        for wf_rel in workflow_rel_paths:
                            if wf_rel not in locked_keys:
                                violations.append(
                                    Violation(
                                        rule="lockfile-workflow-missing",
                                        file=".github/workflows/actions.lock",
                                        line=1,
                                        message=(
                                            f"workflow `{wf_rel}` is not recorded in `.github/workflows/actions.lock`; "
                                            "run `gh actions-lock --no-narrow`"
                                        ),
                                    )
                                )

    if check_actions:
        manifests = _find_action_manifests(root)
        stats["actions_checked"] = len(manifests)
        for manifest in manifests:
            rel_file = _rel(manifest, root)
            try:
                doc = _load_yaml(manifest)
            except Exception as exc:
                violations.append(
                    Violation(
                        rule="yaml-parse-error",
                        file=rel_file,
                        line=1,
                        message=f"failed to parse YAML: {exc}",
                    )
                )
                continue
            if not isinstance(doc, dict):
                continue
            runs = doc.get("runs")
            if not isinstance(runs, dict) or str(runs.get("using", "")).lower() != "composite":
                continue
            steps = runs.get("steps")
            if not isinstance(steps, list):
                continue
            for step in steps:
                if isinstance(step, dict) and "uses" in step:
                    _validate_composite_step_uses(
                        step["uses"], rel_file, root, violations
                    )

    return violations, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate GitHub Actions supply-chain policy."
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Repository root directory (default: current directory)",
    )
    parser.add_argument(
        "--no-check-actions",
        action="store_true",
        help="Skip validating composite actions under actions/ and .github/actions/",
    )
    parser.add_argument(
        "--no-require-lockfile",
        action="store_true",
        help="Do not require .github/workflows/actions.lock",
    )
    parser.add_argument(
        "--allow-non-major",
        action="append",
        default=[],
        help=(
            "Opt-in allowlist for upstream actions without a major version tag "
            "(exact 'owner/repo' or 'owner/repo/subpath'; repeatable or comma/newline separated)"
        ),
    )
    parser.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions ::error:: annotations for violations",
    )
    parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit JSON report to stdout",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    try:
        violations, stats = check_repository(
            root,
            check_actions=not args.no_check_actions,
            require_lockfile=not args.no_require_lockfile,
            allow_non_major=args.allow_non_major,
        )
    except ValueError as exc:
        if args.github_annotations:
            print(f"::error title=Supply Chain Policy (config)::{exc}")
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.as_json:
        print(
            json.dumps(
                {
                    "valid": len(violations) == 0,
                    "stats": stats,
                    "violations": [asdict(v) for v in violations],
                },
                indent=2,
            )
        )
    else:
        for v in violations:
            if args.github_annotations:
                print(
                    f"::error file={v.file},line={v.line},title=Supply Chain Policy ({v.rule})::{v.message}"
                )
            else:
                print(f"FAIL [{v.rule}] {v.file}:{v.line}: {v.message}")

        summary = (
            f"supply-chain policy: checked {stats['workflows_checked']} workflow(s), "
            f"{stats['actions_checked']} action(s), "
            f"{stats['reusable_calls_checked']} reusable call(s), "
            f"{stats['external_actions_checked']} workflow step action(s)"
        )
        if violations:
            print(f"{summary} — FAILED ({len(violations)} violation(s))")
        else:
            print(f"{summary} — PASSED")

    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
