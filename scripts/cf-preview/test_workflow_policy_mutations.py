"""Positive and negative proof of check-workflows.py: it runs on a COPY of the workflows and actions, mutated.

Equivalent refactors (names, order of independent steps, formatting, unrelated additions) must PASS; each contract violation must FAIL
with the message of the contract it breaks - a mutation that fails for another reason (or crashes the checker) proves nothing.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CHECK = os.path.join(HERE, "check-workflows.py")

V2 = ".github/workflows/_cf-worker-v2.yml"
CI = ".github/workflows/_cf-worker-ci.yml"
DELIVERY = ".github/workflows/_cf-worker-delivery.yml"
MCP = ".github/workflows/_mcp-post-deploy.yml"
ACTION = "actions/cf-deploy/action.yml"


def call(d):
    return d[True]["workflow_call"]


def step(job, stage=None, command=None, uses=None):
    """Index of a step by what it does (never by name)."""
    steps = job["steps"] if "steps" in job else job["runs"]["steps"]
    for i, st in enumerate(steps):
        if stage and (st.get("with") or {}).get("stage") == stage:
            return i
        if command and f'engine.sh" {command}' in str(st.get("run", "")):
            return i
        if uses and uses in str(st.get("uses", "")):
            return i
    raise LookupError(f"no step {stage or command or uses}")


class Tree:
    def __init__(self, path):
        self.path = path

    def edit(self, rel, fn, **dump):
        full = os.path.join(self.path, rel)
        with open(full) as f:
            doc = yaml.safe_load(f)
        fn(doc)
        with open(full, "w") as f:
            yaml.safe_dump(doc, f, **{"sort_keys": False, "width": 10**6, "allow_unicode": True, **dump})

    def check(self):
        p = subprocess.run([sys.executable, CHECK, self.path], capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        return p.returncode, p.stdout + p.stderr


class Mutations(unittest.TestCase):
    def tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for rel in (".github/workflows", "actions"):
            shutil.copytree(os.path.join(ROOT, rel), os.path.join(tmp.name, rel), ignore=shutil.ignore_patterns("node_modules"))
        modules = "actions/cf-preview/node_modules"
        os.symlink(os.path.join(ROOT, modules), os.path.join(tmp.name, modules))
        return Tree(tmp.name)

    def passes(self, *edits, **dump):
        t = self.tree()
        for rel, fn in edits:
            t.edit(rel, fn, **dump)
        rc, out = t.check()
        self.assertEqual(rc, 0, out)

    def fails(self, rel, fn, expected):
        t = self.tree()
        t.edit(rel, fn)
        rc, out = t.check()
        self.assertEqual(rc, 1, out)
        self.assertNotIn("could not be evaluated", out)
        self.assertRegex(out, expected)

    # ---- equivalent refactors: must PASS ----------------------------------------------------------------------------------------
    def test_pass_unmodified(self):
        self.passes()

    def test_pass_reformatted_yaml(self):
        self.passes(*[(rel, lambda d: None) for rel in (V2, CI, DELIVERY, MCP, ACTION)], width=100, indent=4, default_flow_style=False)

    def test_pass_renamed_display_names(self):
        def rename(d):
            for job in (d.get("jobs") or {"action": d.get("runs", {})}).values():
                if "name" in job:
                    job["name"] = "Renamed " + str(job["name"]) if "${{" not in str(job["name"]) else job["name"]
                for i, st in enumerate(job.get("steps", [])):
                    if "name" in st:
                        st["name"] = f"Step number {i}"

        self.passes(*[(rel, rename) for rel in (V2, CI, DELIVERY, MCP, ACTION)])

    def test_pass_renamed_gate_display_name(self):
        self.passes((CI, lambda d: d["jobs"]["gate"].update(name="Verdict")))

    def test_pass_reordered_independent_steps(self):
        def swap(d):  # failure reporting and the report step do not depend on each other's position relative to cleanup
            steps = d["runs"]["steps"]
            steps[-1], steps[-2] = steps[-2], steps[-1]

        def swap_setup(d):  # the two E2E imports are independent
            steps = d["jobs"]["e2e"]["steps"]
            steps[0], steps[1] = steps[1], steps[0]

        self.passes((ACTION, swap), (CI, swap_setup))

    def test_pass_unrelated_step_without_credentials(self):
        extra = {"run": "echo hello"}
        self.passes((DELIVERY, lambda d: d["jobs"]["deploy"]["steps"].insert(1, dict(extra))), (V2, lambda d: d["jobs"]["migration"]["steps"].insert(1, dict(extra))))

    def test_pass_unrelated_stage_without_credentials(self):
        def add(d):
            steps = d["jobs"]["deploy"]["steps"]
            other = {k: v for k, v in steps[step(d["jobs"]["deploy"], stage="build")].items() if k != "id"}
            other["with"] = {**other["with"], "stage": "lint-report"}
            steps.insert(1, other)

        self.passes((DELIVERY, add))

    def test_pass_harmless_input_with_default(self):
        self.passes((V2, lambda d: call(d)["inputs"].update(note={"type": "string", "default": ""})))

    # ---- contract violations: must FAIL ------------------------------------------------------------------------------------------
    def test_fail_gate_drops_a_need(self):
        self.fails(CI, lambda d: d["jobs"]["gate"]["needs"].remove("e2e"), "must need every other job directly")

    def test_fail_gate_without_always(self):
        self.fails(CI, lambda d: d["jobs"]["gate"].pop("if"), "must run under always")

    def test_fail_gate_ignores_a_result(self):
        self.fails(CI, lambda d: d["jobs"]["gate"]["steps"][-1]["env"].pop("E2E"), "no step reads needs.e2e.result")

    def test_fail_credential_in_build_step(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][step(d["jobs"]["deploy"], stage="build")].update(env={"T": "${{ secrets.CLOUDFLARE_API_TOKEN }}"}),
                   "may only reach the precheck / migrate / publish")

    def test_fail_credential_named_env_from_a_variable(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["env"].update(CLOUDFLARE_API_TOKEN="${{ vars.TOKEN }}"), "never job-level env")

    def test_fail_preview_secrets_reach_smoke(self):
        def leak(d):
            job = d["jobs"]["smoke"]
            job["steps"][step(job, stage="verify")]["with"]["preview_secrets"] = "x"

        self.fails(DELIVERY, leak, "must not receive PREVIEW_SECRETS")

    def test_fail_credential_in_job_env(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["env"].update(X="${{ github.token }}"), "never job-level env")

    def test_fail_credential_in_app_smoke(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["app-smoke"]["env"].update(X="${{ secrets['CLOUDFLARE_API_TOKEN'] }}"), "must not reference any credential")

    def test_fail_whole_secrets_context_in_app_smoke(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["app-smoke"]["env"].update(X="${{ toJSON(secrets) }}"), "must not reference any credential")

    def test_fail_app_smoke_extra_permission(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["app-smoke"]["permissions"].update(deployments="write"), "subset of")

    def test_fail_artifact_upload_in_deploy(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["steps"].append({"uses": "actions/upload-artifact@v7"}), "must not use GitHub Actions artifacts")

    def test_fail_fork_runner_from_input(self):
        for rel, jid in ((DELIVERY, "deploy"), (DELIVERY, "app-smoke"), (CI, "plan"), (CI, "gate")):
            with self.subTest(job=jid):
                self.fails(rel, lambda d, j=jid: d["jobs"][j].update({"runs-on": "${{ inputs.runner }}"}), "for a FORK pull request")

    def test_fail_fork_detection_off_in_ci_plan(self):
        self.fails(CI, lambda d: d["jobs"]["plan"]["steps"][-1]["env"].update(IS_FORK="false"), "for a FORK pull request")

    def test_fail_migrate_runs_after_failed_ci(self):
        self.fails(V2, lambda d: d["jobs"]["migration"].update({"if": "always() && needs.plan.outputs.has_migrations == 'true'"}), "Migrate .* must NOT run when CI failed")

    def test_fail_delivery_runs_after_failed_migration(self):
        def drop(d):
            job = d["jobs"]["delivery"]
            job["if"] = job["if"].replace(" && (needs.migration.result == 'success' || needs.migration.result == 'skipped')", "")

        self.fails(V2, drop, "Delivery .* must NOT run when Migrate failed")

    def test_fail_release_after_rollback(self):
        def drop(d):
            job = d["jobs"]["release"]
            job["if"] = job["if"].replace(" && needs.delivery.outputs.rollback_result == ''", "")

        self.fails(V2, drop, "Release must NOT run when a rollback")

    def test_fail_smoke_credentials_for_preview(self):
        def leak(d):
            job = d["jobs"]["smoke"]
            job["steps"][step(job, stage="verify")]["with"]["smoke_password"] = "${{ secrets.SMOKE_PASSWORD }}"

        self.fails(DELIVERY, leak, "must not pass SMOKE_PASSWORD for a Preview")

    def test_fail_preview_checkout_in_smoke(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["smoke"]["steps"][step(d["jobs"]["smoke"], uses="actions/checkout")].update({"if": "steps.go.outputs.go == 'true'"}),
                   "must not check out a Preview")

    def test_fail_smoke_env_from_input(self):
        def swap(d):
            job = d["jobs"]["smoke"]
            job["steps"][step(job, stage="verify")]["with"]["smoke_env"] = "${{ inputs.inputs_json }}"

        self.fails(DELIVERY, swap, "must reference only secrets.SMOKE_ENV")

    def test_fail_rollback_for_preview(self):
        def widen(d):
            job = d["jobs"]["rollback"]
            job["if"] = job["if"].replace(" && fromJSON(inputs.descriptor).target == 'production'", "")

        self.fails(DELIVERY, widen, "must NOT run for a Preview")

    def test_fail_setup_in_publish_stage(self):
        self.fails(ACTION, lambda d: d["runs"]["steps"][step(d, uses="$/actions/setup")].update({"if": "inputs.stage != 'verify'"}), "stage publish .* must not install")

    def test_fail_guard_start_in_build(self):
        self.fails(ACTION, lambda d: d["runs"]["steps"][step(d, command="guard start")].update({"if": "inputs.stage != 'verify'"}), "must not run in the token-less")

    def test_fail_artifact_verify_after_prepare(self):
        def move(d):
            steps = d["runs"]["steps"]
            verify = steps.pop(step(d, command="artifact-verify"))
            steps.insert(step(d, command="prepare") + 1, verify)

        self.fails(ACTION, move, "must be verified BEFORE prepare")

    def test_fail_no_guard_before_publish(self):
        self.fails(ACTION, lambda d: d["runs"]["steps"].pop(step(d, command="guard before-publish")), "guard before-publish")

    def test_fail_checkout_of_pr_head(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][0]["with"].update(ref="${{ github.event.pull_request.head.sha || github.sha }}"), "not the PR head")

    def test_fail_persisted_checkout_credentials(self):
        self.fails(DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][0]["with"].pop("persist-credentials"), "persist-credentials")

    def test_fail_report_name_not_unique(self):
        def same(d):
            job = d["jobs"]["smoke"]
            for st in job["steps"]:
                if st.get("id") == "report":
                    st["run"] = 'echo "name=smoke-report" >> "$GITHUB_OUTPUT"'

        self.fails(DELIVERY, same, "not unique")

    def test_fail_missing_pr_env(self):
        self.fails(V2, lambda d: d["jobs"]["migration"]["env"].pop("PR_NUMBER"), "without PR_NUMBER")

    def test_fail_missing_pr_permission(self):
        self.fails(V2, lambda d: d["jobs"]["migration"]["permissions"].pop("pull-requests"), "pull-requests read permission")

    def test_fail_dev_on_pr_without_a_dev(self):
        self.fails(V2, lambda d: d["jobs"]["ci"]["with"].update(dev_on_pr="${{ inputs.dev_on_pr }}"), "depends on inputs.dev_on_pr")

    def test_fail_mcp_job_without_production_guard(self):
        def drop(d):
            job = d["jobs"]["upstream-smoke"]
            job["if"] = job["if"].replace(" && inputs.deploy_target == 'production'", "")

        # the message itself is the regression: MCP failures used to exit 1 without printing anything
        self.fails(MCP, drop, r"FAIL .*upstream-smoke.* must NOT run when the target is a Preview")

    def test_fail_mcp_continue_on_error(self):
        self.fails(MCP, lambda d: d["jobs"]["portal"]["steps"][-1].update({"continue-on-error": True}), "must not continue-on-error")

    def test_fail_mcp_lock_per_app(self):
        self.fails(MCP, lambda d: d["jobs"]["portal"]["concurrency"].update(group="mcp-portal-${{ inputs.app_name }}"), "sharing a portal_key")

    def test_fail_run_group_drifts_from_js_twin(self):
        def drift(d):
            d["concurrency"]["group"] = d["concurrency"]["group"].replace("cfv2-prod-{0}", "cfv2-live-{0}")

        self.fails(V2, drift, "differs from runLockGroup")

    def test_unsupported_expression_fails_closed(self):
        t = self.tree()
        t.edit(DELIVERY, lambda d: d["jobs"]["deploy"].update({"runs-on": "${{ hashFiles('x') }}"}))
        rc, out = t.check()
        self.assertEqual(rc, 1, out)
        self.assertRegex(out, r"FAIL check_runners: could not be evaluated \(Unsupported")


if __name__ == "__main__":
    unittest.main()
