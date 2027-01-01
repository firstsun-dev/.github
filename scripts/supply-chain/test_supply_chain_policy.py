#!/usr/bin/env python3
"""Unit and contract tests for the GitHub Actions supply-chain policy and reusable workflow."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "actions" / "supply-chain-policy"))
sys.path.insert(0, str(REPO_ROOT / "scripts" / "cf-preview"))

import check_policy  # noqa: E402
from gha_expr import render  # noqa: E402

VALID_SHA = "3ba7a64c3be31b527d0212d26ff1f249568710cf"
VALID_SHA_2 = "249970729cb0ef3589644e2896645e5dc5ba9c38"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "_workflow-supply-chain.yml"
CI_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "workflow-supply-chain-ci.yml"
ACTION_PATH = REPO_ROOT / "actions" / "supply-chain-policy" / "action.yml"
REPO_ALLOW_NON_MAJOR = ("github/gh-actions-lock", "zizmorcore/zizmor-action")


def _write(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _minimal_lock(workflow_paths: list[str]) -> str:
    if not workflow_paths:
        return "version: 'v0.0.3'\nworkflows: {}\n"
    lines = ["version: 'v0.0.3'", "workflows:"]
    for p in workflow_paths:
        lines.append(f"  '{p}': []")
    return "\n".join(lines) + "\n"


class PolicyCheckerTests(unittest.TestCase):
    def _check(self, root: Path, **kwargs):
        return check_policy.check_repository(root, **kwargs)

    def test_valid_major_tags_reusable_sha_and_composite_action_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                "actions/local-tool/action.yml",
                f"""name: Local tool
runs:
  using: composite
  steps:
    - uses: actions/setup-node@{VALID_SHA_2} # v6.5.0
    - uses: $/actions/helper
""",
            )
            _write(
                root,
                "actions/helper/action.yml",
                """name: Helper
runs:
  using: composite
  steps:
    - shell: bash
      run: echo ok
""",
            )
            _write(
                root,
                ".github/workflows/_shared.yml",
                """name: Shared
on:
  workflow_call:
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
""",
            )
            _write(
                root,
                ".github/workflows/ci.yml",
                f"""name: CI
on: [push]
jobs:
  local-call:
    uses: $/.github/workflows/_shared.yml
  remote-call:
    uses: firstsun-dev/.github/.github/workflows/_workflow-supply-chain.yml@{VALID_SHA} # v2.10.2
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/upload-artifact@v7
      - uses: docker/setup-qemu-action@v4
      - uses: firstsun-dev/.github/actions/setup-rclone@v2
      - uses: $/actions/local-tool
      - uses: ./actions/helper
      - uses: docker://alpine:3.21
""",
            )
            _write(
                root,
                ".github/workflows/actions.lock",
                _minimal_lock([".github/workflows/_shared.yml", ".github/workflows/ci.yml"]),
            )

            violations, stats = self._check(root)
            self.assertEqual(violations, [])
            self.assertEqual(stats["workflows_checked"], 2)
            self.assertEqual(stats["actions_checked"], 2)

    def test_rejects_minor_and_patch_tags_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6.1.0
      - uses: docker/setup-qemu-action@v4.4.0
      - uses: actions/setup-node@v6.5
      - uses: github/gh-actions-lock@verify/v0.5.1
      - uses: zizmorcore/zizmor-action@v0.10.0
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            self.assertEqual(
                [v.rule for v in violations],
                ["external-action-major-tag"] * 5,
            )

    def test_opt_in_allowlist_permits_only_listed_actions_with_version_tags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: github/gh-actions-lock@verify/v0.5.1
      - uses: zizmorcore/zizmor-action@v0.10.0
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))

            # Strict by default: fails without allowlist
            violations_default, _ = self._check(root)
            self.assertEqual(
                [v.rule for v in violations_default],
                ["external-action-major-tag", "external-action-major-tag"],
            )

            # Explicit allowlist permits exact listed upstream actions
            violations_allowed, _ = self._check(
                root, allow_non_major=["github/gh-actions-lock", "zizmorcore/zizmor-action"]
            )
            self.assertEqual(violations_allowed, [])

    def test_allowlisted_action_still_rejects_sha_floating_and_non_version_refs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                f"""name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: zizmorcore/zizmor-action@{VALID_SHA}
      - uses: zizmorcore/zizmor-action@main
      - uses: zizmorcore/zizmor-action@custom-branch
      - uses: actions/checkout@v6.1.0
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root, allow_non_major=["zizmorcore/zizmor-action"])
            self.assertEqual(
                [v.rule for v in violations],
                [
                    "external-action-bare-sha",
                    "external-action-floating-ref",
                    "external-action-version-tag",
                    "external-action-major-tag",
                ],
            )

    def test_allowlist_rejects_wildcards_fail_closed(self) -> None:
        for bad in ("*", "actions/*", "github/gh-actions-lock@v0.5.1", "invalid"):
            with self.assertRaises(ValueError):
                check_policy.parse_allowlist([bad])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                "name: CI\non: [push]\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v6\n",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            p = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "actions/supply-chain-policy/check_policy.py"),
                    "--root",
                    str(root),
                    "--allow-non-major",
                    "actions/*",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 2)

    def test_rejects_external_action_bare_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                f"""name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@{VALID_SHA}
      - uses: actions/setup-node@2499707
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            rules = [v.rule for v in violations]
            self.assertEqual(rules, ["external-action-bare-sha", "external-action-bare-sha"])

    def test_rejects_external_action_floating_branch_or_non_version_ref(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@main
      - uses: actions/setup-node@master
      - uses: foo/bar@HEAD
      - uses: foo/baz@feature-branch
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            rules = [v.rule for v in violations]
            self.assertEqual(
                rules,
                [
                    "external-action-floating-ref",
                    "external-action-floating-ref",
                    "external-action-floating-ref",
                    "external-action-major-tag",
                ],
            )

    def test_rejects_unpinned_reusable_workflows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                f"""name: CI
on: [push]
jobs:
  tag-ref:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@v2
  main-ref:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@main
  master-ref:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@master
  short-sha:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@3ba7a64
  upper-sha:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@{VALID_SHA.upper()}
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            rules = [v.rule for v in violations]
            self.assertEqual(
                rules,
                [
                    "reusable-workflow-sha",
                    "reusable-workflow-floating-ref",
                    "reusable-workflow-floating-ref",
                    "reusable-workflow-sha",
                    "reusable-workflow-sha",
                ],
            )

    def test_rejects_missing_or_incomplete_lockfile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
""",
            )
            violations, _ = self._check(root)
            self.assertEqual([v.rule for v in violations], ["lockfile-missing"])

            _write(root, ".github/workflows/actions.lock", _minimal_lock([]))
            violations, _ = self._check(root)
            self.assertEqual([v.rule for v in violations], ["lockfile-workflow-missing"])

            _write(root, ".github/workflows/actions.lock", "workflows: {}\n")
            violations, _ = self._check(root)
            self.assertEqual([v.rule for v in violations], ["lockfile-invalid"])

    def test_rejects_unpinned_composite_action_and_broken_local_refs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                "actions/bad/action.yml",
                """name: Bad
runs:
  using: composite
  steps:
    - uses: actions/setup-node@v6
    - uses: actions/checkout@main
    - uses: $/actions/missing
    - uses: $/actions/bad@v1
""",
            )
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: $/actions/bad
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            self.assertEqual(
                [v.rule for v in violations],
                [
                    "composite-action-sha",
                    "composite-action-sha",
                    "local-target-missing",
                    "local-ref-disallowed",
                ],
            )

    def test_rejects_dynamic_uses_expressions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  a:
    runs-on: ubuntu-latest
    steps:
      - uses: ${{ inputs.action }}
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            violations, _ = self._check(root)
            self.assertEqual([v.rule for v in violations], ["action-format"])

    def test_cli_json_and_annotations_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(
                root,
                ".github/workflows/ci.yml",
                """name: CI
on: [push]
jobs:
  call:
    uses: firstsun-dev/.github/.github/workflows/_cf-worker-v2.yml@main
""",
            )
            _write(root, ".github/workflows/actions.lock", _minimal_lock([".github/workflows/ci.yml"]))
            p = subprocess.run(
                [sys.executable, str(REPO_ROOT / "actions/supply-chain-policy/check_policy.py"), "--root", str(root), "--json"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(p.returncode, 1)
            payload = json.loads(p.stdout)
            self.assertFalse(payload["valid"])
            self.assertEqual(payload["violations"][0]["rule"], "reusable-workflow-floating-ref")

    def test_real_repository_passes_policy(self) -> None:
        # Without allowlist, ONLY the two upstream actions without major tags in _workflow-supply-chain.yml fail.
        strict_violations, _ = self._check(REPO_ROOT)
        self.assertEqual(len(strict_violations), 2, f"Unexpected strict violations: {strict_violations}")
        self.assertTrue(
            all(
                v.file == ".github/workflows/_workflow-supply-chain.yml" and v.rule == "external-action-major-tag"
                for v in strict_violations
            ),
            f"Unexpected strict violations: {strict_violations}",
        )

        # With explicit opt-in allowlist for those two actions, the entire repo passes.
        violations, stats = self._check(REPO_ROOT, allow_non_major=REPO_ALLOW_NON_MAJOR)
        self.assertEqual(violations, [], f"Repo failed policy: {violations}")
        self.assertGreaterEqual(stats["workflows_checked"], 18)


class WorkflowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.wf = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.ci_wf = yaml.safe_load(CI_WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.action = yaml.safe_load(ACTION_PATH.read_text(encoding="utf-8"))

    def test_reusable_workflow_inputs_and_secrets_contract(self) -> None:
        call = self.wf[True]["workflow_call"]
        inputs = call["inputs"]
        for expected in (
            "runner",
            "lockfile_args",
            "policy_check_actions",
            "policy_allow_non_major",
            "zizmor_inputs",
            "zizmor_collect",
            "zizmor_persona",
            "zizmor_min_severity",
            "zizmor_min_confidence",
            "zizmor_online_audits",
            "zizmor_config",
        ):
            self.assertIn(expected, inputs)
        self.assertEqual(inputs["runner"]["default"], "linux")
        self.assertEqual(inputs["lockfile_args"]["default"], "--verify")
        self.assertEqual(inputs["policy_allow_non_major"]["default"], "")
        self.assertEqual(inputs["zizmor_min_severity"]["default"], "medium")
        self.assertIn("LOCKFILE_TOKEN", call["secrets"])
        self.assertFalse(call["secrets"]["LOCKFILE_TOKEN"]["required"])

    def test_runner_routing_and_fork_isolation(self) -> None:
        job = self.wf["jobs"]["supply-chain"]
        expr = job["runs-on"]

        # Same-repo PR with default runner -> linux
        same_pr = {
            "github": {
                "event_name": "pull_request",
                "repository": "firstsun-dev/app",
                "event": {"pull_request": {"head": {"repo": {"full_name": "firstsun-dev/app"}}}},
            },
            "inputs": {"runner": "linux"},
        }
        self.assertEqual(render(expr, same_pr), "linux")

        # Caller override -> ubuntu-latest
        hosted = {**same_pr, "inputs": {"runner": "ubuntu-latest"}}
        self.assertEqual(render(expr, hosted), "ubuntu-latest")

        # Push to main -> linux
        push = {
            "github": {"event_name": "push", "repository": "firstsun-dev/app", "event": {}},
            "inputs": {"runner": "linux"},
        }
        self.assertEqual(render(expr, push), "linux")

        # Fork PR MUST NEVER run on self-hosted linux runner
        fork_pr = {
            "github": {
                "event_name": "pull_request",
                "repository": "firstsun-dev/.github",
                "event": {"pull_request": {"head": {"repo": {"full_name": "attacker/.github"}}}},
            },
            "inputs": {"runner": "linux"},
        }
        self.assertEqual(render(expr, fork_pr), "ubuntu-24.04")

    def test_least_privilege_and_fail_closed_steps(self) -> None:
        self.assertEqual(self.wf.get("permissions"), {"contents": "read"})
        job = self.wf["jobs"]["supply-chain"]
        self.assertEqual(job.get("permissions"), {"contents": "read"})
        self.assertNotIn("continue-on-error", job)

        steps = job["steps"]
        for st in steps:
            self.assertFalse(st.get("continue-on-error", False), f"step must not suppress errors: {st}")

        uses_list = [str(st.get("uses", "")) for st in steps]
        checkout_idx = next(i for i, u in enumerate(uses_list) if u.startswith("actions/checkout@"))
        lock_idx = next(i for i, u in enumerate(uses_list) if u.startswith("github/gh-actions-lock@verify/"))
        policy_idx = next(i for i, u in enumerate(uses_list) if u == "$/actions/supply-chain-policy")
        zizmor_idx = next(i for i, u in enumerate(uses_list) if u.startswith("zizmorcore/zizmor-action@"))

        self.assertLess(checkout_idx, lock_idx)
        self.assertLess(checkout_idx, policy_idx)
        self.assertLess(policy_idx, zizmor_idx)
        self.assertIs(steps[checkout_idx]["with"]["persist-credentials"], False)
        self.assertEqual(
            steps[policy_idx]["with"]["allow_non_major"],
            "${{ inputs.policy_allow_non_major }}",
        )
        self.assertIs(steps[zizmor_idx]["with"]["advanced-security"], False)

    def test_dogfood_ci_workflow_calls_reusable_workflow(self) -> None:
        uses_values = [job.get("uses") for job in self.ci_wf["jobs"].values() if "uses" in job]
        self.assertIn("$/.github/workflows/_workflow-supply-chain.yml", uses_values)

    def test_resolve_config_step_precedence(self) -> None:
        resolve_step = self.action["runs"]["steps"][0]
        script = resolve_step["run"]
        action_dir = ACTION_PATH.parent

        def run_resolve(cwd: Path, explicit: str = "") -> tuple[int, dict[str, str]]:
            out_file = cwd / ".gh_out"
            out_file.write_text("", encoding="utf-8")
            env = {
                **os.environ,
                "EXPLICIT_CONFIG": explicit,
                "GITHUB_ACTION_PATH": str(action_dir),
                "GITHUB_OUTPUT": str(out_file),
            }
            p = subprocess.run(["bash", "-c", script], cwd=cwd, env=env, capture_output=True, text=True)
            outs = dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines() if "=" in line)
            return p.returncode, outs

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. No repo config -> org default
            rc, outs = run_resolve(root)
            self.assertEqual(rc, 0)
            self.assertEqual(outs["zizmor_config_path"], str(action_dir / "zizmor.default.yml"))

            # 2. Repo .github/zizmor.yml overrides org default
            _write(root, ".github/zizmor.yml", "rules: {}\n")
            rc, outs = run_resolve(root)
            self.assertEqual(rc, 0)
            self.assertEqual(outs["zizmor_config_path"], ".github/zizmor.yml")

            # 3. Explicit config overrides repo config
            _write(root, "custom/zizmor.yml", "rules: {}\n")
            rc, outs = run_resolve(root, explicit="custom/zizmor.yml")
            self.assertEqual(rc, 0)
            self.assertEqual(outs["zizmor_config_path"], "custom/zizmor.yml")

            # 4. Missing explicit config fails closed
            rc, _ = run_resolve(root, explicit="does-not-exist.yml")
            self.assertNotEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
