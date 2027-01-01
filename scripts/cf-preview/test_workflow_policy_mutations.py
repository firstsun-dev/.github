"""Positive and negative proof of check-workflows.py: runs on mutated copies of workflows and actions.

Valid equivalent refactors must PASS; each contract violation must FAIL with the matching contract message.
"""
import importlib.util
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

_spec = importlib.util.spec_from_file_location("check_workflows", CHECK)
check_workflows = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_workflows)

V2 = ".github/workflows/_cf-worker-v2.yml"
CI = ".github/workflows/_cf-worker-ci.yml"
DELIVERY = ".github/workflows/_cf-worker-delivery.yml"
MCP = ".github/workflows/_mcp-post-deploy.yml"
ACTION = "actions/cf-deploy/action.yml"
IMAGE = ".github/workflows/_build-image.yml"


def call(d):
    return d[True]["workflow_call"]


def step(job, stage=None, command=None, uses=None):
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
            doc = yaml.load(f, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        fn(doc)
        with open(full, "w") as f:
            yaml.dump(doc, f, Dumper=getattr(yaml, "CSafeDumper", yaml.SafeDumper), **{"sort_keys": False, "width": 10**6, "allow_unicode": True, **dump})

    def check(self):
        errors, _ = check_workflows.check_repo(self.path)
        return (1 if errors else 0), "\n".join(f"FAIL {e}" for e in errors)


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

    def check_cases(self, cases):
        for name, rel, fn, expected in cases:
            with self.subTest(case=name):
                self.fails(rel, fn, expected)

    # ---- CLI entrypoint & equivalent refactors (must PASS) ----------------------------------------------------------------------
    def test_cli_entrypoint_smoke(self):
        p_ok = subprocess.run([sys.executable, CHECK, ROOT], capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
        t = self.tree()
        t.edit(CI, lambda d: d["jobs"]["gate"].update(name="Verdict"))
        p_bad = subprocess.run([sys.executable, CHECK, t.path], capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(p_bad.returncode, 1)
        self.assertIn("Required Check", p_bad.stdout + p_bad.stderr)

    def test_pass_reformatted_yaml(self):
        self.passes(*[(rel, lambda d: None) for rel in (V2, CI, DELIVERY, MCP, ACTION)], width=100, indent=4, default_flow_style=False)

    def test_pass_renamed_display_names(self):
        def rename(rel):
            def fn(d):
                for jid, job in (d.get("jobs") or {"action": d.get("runs", {})}).items():
                    if "name" in job and not ((rel == CI and jid == "gate") or (rel == V2 and jid == "ci")):
                        job["name"] = "Renamed " + str(job["name"]) if "${{" not in str(job["name"]) else job["name"]
                    for i, st in enumerate(job.get("steps", [])):
                        if "name" in st:
                            st["name"] = f"Step number {i}"
            return fn

        self.passes(*[(rel, rename(rel)) for rel in (V2, CI, DELIVERY, MCP, ACTION)])

    def test_pass_renamed_internal_job_ids(self):
        def rename_ci(d):
            d["jobs"]["verdict"] = d["jobs"].pop("gate")
            call(d)["outputs"]["validation"]["value"] = "${{ jobs.verdict.outputs.validation }}"

        def rename_v2(d):
            d["jobs"]["checks"] = d["jobs"].pop("ci")
            for job in d["jobs"].values():
                if isinstance(job.get("needs"), list):
                    job["needs"] = ["checks" if n == "ci" else n for n in job["needs"]]
                elif job.get("needs") == "ci":
                    job["needs"] = "checks"
                if isinstance(job.get("if"), str):
                    job["if"] = job["if"].replace("needs.ci.", "needs.checks.")

        self.passes((CI, rename_ci), (V2, rename_v2))

    def test_pass_reordered_independent_steps(self):
        def swap_action_failures(d):
            steps = d["runs"]["steps"]
            a, b = step(d, command="fail-migrate"), step(d, command="fail-prepublish")
            steps[a], steps[b] = steps[b], steps[a]

        def swap_e2e_setup(d):
            steps = d["jobs"]["e2e"]["steps"]
            steps[0], steps[1] = steps[1], steps[0]

        self.passes((ACTION, swap_action_failures), (CI, swap_e2e_setup))

    def test_pass_additive_non_blocking_refactors(self):
        def edit_ci(d):
            runner = d["jobs"]["gate"]["runs-on"]
            d["jobs"]["advisory"] = {"runs-on": runner, "continue-on-error": True, "steps": [{"run": "echo ok"}]}
            d["jobs"]["post-gate"] = {"needs": ["gate"], "runs-on": runner, "steps": [{"run": "echo post"}]}
            d["jobs"]["gate"]["continue-on-error"] = "${{ false }}"
            d["jobs"]["gate"]["steps"][-1]["continue-on-error"] = False

        self.passes(
            (CI, edit_ci),
            (DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][step(d["jobs"]["deploy"], stage="build")].update(env={"NODE_OPTIONS": "--max-old-space-size=4096"})),
            (DELIVERY, lambda d: d["jobs"]["deploy"]["steps"].insert(1, {"run": "echo hello"})),
            (V2, lambda d: d["jobs"]["migration"]["steps"].insert(1, {"run": "echo hello"})),
            (V2, lambda d: call(d)["inputs"].update(note={"type": "string", "default": ""})),
        )

    def test_pass_gate_enforces_additional_blocking_job(self):
        def add_sec(d):
            d["jobs"]["security"] = {"runs-on": d["jobs"]["gate"]["runs-on"], "steps": [{"run": "echo sec"}]}
            d["jobs"]["gate"]["needs"].append("security")
            st = d["jobs"]["gate"]["steps"][-1]
            st["env"]["SEC"] = "${{ needs.security.result }}"
            st["run"] = '[ "$SEC" = success ] || { echo "::error::SEC=$SEC"; exit 1; }\n' + st["run"]

        self.passes((CI, add_sec))

    # ---- contract violations (must FAIL with the matching contract message) -------------------------------------------------------
    def test_fail_ci_gate_contracts(self):
        def add_ignored_sec(d):
            d["jobs"]["security"] = {"runs-on": d["jobs"]["gate"]["runs-on"], "steps": [{"run": "echo sec"}]}
            d["jobs"]["gate"]["needs"].append("security")
            d["jobs"]["gate"]["steps"][-1]["env"]["SEC"] = "${{ needs.security.result }}"

        self.check_cases([
            ("renamed gate display name", CI, lambda d: d["jobs"]["gate"].update(name="Verdict"), "Required Check"),
            ("renamed ci call display name", V2, lambda d: d["jobs"]["ci"].update(name="Checks"), "Required Check"),
            ("transitive need only", CI, lambda d: (d["jobs"]["gate"]["needs"].remove("e2e"), d["jobs"]["test"]["needs"].append("e2e")), "must need every required job directly"),
            ("gate without always", CI, lambda d: d["jobs"]["gate"].pop("if"), "must run under always"),
            ("gate ignores result", CI, lambda d: d["jobs"]["gate"]["steps"][-1]["env"].pop("E2E"), "no step reads needs.e2e.result"),
            ("unconditional passed output", CI, lambda d: d["jobs"]["gate"]["steps"][-1].update(run='echo "validation=passed" >> "$GITHUB_OUTPUT"'), "must fail closed and NOT output validation=passed"),
            ("missing validation output", CI, lambda d: d["jobs"]["gate"]["steps"][-1].update(run='node "$TOOLS_DIR/stages.mjs" gate >/dev/null'), "must succeed and output validation=passed"),
            ("hardcoded gate output", CI, lambda d: d["jobs"]["gate"]["outputs"].update(validation="passed"), "must fail closed and NOT output validation=passed"),
            ("gate continue-on-error true", CI, lambda d: d["jobs"]["gate"]["steps"][-1].update({"continue-on-error": True}), "must not use continue-on-error"),
            ("gate conditional continue-on-error", CI, lambda d: d["jobs"]["gate"]["steps"][-1].update({"continue-on-error": "${{ github.event_name == 'pull_request' }}"}), "must not use continue-on-error"),
            ("verify stage continue-on-error", CI, lambda d: d["jobs"]["verify"].update({"continue-on-error": True}), "required job 'verify' must not use continue-on-error"),
            ("verify step continue-on-error", CI, lambda d: d["jobs"]["verify"]["steps"][-1].update({"continue-on-error": True}), "required job 'verify' step .* must not use continue-on-error"),
            ("e2e step conditional continue-on-error", CI, lambda d: d["jobs"]["e2e"]["steps"][-2].update({"continue-on-error": "${{ github.event_name == 'pull_request' }}"}), "required job 'e2e' step 'E2E tests' must not use continue-on-error"),
            ("plan job continue-on-error", CI, lambda d: d["jobs"]["plan"].update({"continue-on-error": True}), "required job 'plan' must not use continue-on-error"),
            ("plan step continue-on-error", CI, lambda d: d["jobs"]["plan"]["steps"][-1].update({"continue-on-error": True}), "required job 'plan' step 'plan' must not use continue-on-error"),
            ("e2e failure mapped to success", CI, lambda d: d["jobs"]["gate"]["steps"][-1]["env"].update(E2E="${{ needs.e2e.result == 'failure' && 'success' || needs.e2e.result }}"), "when e2e failure"),
            ("ignored additional blocking job", CI, add_ignored_sec, "additional blocking job 'security' finished 'failure'"),
        ])

    def test_fail_credential_and_runner_contracts(self):
        self.check_cases([
            ("secret in build step", DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][step(d["jobs"]["deploy"], stage="build")].update(env={"T": "${{ secrets.CLOUDFLARE_API_TOKEN }}"}), "may only reach precheck / migrate / publish"),
            ("sensitive env name in build", DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][step(d["jobs"]["deploy"], stage="build")].update(env={"API_TOKEN": "literal"}), "must not carry credentials or sensitive variables"),
            ("credential env from vars", DELIVERY, lambda d: d["jobs"]["deploy"]["env"].update(CLOUDFLARE_API_TOKEN="${{ vars.TOKEN }}"), "never job-level env"),
            ("github token in job env", DELIVERY, lambda d: d["jobs"]["deploy"]["env"].update(X="${{ github.token }}"), "never job-level env"),
            ("secrets in app-smoke", DELIVERY, lambda d: d["jobs"]["app-smoke"]["env"].update(X="${{ toJSON(secrets) }}"), "must not reference any credential"),
            ("app-smoke extra permission", DELIVERY, lambda d: d["jobs"]["app-smoke"]["permissions"].update(deployments="write"), "must be subset of"),
            ("artifact upload in deploy", DELIVERY, lambda d: d["jobs"]["deploy"]["steps"].append({"uses": "actions/upload-artifact@v7"}), "must not use GitHub Actions artifacts"),
            ("deploy continue-on-error", DELIVERY, lambda d: d["jobs"]["deploy"].update({"continue-on-error": True}), "must not use continue-on-error"),
            ("fork runner from input (delivery)", DELIVERY, lambda d: d["jobs"]["deploy"].update({"runs-on": "${{ inputs.runner }}"}), "for a FORK pull request"),
            ("fork runner from input (ci gate)", CI, lambda d: d["jobs"]["gate"].update({"runs-on": "${{ inputs.runner }}"}), "for a FORK pull request"),
            ("fork detection off in ci plan", CI, lambda d: d["jobs"]["plan"]["steps"][-1]["env"].update(IS_FORK="false"), "for a FORK pull request"),
        ])

    def test_fail_gating_and_engine_contracts(self):
        self.check_cases([
            ("migrate after failed ci", V2, lambda d: d["jobs"]["migration"].update({"if": "always() && needs.plan.outputs.has_migrations == 'true'"}), "Migrate .* must NOT run when"),
            ("migrate when plan failed", V2, lambda d: d["jobs"]["migration"].update({"if": d["jobs"]["migration"]["if"].replace("needs.plan.result == 'success' && ", "")}), "Migrate .* must NOT run when Plan failed"),
            ("migrate when ci cancelled", V2, lambda d: d["jobs"]["migration"].update({"if": d["jobs"]["migration"]["if"].replace("needs.ci.result == 'success'", "needs.ci.result != 'failure'")}), "Migrate .* must NOT run when CI cancelled"),
            ("delivery when migrate failed", V2, lambda d: d["jobs"]["delivery"].update({"if": d["jobs"]["delivery"]["if"].replace(" && (needs.migration.result == 'success' || needs.migration.result == 'skipped')", "")}), "Delivery .* must NOT run when Migrate failed"),
            ("delivery when has_delivery false", V2, lambda d: d["jobs"]["delivery"].update({"if": d["jobs"]["delivery"]["if"].replace("needs.plan.outputs.has_delivery == 'true' && ", "")}), "Delivery .* must NOT run when has_delivery is false"),
            ("delivery blocks verify", V2, lambda d: d["jobs"]["delivery"].update({"if": d["jobs"]["delivery"]["if"].replace("inputs.pipeline_phase == 'verify' || ", "")}), "Delivery .* must run in happy path \\(phase=verify\\)"),
            ("release in deploy phase", V2, lambda d: d["jobs"]["release"].update({"if": d["jobs"]["release"]["if"].replace(" && inputs.pipeline_phase != 'deploy'", "")}), "Release must NOT run when pipeline_phase is deploy"),
            ("release after rollback", V2, lambda d: d["jobs"]["release"].update({"if": d["jobs"]["release"]["if"].replace(" && needs.delivery.outputs.rollback_result == ''", "")}), "Release must NOT run when rollback"),
            ("plan for fork pr", V2, lambda d: d["jobs"]["plan"].update({"if": d["jobs"]["plan"]["if"].replace("github.event.pull_request.head.repo.full_name == github.repository && ", "")}), "Plan .* must NOT run for fork PR"),
            ("plan for dependabot pr", V2, lambda d: d["jobs"]["plan"].update({"if": d["jobs"]["plan"]["if"].replace(" && github.actor != 'dependabot[bot]'", "")}), "Plan .* must NOT run for dependabot\\[bot\\] PR"),
            ("plan actor forwarding dropped", V2, lambda d: d["jobs"]["plan"]["steps"][-2]["env"].pop("ACTOR"), "must pass github.actor via --actor"),
            ("init actor forwarding dropped", ACTION, lambda d: d["runs"]["steps"][step(d, command="init")]["env"].pop("CFV2_ACTOR"), "must forward github.actor via CFV2_ACTOR"),
            ("delivery smoke in deploy phase", DELIVERY, lambda d: d["jobs"]["smoke"].update({"if": d["jobs"]["smoke"]["if"].replace(" && inputs.phase != 'deploy'", "")}), "phase 'deploy' job gating"),
            ("setup in publish stage", ACTION, lambda d: d["runs"]["steps"][step(d, uses="$/actions/setup")].update({"if": "inputs.stage != 'verify'"}), "stage publish .* must not install"),
            ("guard start in build", ACTION, lambda d: d["runs"]["steps"][step(d, command="guard start")].update({"if": "inputs.stage != 'verify'"}), "must not run in token-less"),
            ("artifact-verify after prepare", ACTION, lambda d: d["runs"]["steps"].insert(step(d, command="prepare") + 1, d["runs"]["steps"].pop(step(d, command="artifact-verify"))), "verified BEFORE prepare"),
            ("missing guard before-publish", ACTION, lambda d: d["runs"]["steps"].pop(step(d, command="guard before-publish")), "guard before-publish"),
        ])

    def test_fail_smoke_checkout_pr_concurrency_mcp_contracts(self):
        def report_same(d):
            for st in d["jobs"]["smoke"]["steps"]:
                if st.get("id") == "report":
                    st["run"] = 'echo "name=smoke-report" >> "$GITHUB_OUTPUT"'

        self.check_cases([
            ("preview smoke credentials", DELIVERY, lambda d: d["jobs"]["smoke"]["steps"][step(d["jobs"]["smoke"], stage="verify")]["with"].update(smoke_password="${{ secrets.SMOKE_PASSWORD }}"), "must not pass SMOKE_PASSWORD for a Preview"),
            ("preview checkout in smoke", DELIVERY, lambda d: d["jobs"]["smoke"]["steps"][step(d["jobs"]["smoke"], uses="actions/checkout")].update({"if": "steps.go.outputs.go == 'true'"}), "must not check out a Preview"),
            ("smoke_env from input", DELIVERY, lambda d: d["jobs"]["smoke"]["steps"][step(d["jobs"]["smoke"], stage="verify")]["with"].update(smoke_env="${{ inputs.inputs_json }}"), "must reference only secrets.SMOKE_ENV"),
            ("preview secrets reach smoke", DELIVERY, lambda d: d["jobs"]["smoke"]["steps"][step(d["jobs"]["smoke"], stage="verify")]["with"].update(preview_secrets="x"), "must not receive PREVIEW_SECRETS"),
            ("rollback for preview", DELIVERY, lambda d: d["jobs"]["rollback"].update({"if": d["jobs"]["rollback"]["if"].replace(" && fromJSON(inputs.descriptor).target == 'production'", "")}), "must NOT run for a Preview"),
            ("rollback ignores gate_blocked", DELIVERY, lambda d: d["jobs"]["rollback"].update({"if": d["jobs"]["rollback"]["if"].replace(" && fromJSON(needs.smoke.outputs.smoke_json || '{}').gate_blocked != 'true'", "")}), "blocked cross-service gate"),
            ("checkout pr head", DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][0]["with"].update(ref="${{ github.event.pull_request.head.sha || github.sha }}"), "not the PR head"),
            ("persisted checkout creds", DELIVERY, lambda d: d["jobs"]["deploy"]["steps"][0]["with"].pop("persist-credentials"), "persist-credentials"),
            ("report name not unique", DELIVERY, report_same, "not unique"),
            ("missing pr env", V2, lambda d: d["jobs"]["migration"]["env"].pop("PR_NUMBER"), "missing PR_NUMBER"),
            ("pr head sha uses merge sha", V2, lambda d: d["jobs"]["migration"]["env"].update(PR_HEAD_SHA="${{ github.sha }}"), "PR_HEAD_SHA="),
            ("missing pr permission", V2, lambda d: d["jobs"]["migration"]["permissions"].pop("pull-requests"), "without pull-requests read permission"),
            ("dev_on_pr without dev", V2, lambda d: d["jobs"]["ci"]["with"].update(dev_on_pr="${{ inputs.dev_on_pr }}"), "depends on inputs.dev_on_pr"),
            ("native dev concurrency dropped", V2, lambda d: d["concurrency"].update(group=d["concurrency"]["group"].replace("inputs.dev_driver != 'none'", "inputs.dev_driver == 'worker'")), "differs from runLockGroup|Native Dev"),
            ("dependabot pr lock group dropped", V2, lambda d: d["concurrency"].update(group=d["concurrency"]["group"].replace(" && github.actor != 'dependabot[bot]'", "")), "differs from runLockGroup|dependabot\\[bot\\] PR"),
            ("run group drifts from js", V2, lambda d: d["concurrency"].update(group=d["concurrency"]["group"].replace("cfv2-prod-{0}", "cfv2-live-{0}")), "differs from runLockGroup"),
            ("mcp without production guard", MCP, lambda d: d["jobs"]["upstream-smoke"].update({"if": d["jobs"]["upstream-smoke"]["if"].replace(" && inputs.deploy_target == 'production'", "")}), r"upstream-smoke.* must NOT run when the target is a Preview"),
            ("mcp continue-on-error", MCP, lambda d: d["jobs"]["portal"]["steps"][-1].update({"continue-on-error": True}), "must not continue-on-error"),
            ("mcp lock per app", MCP, lambda d: d["jobs"]["portal"]["concurrency"].update(group="mcp-portal-${{ inputs.app_name }}"), "sharing a portal_key"),
        ])

    def test_fail_stage_routing_contracts(self):
        def runs_on(jid, value):
            return lambda d: d["jobs"][jid].update({"runs-on": value})

        any_runner = "${{ inputs.runner != '' && 'ci-standard' || inputs.runner }}"
        opt_in = "${{ vars.CI_STAGE_ROUTING == 'v1' && inputs.runner == 'linux' && 'ci-standard' || inputs.runner }}"
        self.check_cases([
            ("E2E routed as standard", CI, runs_on("e2e", "${{ needs.plan.outputs.runner }}"), "must be the heavy class"),
            ("verify routed as heavy", CI, runs_on("verify", "${{ needs.plan.outputs.e2e_runner }}"), "must be the standard class"),
            ("a job is not routed", V2, runs_on("migration", "${{ inputs.runner }}"), "must be the standard class"),
            ("routing needs a caller-side variable", V2, runs_on("release", opt_in), "must be the standard class"),
            ("routing overrides a custom pool", DELIVERY, runs_on("rollback", any_runner), "must be the caller runner"),
            ("the plan step loses the caller runner", CI, lambda d: d["jobs"]["plan"]["steps"][step(d["jobs"]["plan"], uses="cf-tools") + 1]["env"].pop("RUNNER"), "must be the caller runner"),
            ("routing evaluated before the fork guard", DELIVERY, runs_on("deploy", "${{ inputs.runner == 'linux' && 'ci-standard' || inputs.runner }}"), "for a FORK pull request"),
        ])

    def test_fail_verify_combine_contracts(self):
        self.check_cases([
            ("v2 non-empty default breaks opt-in", V2, lambda d: call(d)["inputs"]["combine_verify_tasks"].update(default="lint,typecheck"), "empty default"),
            ("v2 drops combine_verify_tasks forwarding", V2, lambda d: d["jobs"]["ci"]["with"].pop("combine_verify_tasks"), "must forward inputs.combine_verify_tasks"),
            ("v2 drops combine_verify_id forwarding", V2, lambda d: d["jobs"]["ci"]["with"].pop("combine_verify_id"), "must forward inputs.combine_verify_id"),
            ("ci plan drops COMBINE_VERIFY_TASKS env", CI, lambda d: d["jobs"]["plan"]["steps"][-1]["env"].pop("COMBINE_VERIFY_TASKS"), "combine_verify_tasks did not combine"),
            ("ci plan drops COMBINE_VERIFY_ID env", CI, lambda d: d["jobs"]["plan"]["steps"][-1]["env"].pop("COMBINE_VERIFY_ID"), "combine_verify_id did not reach"),
            ("ci verify drops tasks_json forwarding", CI, lambda d: d["jobs"]["verify"]["steps"][step(d["jobs"]["verify"], uses="cf-ci-check")]["with"].pop("tasks_json"), "must forward matrix.task.tasks_json"),
        ])

    def test_fail_build_image_contracts(self):
        def job(d):
            return d["jobs"]["build"]

        def build_with(d):
            return job(d)["steps"][step(job(d), uses="docker/build-push-action")]["with"]

        def by_id(d, sid):
            return next(st for st in job(d)["steps"] if st.get("id") == sid)

        def auth_script(d, old, new):
            st = by_id(d, "docker-config")
            assert old in st["run"], old
            st["run"] = st["run"].replace(old, new)

        hosted_when_fork = "github.event.pull_request && github.event.pull_request.head.repo.full_name != github.repository && 'ubuntu-24.04'"
        self.check_cases([
            ("fork reaches self-hosted", IMAGE, lambda d: job(d).update({"runs-on": "ci-heavy"}), "for a fork pull_request; must be 'ubuntu-24.04'"),
            ("pull_request only guard", IMAGE, lambda d: job(d).update({"runs-on": "${{ github.event_name == 'pull_request' && github.event.pull_request.head.repo.full_name != github.repository && 'ubuntu-24.04' || 'ci-heavy' }}"}), "fork pull_request_target"),
            ("fork on an unapproved hosted label", IMAGE, lambda d: job(d).update({"runs-on": job(d)["runs-on"].replace("ubuntu-24.04", "ubuntu-latest")}), "must be 'ubuntu-24.04'"),
            ("standard runner", IMAGE, lambda d: job(d).update({"runs-on": job(d)["runs-on"].replace("ci-heavy", "ci-standard")}), "must be 'ci-heavy'"),
            ("caller picks the runner", IMAGE, lambda d: job(d).update({"runs-on": "${{ " + hosted_when_fork + " || inputs.runner || 'ci-heavy' }}"}), "runner is chosen here"),
            ("fork can push", IMAGE, lambda d: build_with(d).update(push="${{ inputs.push }}"), "must not push for a fork"),
            ("fork logs in", IMAGE, lambda d: by_id(d, "login").pop("if"), "must not (log in|receive secrets)"),
            ("fork copies the runner auth", IMAGE, lambda d: auth_script(d, '[ "$TRUSTED" = true ] && ', ""), "must not copy the runner's Docker auth"),
            ("runner auth no longer copied", IMAGE, lambda d: auth_script(d, '[ "$TRUSTED" = true ]', "false"), "trusted push must get the runner's Docker auth"),
            ("secret reaches a fork build", IMAGE, lambda d: build_with(d).update({"build-args": "T=${{ secrets.REGISTRY_PASSWORD }}"}), "must not receive secrets"),
            ("checkout persists the token", IMAGE, lambda d: job(d)["steps"][step(job(d), uses="actions/checkout")]["with"].pop("persist-credentials"), "persist-credentials"),
        ])

    def test_unsupported_expression_fails_closed(self):
        for name, rel, fn, expected in [
            ("unsupported function in runs-on", DELIVERY, lambda d: d["jobs"]["deploy"].update({"runs-on": "${{ hashFiles('x') }}"}), r"FAIL check_runners: could not be evaluated \(Unsupported"),
            ("mixed-type 1 == '1' fails closed", V2, lambda d: d["jobs"]["migration"].update({"if": "always() && (1 == '1' || needs.ci.result == 'success')"}), r"FAIL check_gating: could not be evaluated \(Unsupported: mixed-type equality"),
            ("mixed-type null == false fails closed", V2, lambda d: d["jobs"]["migration"].update({"if": "always() && (null == false || needs.ci.result == 'success')"}), r"FAIL check_gating: could not be evaluated \(Unsupported: mixed-type equality"),
        ]:
            with self.subTest(case=name):
                t = self.tree()
                t.edit(rel, fn)
                rc, out = t.check()
                self.assertEqual(rc, 1, out)
                self.assertRegex(out, expected)


if __name__ == "__main__":
    unittest.main()
