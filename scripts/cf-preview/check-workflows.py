#!/usr/bin/env python3
"""Contract checks of this repository's reusable-workflow pipeline that actionlint cannot make.

    usage: check-workflows.py [repository root]      (default: the current directory)

Evaluates behaviour (stage, outputs, engine subcommands, `if:` / `runs-on:` / `env:` / `with:` / concurrency) rather than
wording or formatting. Relies on `actionlint` for workflow syntax, `inputs.*`, `needs:`, and non-`uses:` output refs, and
on `gha_expr.py` (minimal fail-closed subset) for expression evaluation. See docs/testing-standards.md.
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

import yaml

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gha_expr import condition, expressions, references, render  # noqa: E402

YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
V2 = ".github/workflows/_cf-worker-v2.yml"
CI = ".github/workflows/_cf-worker-ci.yml"
DELIVERY = ".github/workflows/_cf-worker-delivery.yml"
MCP = ".github/workflows/_mcp-post-deploy.yml"
BUILD_IMAGE = ".github/workflows/_build-image.yml"
IMAGE_RUNNER, IMAGE_FORK_RUNNER = "ci-heavy", "ubuntu-24.04"
ACTION = "actions/cf-deploy/action.yml"
STAGES_JS = "actions/cf-preview/stages.mjs"
SHA, HEAD_SHA = "1" * 40, "2" * 40
REPO, FORK_REPO = "o/r", "fork/r"
TARGETS = ("preview", "production", "dev")
ENGINE_TARGET = {"preview": "preview", "production": "prod", "dev": "dev"}
SMOKE_SECRETS = ("SMOKE_USERNAME", "SMOKE_PASSWORD", "PREVIEW_SECRETS")
BUILD_FORBIDDEN_ENV = re.compile(r"(CLOUDFLARE_|GH_TOKEN|GITHUB_TOKEN|PREVIEW_SECRETS|SMOKE_|CF_ACCESS|KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH|COOKIE|SESSION|PRIVATE|PROBE_HEADERS)", re.I)


def call(d):
    return d[True]["workflow_call"]  # PyYAML parses `on` as True


def needs_of(job):
    n = job.get("needs") or []
    return [n] if isinstance(n, str) else list(n)


def steps_of(job):
    return job.get("steps") or []


def uses_action(step, name):
    return str(step.get("uses", "")).rstrip("/").endswith(f"/actions/{name}")


def is_checkout(step):
    return str(step.get("uses", "")).startswith("actions/checkout@")


def is_upload(step):
    return str(step.get("uses", "")).startswith("actions/upload-artifact@")


def refs_in(value):
    out = set()
    if isinstance(value, dict):
        for k, v in value.items():
            out |= references(v, bare=True) if k == "if" and isinstance(v, str) else refs_in(v)
    elif isinstance(value, list):
        for v in value:
            out |= refs_in(v)
    elif isinstance(value, str):
        out |= references(value)
    return out


def is_credential_ref(ref):
    r = ref.lower()
    return r in ("secrets", "github", "github.token") or r.startswith(("secrets.", "github.token."))


def credentials_in(node):
    return sorted(r for r in refs_in(node) if is_credential_ref(r))


def credential_names(node):
    return sorted(k for k in (node.get("env") or {}) if re.match(r"(CLOUDFLARE_|GH_TOKEN$|GITHUB_TOKEN$)", k, re.I))


def to_env(v):
    return "true" if v is True else "false" if v is False else "" if v is None else str(v)


def reads_secret(node, name):
    return any(r.lower() in ("secrets", f"secrets.{name.lower()}") for r in refs_in(node))


def rendered(mapping, ctx):
    return {k: render(v, ctx) for k, v in (mapping or {}).items()}


def pr_github(fork, action="synchronize", number=7, head_ref="feat", head_sha=HEAD_SHA, actor="octocat"):
    return {
        "event_name": "pull_request", "repository": REPO, "ref": f"refs/pull/{number}/merge", "sha": SHA, "run_id": "99", "run_attempt": "1", "token": "<<SECRET:github.token>>", "actor": actor,
        "event": {"action": action, "pull_request": {"number": number, "head": {"ref": head_ref, "sha": head_sha, "repo": {"full_name": FORK_REPO if fork else REPO}}}},
    }


def push_github(ref="refs/heads/main", actor="octocat"):
    return {"event_name": "push", "repository": REPO, "ref": ref, "sha": SHA, "run_id": "99", "run_attempt": "1", "actor": actor, "event": {}}


def input_defaults(wf):
    return {
        name: spec.get("default", "app" if spec.get("required") and spec.get("type") == "string" else {"boolean": False, "number": 0}.get(spec.get("type"), ""))
        for name, spec in (call(wf).get("inputs") or {}).items()
    }


def _needs_status(needs):
    if not needs:
        return "success"
    res = {v.get("result") for v in needs.values()}
    if "failure" in res and "cancelled" in res:
        return {"failure", "cancelled"}
    for s in ("cancelled", "failure"):
        if s in res:
            return s
    return "skipped" if "skipped" in res or any(r != "success" for r in res) else "success"


def job_runs(job, ctx, results):
    direct = needs_of(job)
    needs = {n: results.get(n, {"result": "success", "outputs": {}}) for n in direct}
    status = _needs_status(needs) if direct else ctx.get("_status", "success")
    return condition(job.get("if"), {**ctx, "needs": needs, "_status": status})


def _const_continue_on_error(node):
    """Return True/False when continue-on-error is absent or constant; None when conditional/ambiguous."""
    v = node.get("continue-on-error")
    if v is None or isinstance(v, bool):
        return False if v is None else v
    if not isinstance(v, str):
        return None
    if "${{" in v:
        if references(v):
            return None
        v = render(v, {})
        if isinstance(v, bool):
            return v
    s = str(v).strip().lower()
    return False if s in ("false", "") else (True if s == "true" else None)


def _reaches(jobs, start, target):
    seen, stack = set(), [start]
    while stack:
        for n in needs_of(jobs.get(stack.pop(), {})):
            if n == target:
                return True
            if n not in seen:
                seen.add(n)
                stack.append(n)
    return False


def values_of_key(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            yield from values_of_key(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from values_of_key(v, key)


def check_repo(root="."):
    errors = []
    cache = {}

    def fail(msg):
        errors.append(msg)

    def load(rel):
        if rel not in cache:
            with open(os.path.join(root, rel)) as f:
                cache[rel] = yaml.load(f, Loader=YAML_LOADER)
        return cache[rel]

    def stage_of(step, where):
        if not uses_action(step, "cf-deploy"):
            return None
        stage = (step.get("with") or {}).get("stage")
        if not isinstance(stage, str) or "${{" in stage:
            fail(f"{where}: every cf-deploy step needs a literal `stage` (got {stage!r})")
            return None
        return stage

    def stages_of(job, where):
        return [s for s in (stage_of(st, where) for st in steps_of(job)) if s]

    def the_job(wf, stage, label):
        found = [j for j, job in wf["jobs"].items() if stage in stages_of(job, j)]
        if len(found) != 1:
            raise AssertionError(f"{label}: exactly one job must run cf-deploy stage '{stage}', found {found}")
        return found[0], wf["jobs"][found[0]]

    paths = sorted(glob.glob(os.path.join(root, ".github/workflows/_cf-worker-*.yml")) + glob.glob(os.path.join(root, ".github/workflows/_mcp-*.yml")))
    WF = {os.path.relpath(p, root): load(os.path.relpath(p, root)) for p in paths if not p.endswith("_cf-worker-preview-gc.yml")}

    # ---- structure (what actionlint cannot check due to `$/` self-repo syntax + retired vocabulary) ----
    def check_structure():
        retired = ("lint_cmd", "typecheck_cmd", "test_unit_cmd", "test_integration_cmd", "deployment_strategy", "preview_on_branch_push",
                   "shared_dev_on_branch_push", "shared_dev_native_preview_on_branch_push", "persistent_dev_ref", "native_dev_url", "native-branch", "persistent-dev")
        for path, d in WF.items():
            with open(os.path.join(root, path)) as f:
                text = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in f.read().split("\n"))
            for ref in re.findall(r"(?m)^\s*(?:-\s*)?uses:\s*(\$/\S+)\s*$", text):
                target = os.path.join(root, ref[2:])
                if "@" in ref:
                    fail(f"{path}: '{ref}' must not carry a ref")
                elif not os.path.exists(target) and not os.path.exists(os.path.join(target, "action.yml")):
                    fail(f"{path}: '{ref}' does not exist in this repository")
            for jid, job in d["jobs"].items():
                callee = job.get("uses", "")
                if callee.startswith("$/"):
                    cpath = callee[2:]
                    cin = call(load(cpath))
                    cdecl = cin.get("inputs", {})
                    for k in job.get("with", {}):
                        if k not in cdecl:
                            fail(f"{path}: job '{jid}' passes '{k}' which {cpath} does not declare")
                    for k, v in cdecl.items():
                        if v.get("required") and k not in job.get("with", {}):
                            fail(f"{path}: job '{jid}' does not pass required input '{k}' of {cpath}")
                    for k in job.get("secrets", {}) if isinstance(job.get("secrets"), dict) else []:
                        if k not in cin.get("secrets", {}):
                            fail(f"{path}: job '{jid}' passes secret '{k}' which {cpath} does not declare")
            for scope, j, o in re.findall(r"\b(needs|jobs)\.([\w-]+)\.outputs\.([\w-]+)", text):
                job = d["jobs"].get(j, {})
                if str(job.get("uses", "")).startswith("$/") and o not in call(load(job["uses"][2:])).get("outputs", {}):
                    fail(f"{path}: {scope}.{j}.outputs.{o} is not an output of job '{j}'")
            for bad in retired:
                if re.search(rf"\b{re.escape(bad)}\b", text):
                    fail(f"{path}: retired symbol '{bad}'")

    # ---- CI verdict job & required checks ----
    def check_ci_gate():
        v2, ci = WF[V2], WF[CI]
        for jid, job in v2["jobs"].items():
            if str(job.get("uses", "")).endswith("/_cf-worker-ci.yml") and (job.get("name") or jid) != "CI":
                fail(f"{V2}: CI call job '{jid}' display name must be 'CI' (Required Check '<caller job> / CI / Gate')")
        value = call(ci).get("outputs", {}).get("validation", {}).get("value", "")
        val_refs = [r for r in references(value) if r.startswith("jobs.") and len(r.split(".")) >= 4 and r.split(".")[2] == "outputs"]
        sources = {r.split(".")[1] for r in val_refs}
        if len(val_refs) != 1 or len(sources) != 1 or val_refs[0].split(".")[1] not in ci["jobs"]:
            fail(f"{CI}: outputs.validation must come from one known job output, found {sorted(val_refs)}")
            return
        _, gid, _, job_out = val_refs[0].split(".", 3)
        gate = ci["jobs"][gid]
        if (gate.get("name") or gid) != "Gate":
            fail(f"{CI}: verdict job '{gid}' display name must be 'Gate' (Required Check '<caller job> / CI / Gate')")
        for status in ("success", "failure", "cancelled", "skipped"):
            if not condition(gate.get("if"), {"_status": status, "needs": {}}):
                fail(f"{CI}: verdict job '{gid}' must run under always() (fails on {status})")
        if _const_continue_on_error(gate) is not False or any(_const_continue_on_error(st) is not False for st in steps_of(gate)):
            fail(f"{CI}: verdict job '{gid}' must not use continue-on-error (absent or constant false only)")

        plan_jobs = [j for j, job in ci["jobs"].items() if any(re.search(r"stages\.mjs[\"']?\s+plan\b", str(st.get("run", ""))) for st in steps_of(job))]
        if len(plan_jobs) != 1:
            fail(f"{CI}: expected one Plan job running stages.mjs plan, found {plan_jobs}")
            return
        plan_id = plan_jobs[0]
        stage_jobs = {}
        for flag in ("run_verify", "run_test", "run_e2e"):
            found = [j for j, job in ci["jobs"].items() if j not in (gid, plan_id) and f"needs.{plan_id}.outputs.{flag}" in references(str(job.get("if") or ""), bare=True)]
            if len(found) != 1:
                fail(f"{CI}: expected one job gated on needs.{plan_id}.outputs.{flag}, found {found}")
                return
            stage_jobs[flag] = found[0]

        core_stages = {plan_id, stage_jobs["run_verify"], stage_jobs["run_test"], stage_jobs["run_e2e"]}
        required_needs = core_stages | {j for j, job in ci["jobs"].items() if j != gid and j not in core_stages and _const_continue_on_error(job) is not True and not _reaches(ci["jobs"], j, gid)}
        for j in sorted(required_needs):
            job = ci["jobs"][j]
            if _const_continue_on_error(job) is not False:
                fail(f"{CI}: required job '{j}' must not use continue-on-error (absent or constant false only)")
            for st in steps_of(job):
                if not is_upload(st) and _const_continue_on_error(st) is not False:
                    label = st.get("name") or st.get("id") or st.get("uses") or "run"
                    fail(f"{CI}: required job '{j}' step '{label}' must not use continue-on-error (absent or constant false only)")
        direct = set(needs_of(gate))
        if not required_needs <= direct:
            fail(f"{CI}: verdict job '{gid}' must need every required job directly (missing {sorted(required_needs - direct)})")
        read = refs_in(steps_of(gate))
        for n in sorted(direct):
            if f"needs.{n}.result" not in read:
                fail(f"{CI}: verdict job '{gid}' needs '{n}' but no step reads needs.{n}.result")

        gate_steps = steps_of(gate)
        if not any("run" in st for st in gate_steps):
            fail(f"{CI}: verdict job '{gid}' has no run step")
            return

        def run_gate(plan_res, v_res, t_res, e_res, rv, rt, re_flag, extra_needs=None):
            needs = {
                plan_id: {"result": plan_res, "outputs": {"run_verify": rv, "run_test": rt, "run_e2e": re_flag}},
                stage_jobs["run_verify"]: {"result": v_res, "outputs": {}},
                stage_jobs["run_test"]: {"result": t_res, "outputs": {}},
                stage_jobs["run_e2e"]: {"result": e_res, "outputs": {}},
            }
            for n in direct:
                needs.setdefault(n, {"result": "success", "outputs": {}})
            for n, res in (extra_needs or {}).items():
                needs[n] = {"result": res, "outputs": {}}
            ctx = {"github": push_github(), "inputs": input_defaults(ci), "needs": needs, "steps": {}, "runner": {"environment": "self-hosted"}, "_status": _needs_status(needs)}
            env_state = {k: str(v) for k, v in rendered(gate.get("env"), ctx).items()}
            step_ctx = {**ctx, "env": env_state}
            job_ok = True
            with tempfile.TemporaryDirectory() as tmp:
                gh_out, gh_env = os.path.join(tmp, "out"), os.path.join(tmp, "env")
                for st in gate_steps:
                    step_ctx = {**step_ctx, "env": dict(env_state), "_status": "success" if job_ok else "failure"}
                    sid = st.get("id")
                    if not condition(st.get("if"), step_ctx):
                        if sid:
                            step_ctx["steps"][sid] = {"outputs": {}, "outcome": "skipped"}
                        continue
                    if uses_action(st, "cf-tools"):
                        env_state["TOOLS_DIR"] = os.path.abspath(os.path.join(root, "actions/cf-preview"))
                        if sid:
                            step_ctx["steps"][sid] = {"outputs": {}, "outcome": "success"}
                        continue
                    if "run" not in st:
                        continue
                    Path(gh_out).write_text("")
                    Path(gh_env).write_text("")
                    run_env = {"PATH": os.environ["PATH"], "HOME": tmp, "GITHUB_OUTPUT": gh_out, "GITHUB_ENV": gh_env, **env_state,
                               **{k: str(v) for k, v in rendered(st.get("env"), step_ctx).items()}}
                    p = subprocess.run(["bash", "-eo", "pipefail", "-c", render(st["run"], step_ctx)], cwd=tmp, env=run_env, capture_output=True, text=True, timeout=30)
                    outs = dict(line.split("=", 1) for line in Path(gh_out).read_text().splitlines() if "=" in line)
                    for line in Path(gh_env).read_text().splitlines():
                        if "=" in line:
                            k, v = line.split("=", 1)
                            env_state[k] = v
                    if sid:
                        step_ctx["steps"][sid] = {"outputs": outs, "outcome": "success" if p.returncode == 0 else "failure"}
                    if p.returncode != 0:
                        job_ok = False
            job_val = render((gate.get("outputs") or {}).get(job_out, ""), step_ctx)
            return job_ok, render(value, {**step_ctx, "jobs": {gid: {"outputs": {job_out: job_val}}}})

        for desc, args in [
            ("all required checks succeeded", ("success", "success", "success", "success", "true", "true", "true")),
            ("optional stages skipped", ("success", "success", "skipped", "skipped", "true", "false", "false")),
            ("optional e2e skipped", ("success", "success", "success", "skipped", "true", "true", "false")),
        ]:
            ok, val = run_gate(*args)
            if not ok or val != "passed":
                fail(f"{CI}: verdict job '{gid}' must succeed and output validation=passed when {desc} (ok={ok}, validation={val!r})")

        fail_cases = [
            (f"{stage} {bad}", ("success", *(bad if i == idx else "success" for i in range(3)), "true", "true", "true"))
            for idx, stage in enumerate(("verify", "test", "e2e"))
            for bad in ("failure", "cancelled", "skipped")
        ] + [
            ("unconfigured stage unexpectedly ran", ("success", "success", "success", "skipped", "true", "false", "false")),
            ("plan failed", ("failure", "skipped", "skipped", "skipped", "", "", "")),
            ("plan cancelled", ("cancelled", "skipped", "skipped", "skipped", "", "", "")),
            ("plan missing", ("", "skipped", "skipped", "skipped", "", "", "")),
        ]
        for desc, args in fail_cases:
            ok, val = run_gate(*args)
            if ok or val == "passed":
                fail(f"{CI}: verdict job '{gid}' must fail closed and NOT output validation=passed when {desc} (ok={ok}, validation={val!r})")

        for extra in sorted(required_needs - core_stages):
            for bad_res in ("failure", "cancelled", "skipped"):
                ok, val = run_gate("success", "success", "success", "success", "true", "true", "true", extra_needs={extra: bad_res})
                if ok or val == "passed":
                    fail(f"{CI}: verdict job '{gid}' must fail closed when additional blocking job '{extra}' finished '{bad_res}' (ok={ok}, validation={val!r})")

    # ---- credentials & no-suppression boundaries ----
    def check_credentials():
        v2, dlv = WF[V2], WF[DELIVERY]
        for label, wf, jid, job in (("Migrate", v2, *the_job(v2, "migrate", "Migrate")), ("Deploy", dlv, *the_job(dlv, "publish", "Deploy"))):
            for scope, env in (("workflow", wf.get("env")), ("job", job.get("env"))):
                found = credentials_in(env or {}) + credential_names({"env": env})
                if found:
                    fail(f"{label} ({jid}): credentials must be STEP-level env, never {scope}-level env: {found}")
            if any(re.match(r"actions/(upload|download)-artifact@", str(st.get("uses", "")), re.I) for st in steps_of(job)):
                fail(f"{label} ({jid}): must not use GitHub Actions artifacts")
            for i, st in enumerate(steps_of(job)):
                stage = stage_of(st, jid)
                found = credentials_in(st) + credential_names(st)
                if found and stage not in ("precheck", "migrate", "publish"):
                    fail(f"{label} ({jid}) step {i}: credentials {found} may only reach precheck / migrate / publish, never checkout, build or other steps")
                if stage == "build" and "env" in st:
                    st_env = st.get("env")
                    if not isinstance(st_env, dict):
                        fail(f"{label} ({jid}): build step env must be a mapping")
                    else:
                        bad = [k for k in st_env if BUILD_FORBIDDEN_ENV.search(str(k))] + [r for r in refs_in(st_env) if any(BUILD_FORBIDDEN_ENV.search(s) for s in r.split("."))]
                        if bad:
                            fail(f"{label} ({jid}): build step env {bad} must not carry credentials or sensitive variables")
            order = stages_of(job, jid)
            first, second = ("precheck", "migrate") if label == "Migrate" else ("build", "publish")
            if first not in order or second not in order or max(i for i, s in enumerate(order) if s == first) > min(i for i, s in enumerate(order) if s == second):
                fail(f"{label} ({jid}): must run stages {[first, second]} in order, found {order}")
            if label == "Migrate" and "build" in order:
                fail(f"{label} ({jid}): must not build (Deploy builds the one copy)")
            if "environment" not in job:
                fail(f"{label} ({jid}): must run in the target's GitHub Environment")
        builders = [j for j, job in v2["jobs"].items() if "build" in stages_of(job, j)]
        if builders:
            fail(f"{V2}: jobs {builders} build: Deploy builds locally, there is no separate Build job")
        for stage in ("publish", "rollback"):
            jid, job = the_job(dlv, stage, stage)
            if any(uses_action(st, "setup") or re.search(r"\b(pnpm|npm|npx|yarn|bun)\b", f"{st.get('uses', '')}\n{st.get('run', '')}") for st in steps_of(job)):
                fail(f"credential-bearing delivery job '{jid}' must not install application dependencies")
        for path, wf in ((V2, v2), (DELIVERY, dlv)):
            for jid, job in wf["jobs"].items():
                if _const_continue_on_error(job) is not False or any(_const_continue_on_error(st) is not False for st in steps_of(job) if not is_upload(st)):
                    fail(f"{path}: job '{jid}' must not use continue-on-error on non-upload steps")

    # ---- runner isolation & stage-based routing ----
    def check_runners():
        ci, dlv = WF[CI], WF[DELIVERY]
        plan_steps = [(j, st) for j, job in ci["jobs"].items() for st in steps_of(job) if re.search(r"stages\.mjs[\"']?\s+plan\b", str(st.get("run", "")))]
        if len(plan_steps) != 1:
            return  # reported by the CI verdict check
        plan_id, plan_step = plan_steps[0]
        # The E2E job (identified by its gate) is the only Heavy stage; every other job of the pipeline is Standard.
        heavy = {(CI, j) for j, job in ci["jobs"].items() if f"needs.{plan_id}.outputs.run_e2e" in references(str(job.get("if") or ""), bare=True) and job.get("name") != "Gate"}
        # Only these run for a fork pull request (the others are gated off it, see the gating checks).
        fork_jobs = [(CI, j) for j in ci["jobs"]] + [(DELIVERY, the_job(dlv, s, lbl)[0]) for s, lbl in (("publish", "Deploy"), ("app-smoke", "App Smoke"))]
        every_job = [(path, j) for path, wf in WF.items() for j, job in wf["jobs"].items() if "runs-on" in job and path != MCP]

        runners = ("linux", "attacker-label", "ubuntu-latest")
        scenarios = [(label, fork) for label in runners for fork in (True, False)]

        def context(path, label, fork):
            inputs = {**input_defaults(WF[path]), **{k: "" for k in ("verify_tasks", "test_tasks")}, "runner": label}
            return {"github": pr_github(fork), "inputs": inputs, "vars": {}}

        envs = [{k: to_env(v) for k, v in rendered(plan_step.get("env"), context(CI, *sc)).items()} for sc in scenarios]
        code = ("const m = await import(process.env.MOD); const fs = await import('node:fs');"
                "const envs = JSON.parse(fs.readFileSync(0, 'utf8'));"
                "console.log(JSON.stringify({approved: m.APPROVED_HOSTED_RUNNERS, classes: m.RUNNER_CLASSES, plans: envs.map((e) => m.planOutputs(e).outputs)}));")
        p = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(envs),
                           env={**os.environ, "MOD": "file://" + os.path.abspath(os.path.join(root, STAGES_JS))}, capture_output=True, text=True)
        if p.returncode != 0:
            fail(f"{CI}: the plan step cannot be evaluated: {p.stderr.strip().splitlines()[-1:]}")
            return
        res = json.loads(p.stdout)
        approved, classes = res["approved"], res["classes"]

        bad = {}
        for (label, fork), plan in zip(scenarios, res["plans"]):
            step_ctx = {**context(CI, label, fork), "steps": {plan_step["id"]: {"outputs": {k: to_env(v) for k, v in plan.items()}}}}
            needs = {plan_id: {"result": "success", "outputs": rendered(ci["jobs"][plan_id].get("outputs"), step_ctx)}}
            for path, jid in (fork_jobs if fork else every_job):
                got = render(WF[path]["jobs"][jid].get("runs-on"), {**context(path, label, fork), "needs": needs if path == CI else {}})
                klass = "heavy" if (path, jid) in heavy else "standard"
                if fork:
                    if not (isinstance(got, str) and got in approved):
                        bad.setdefault((path, jid), f"runs-on {got!r} for a FORK pull request; must be {approved}")
                    continue
                want = classes[klass] if label == "linux" else label
                if got != want:
                    why = "the caller runner" if want == label else f"the {klass} class"
                    bad.setdefault((path, jid), f"runs-on {got!r} with inputs.runner={label!r}; must be {why} {want!r}")
        for (path, jid), msg in bad.items():
            fail(f"{path}: job '{jid}' {msg}")
        if len(heavy) != 1:
            fail(f"{CI}: expected exactly one Heavy (E2E) job, found {sorted(j for _, j in heavy)}")

    # ---- upstream gating & release ----
    def check_gating():
        v2, dlv = WF[V2], WF[DELIVERY]
        mid, migrate = the_job(v2, "migrate", "Migrate")
        plan_jobs = [j for j, job in v2["jobs"].items() if any(re.search(r"cli\.mjs[\"']?\s+plan\b", str(st.get("run", ""))) for st in steps_of(job))]
        lc_ids = [j for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-lifecycle.yml")]
        dlv_ids = [j for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-delivery.yml")]
        ci_ids = [j for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-ci.yml")]
        if any(len(x) != 1 for x in (plan_jobs, lc_ids, dlv_ids, ci_ids)):
            fail(f"{V2}: expected one Plan/Lifecycle/CI/Delivery job, found {plan_jobs}/{lc_ids}/{ci_ids}/{dlv_ids}")
            return
        pid, lcid, did, ciid = plan_jobs[0], lc_ids[0], dlv_ids[0], ci_ids[0]
        v2_def = input_defaults(v2)

        for ok, desc, gh, ov in [
            (True, "main push", push_github("refs/heads/main"), {}),
            (True, "same-repo PR preview", pr_github(False), {"preview_policy": "pr", "dev_on_pr": False}),
            (True, "same-repo PR dev_on_pr", pr_github(False), {"dev_on_pr": True, "dev_driver": "native-preview"}),
            (True, "workflow_dispatch", {**push_github(), "event_name": "workflow_dispatch"}, {"dispatch_target": ""}),
            (True, "pipeline_phase=verify", push_github("refs/heads/feat"), {"pipeline_phase": "verify"}),
            (False, "fork PR", pr_github(True), {"preview_policy": "pr", "dev_on_pr": True, "dev_driver": "native-preview"}),
            (False, "dependabot[bot] PR (dev_on_pr + preview)", pr_github(False, actor="dependabot[bot]"), {"preview_policy": "pr", "dev_on_pr": True, "dev_driver": "native-preview"}),
            (False, "dependabot[bot] PR (preview only)", pr_github(False, actor="dependabot[bot]"), {"preview_policy": "pr", "dev_on_pr": False}),
            (True, "dependabot[bot] PR with explicit dispatch_target", pr_github(False, actor="dependabot[bot]"), {"preview_policy": "pr", "dispatch_target": "dev"}),
            (False, "feature push", push_github("refs/heads/feat"), {"preview_policy": "pr", "dev_driver": "native-preview"}),
            (False, "merge_group", {**push_github("refs/heads/gh-readonly-queue/main/x"), "event_name": "merge_group"}, {"preview_policy": "pr"}),
            (False, "delete event", {**push_github(), "event_name": "delete"}, {}),
            (False, "same-repo PR none/none", pr_github(False), {"preview_policy": "none", "dev_driver": "none"}),
        ]:
            if job_runs(v2["jobs"][pid], {"github": gh, "inputs": {**v2_def, **ov}}, {}) != ok:
                fail(f"{V2}: Plan ('{pid}') must {'run' if ok else 'NOT run'} for {desc}")

        if not job_runs(v2["jobs"][ciid], {"github": pr_github(False, actor="dependabot[bot]"), "inputs": {**v2_def, "preview_policy": "pr", "dev_on_pr": True, "dev_driver": "native-preview"}}, {}):
            fail(f"{V2}: CI ('{ciid}') must still run for dependabot[bot] PR")
        plan_step = next(st for st in steps_of(v2["jobs"][pid]) if re.search(r"cli\.mjs[\"']?\s+plan\b", str(st.get("run", ""))))
        if "github.actor" not in refs_in(plan_step.get("env") or {}) or "--actor" not in str(plan_step.get("run", "")):
            fail(f"{V2}: Plan ('{pid}') must pass github.actor via --actor to cli.mjs plan")
        init_steps = [st for st in load(ACTION)["runs"]["steps"] if "engine.sh" in str(st.get("run", "")) and " init" in str(st.get("run", ""))]
        if not init_steps or "github.actor" not in refs_in((init_steps[0].get("env") or {}).get("CFV2_ACTOR", "")):
            fail(f"{ACTION}: init step must forward github.actor via CFV2_ACTOR")

        for ok, desc, gh, ov in [
            (True, "same-repo PR closed", pr_github(False, "closed"), {"preview_policy": "pr"}),
            (False, "fork PR closed", pr_github(True, "closed"), {"preview_policy": "pr"}),
            (False, "same-repo PR synchronize", pr_github(False, "synchronize"), {"preview_policy": "pr"}),
            (False, "preview_policy=none", pr_github(False, "closed"), {"preview_policy": "none"}),
            (False, "pipeline_phase=verify", pr_github(False, "closed"), {"preview_policy": "pr", "pipeline_phase": "verify"}),
        ]:
            if job_runs(v2["jobs"][lcid], {"github": gh, "inputs": {**v2_def, **ov}}, {}) != ok:
                fail(f"{V2}: Lifecycle ('{lcid}') must {'run' if ok else 'NOT run'} for {desc}")

        plan_out = {"has_migrations": "true", "has_delivery": "true", "target": "production", "descriptor": '{"target":"production"}', "target_url": "https://app.example", "inputs_json": '{"app_name":"app"}'}
        plan_ids = {r.split(".")[1] for r in refs_in([migrate, v2["jobs"][did]]) if r.startswith("needs.") and r.split(".")[-1] in plan_out}

        def up(plan_res="success", hm="true", hd="true", ci_res="success", val="passed", mig="success"):
            p_out = {} if plan_res == "skipped" else {**plan_out, "has_migrations": hm, "has_delivery": hd}
            return {**{p: {"result": plan_res, "outputs": p_out} for p in plan_ids}, ciid: {"result": ci_res, "outputs": {"validation": val}}, mid: {"result": mig, "outputs": {"migration_json": '{"migration":"applied"}'}}}

        def pctx(ph="all"):
            return {"github": push_github(), "inputs": {**v2_def, "app_name": "app", "pipeline_phase": ph}}

        common_bad = {"Plan failed": (pctx(), up(plan_res="failure")), "Plan cancelled": (pctx(), up(plan_res="cancelled")), "Plan skipped": (pctx(), up(plan_res="skipped")),
                      "CI failed": (pctx(), up(ci_res="failure")), "CI cancelled": (pctx(), up(ci_res="cancelled")), "CI skipped": (pctx(), up(ci_res="skipped")),
                      "CI empty verdict": (pctx(), up(val="")), "CI verdict 'failed'": (pctx(), up(val="failed"))}
        mig_happy = [(pctx("all"), up()), (pctx("deploy"), up())]
        mig_bad = {**common_bad, "has_migrations is false": (pctx(), up(hm="false")), "pipeline_phase is verify": (pctx("verify"), up())}
        dlv_happy = [(pctx("all"), up()), (pctx("all"), up(hm="false", mig="skipped")), (pctx("deploy"), up()),
                     (pctx("verify"), up(hm="false", ci_res="skipped", val="", mig="skipped"))]
        dlv_bad = {**common_bad, "has_delivery is false": (pctx(), up(hd="false")), "Migrate failed": (pctx(), up(mig="failure")),
                   "Migrate cancelled": (pctx(), up(mig="cancelled")), "Migrate failed in verify": (pctx("verify"), up(ci_res="skipped", val="", mig="failure"))}
        for jid, label, happy, bad in ((mid, "Migrate", mig_happy, mig_bad), (did, "Delivery", dlv_happy, dlv_bad)):
            job = v2["jobs"][jid]
            if ciid not in needs_of(job):
                fail(f"{V2}: public job '{jid}' must need CI Gate '{ciid}'")
            for c, res in happy:
                if not job_runs(job, c, res):
                    fail(f"{V2}: {label} ('{jid}') must run in happy path (phase={c['inputs']['pipeline_phase']})")
            for why, (c, res) in bad.items():
                if job_runs(job, c, res):
                    fail(f"{V2}: {label} ('{jid}') must NOT run when {why}")

        state = json.dumps({"inputs": {"app_name": "app"}, "descriptor": {"target": "production"}, "handoff": '{"published":"true"}', "migration": '{"migration":"none"}', "group": "cfv2-g"})
        dw = rendered(v2["jobs"][did].get("with"), {"github": push_github(), "inputs": {**v2_def, "app_name": "app", "pipeline_phase": "verify", "phase_state": state, "upstream_gate": "success"}, "needs": up(hm="false", ci_res="skipped", val="", mig="skipped")})
        if (dw.get("phase"), dw.get("handoff_json"), dw.get("migration_json_in"), dw.get("upstream_gate")) != ("verify", '{"published":"true"}', '{"migration":"none"}', "success"):
            fail(f"{V2}: deferred verify handoff wiring failed for delivery.with: {dw}")
        if json.loads(dw.get("call_inputs_json") or "{}").get("app_name") != "app":
            fail(f"{V2}: delivery.with.call_inputs_json missing app_name in verify phase")
        for ph in ("all", "deploy"):
            dw0 = rendered(v2["jobs"][did].get("with"), {"github": push_github(), "inputs": {**v2_def, "app_name": "app", "pipeline_phase": ph}, "needs": up()})
            if dw0.get("handoff_json") != "" or dw0.get("upstream_gate") != "":
                fail(f"{V2}: delivery.with must not pass verify handoff in phase '{ph}'")

        dlv_jobs = tuple(the_job(dlv, s, s)[1] for s in ("publish", "app-smoke", "verify", "rollback"))
        sid = the_job(dlv, "verify", "Smoke")[0]
        base_dlv = {k: "" for k in (call(dlv).get("inputs") or {})}
        for ph, want in (("all", (True, True, True, True)), ("deploy", (True, False, False, False)), ("verify", (False, True, True, True))):
            def mk(tgt):
                d = json.dumps({"target": tgt, "driver": "worker", "slot": "s", "smoke_mode": "full", "environment": f"app/{tgt}", "engine_target": ENGINE_TARGET[tgt], "d1_expected_id": "", "rollback_group": "g", "deploy_group": "g"})
                return {"github": pr_github(False) if tgt == "preview" else push_github(),
                        "inputs": {**base_dlv, "phase": ph, "runner": "linux", "descriptor": d, "inputs_json": json.dumps({"smoke_cmd": "x", "production_rollback_policy": "automatic"}), "handoff_json": json.dumps({"published": "true"})},
                        "needs": {j: {"result": "success", "outputs": {"handoff": json.dumps({"published": "true"}), "smoke_json": "{}"}} for j in dlv["jobs"]}}
            c_prev, c_prod = mk("preview"), mk("production")
            rb_res = {**c_prod["needs"], sid: {"result": "failure", "outputs": {"smoke_status": "failure", "smoke_json": "{}"}}}
            got = (job_runs(dlv_jobs[0], c_prod, c_prod["needs"]), job_runs(dlv_jobs[1], c_prev, c_prev["needs"]), job_runs(dlv_jobs[2], c_prod, c_prod["needs"]), job_runs(dlv_jobs[3], c_prod, rb_res))
            if got != want:
                fail(f"{DELIVERY}: phase '{ph}' job gating expected {want}, got {got}")

        releasing = [j for j, job in v2["jobs"].items() if "inputs.release_cmd" in refs_in(steps_of(job))]
        if len(releasing) != 1:
            fail(f"{V2}: exactly one job must run inputs.release_cmd, found {releasing}")
            return
        rjob = v2["jobs"][releasing[0]]
        r_plan_ids = plan_ids | {r.split(".")[1] for r in refs_in(rjob) if r.startswith("needs.") and r.endswith(".target")}

        def rruns(target="production", verified="true", rollback="", github=None, delivery="success", plan="success", phase="all", release_cmd="release"):
            res = {**{p: {"result": plan, "outputs": {"target": target} if plan == "success" else {}} for p in r_plan_ids},
                   did: {"result": delivery, "outputs": {"smoke_json": json.dumps({"deployed_and_verified": verified}) if verified is not None else "", "rollback_result": rollback}}}
            return job_runs(rjob, {"github": github or push_github(), "inputs": {**v2_def, "release_cmd": release_cmd, "pipeline_phase": phase}}, res)

        for ph in ("all", "verify"):
            if not rruns(phase=ph):
                fail(f"{V2}: Release must run after verified Production delivery on main (phase={ph})")
        for why, kw in {
            "pipeline_phase is deploy": {"phase": "deploy"}, "release_cmd is empty": {"release_cmd": ""},
            "not verified": {"verified": "false"}, "no smoke result": {"verified": None},
            "rollback restored": {"rollback": "restored_verified"}, "rollback failed": {"rollback": "failed"},
            "target Preview": {"target": "preview"}, "target Dev": {"target": "dev"},
            "event pull_request": {"github": {**pr_github(False), "ref": "refs/heads/main"}}, "event fork PR": {"github": pr_github(True)},
            "event workflow_dispatch": {"github": {**push_github(), "event_name": "workflow_dispatch"}}, "event merge_group": {"github": {**push_github("refs/heads/gh-readonly-queue/main/x"), "event_name": "merge_group"}},
            "push not on main": {"github": push_github("refs/heads/feat")},
            "delivery failed": {"delivery": "failure"}, "delivery cancelled": {"delivery": "cancelled"}, "delivery skipped": {"delivery": "skipped"},
            "plan failed": {"plan": "failure"}, "plan cancelled": {"plan": "cancelled"}, "plan skipped": {"plan": "skipped"},
        }.items():
            if rruns(**kw):
                fail(f"{V2}: Release must NOT run when {why}")

    # ---- composite engine action ----
    def engine_command(step):
        code = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in str(step.get("run", "")).split("\n"))
        if "engine.sh" not in code:
            return None
        found = re.findall(r"engine\.sh[\"']?[ \t]+([a-z][\w-]*)(?:[ \t]+([a-z][\w-]*))?", code)
        if len(found) != 1 or code.count("engine.sh") != 1:
            fail(f"{ACTION}: cannot identify engine subcommand of step {step.get('run')!r}")
            return None
        return f"{found[0][0]} {found[0][1]}" if found[0][0] == "guard" else found[0][0]

    def action_ctx(stage, target, engine_target=None):
        return {"inputs": {"stage": stage, "target": engine_target or ENGINE_TARGET[target], "descriptor": json.dumps({"target": target}), "upstream_gate": ""},
                "env": {}, "steps": {}, "runner": {"environment": "self-hosted"}, "github": push_github()}

    def check_engine():
        steps = load(ACTION)["runs"]["steps"]
        cmds = [engine_command(st) for st in steps]
        setup = {i for i, st in enumerate(steps) if uses_action(st, "setup")}
        known = {c for c in cmds if c}
        for needed in ("build", "guard start", "artifact-verify", "prepare", "migrate", "publish", "guard before-migration", "guard before-publish"):
            if needed not in known:
                fail(f"{ACTION}: no step runs `engine.sh {needed}`")
        if not setup:
            fail(f"{ACTION}: no step installs dependencies through $/actions/setup")
        for stage in ("precheck", "migrate", "publish", "build", "verify", "app-smoke", "rollback"):
            for target, eng_t in [(t, ENGINE_TARGET[t]) for t in TARGETS] + [("dev", "preview")]:
                on = [i for i, st in enumerate(steps) if condition(st.get("if"), action_ctx(stage, target, eng_t))]
                at = lambda cmd: [i for i in on if cmds[i] == cmd]  # noqa: E731
                where = f"{ACTION}: stage {stage} x {target}"
                if not (stage in ("build", "app-smoke") or (stage == "verify" and target != "preview")) and (setup & set(on)):
                    fail(f"{where}: must not install application dependencies")
                if stage == "build" and not (setup & set(on)):
                    fail(f"{where}: build must install dependencies")
                if bool(at("build")) != (stage == "build"):
                    fail(f"{where}: `engine.sh build` must run in build stage only")
                if stage in ("precheck", "migrate", "publish") and not at("guard start"):
                    fail(f"{where}: stale-SHA `guard start` must run")
                if stage in ("build", "app-smoke") and any((cmds[i] or "").startswith("guard ") for i in on):
                    fail(f"{where}: stale-SHA guard must not run in token-less stages")
                if stage == "publish":
                    av, pr, pb = at("artifact-verify"), at("prepare"), at("publish")
                    if not (av and pr and pb and max(av) < min(pr) and max(av) < min(pb)):
                        fail(f"{where}: artifact must be verified BEFORE prepare and publish")
                for mut, grd in (("migrate", "guard before-migration"), ("publish", "guard before-publish")):
                    if stage == mut and not (at(mut) and at(grd) and min(at(grd)) < min(at(mut))):
                        fail(f"{where}: `engine.sh {grd}` must run before `engine.sh {mut}`")

    # ---- checkouts ----
    def check_checkouts():
        mid, _ = the_job(WF[V2], "migrate", "Migrate")
        for path, d in WF.items():
            defs = input_defaults(d)
            for jid, job in d["jobs"].items():
                for st in steps_of(job):
                    if not is_checkout(st):
                        continue
                    w = st.get("with") or {}
                    if "ref" in w:
                        got = render(w["ref"], {"github": pr_github(False), "inputs": defs, "needs": {}, "steps": {}, "env": {}})
                        if got != SHA:
                            fail(f"{path}: job '{jid}' must check out tested merge candidate (github.sha), not {'the PR head' if got == HEAD_SHA else repr(got)}")
                    if (path == DELIVERY or (path == V2 and jid == mid)) and w.get("persist-credentials") is not False:
                        fail(f"{path}: job '{jid}' checkout must set persist-credentials: false")

    # ---- Preview Smoke / Rollback / SMOKE_ENV boundaries ----
    def check_smoke_boundary():
        dlv = WF[DELIVERY]
        sec_names = set(call(dlv).get("secrets") or {}) | set(SMOKE_SECRETS) | {r.split(".")[1] for r in refs_in(dlv["jobs"]) if r.startswith("secrets.")}
        dlv_inputs = {k: "" for k in (call(dlv).get("inputs") or {})}
        sec_vals = {n: f"<<SECRET:{n}>>" for n in sec_names}

        def dctx(target, policy="automatic", smoke_status="failure", gate_blocked="", step_ids=()):
            smoke_j = json.dumps({"gate_blocked": gate_blocked}) if gate_blocked else "{}"
            return {
                "github": pr_github(False) if target == "preview" else push_github(),
                "inputs": {**dlv_inputs, "phase": "all", "runner": "linux", "inputs_json": json.dumps({"smoke_cmd": "x", "production_rollback_policy": policy}), "handoff_json": "",
                           "descriptor": json.dumps({"target": target, "driver": "worker", "slot": "s", "smoke_mode": "full", "environment": f"app/{target}", "engine_target": ENGINE_TARGET[target], "d1_expected_id": "", "rollback_group": "g", "deploy_group": "g"})},
                "secrets": sec_vals,
                "needs": {j: {"result": "success", "outputs": {"handoff": json.dumps({"published": "true"}), "smoke_status": smoke_status, "smoke_json": smoke_j, "migration_used": "{}"}} for j in dlv["jobs"]},
                "steps": {s: {"outputs": {o: "true" for o in outs}, "outcome": "success"} for s, outs in step_ids},
                "env": {}, "runner": {"temp": "/tmp", "environment": "self-hosted"}, "job": {"status": "success"},
            }

        if credentials_in(dlv.get("env") or {}):
            fail(f"{DELIVERY}: no workflow-level credential")
        aid, asmk = the_job(dlv, "app-smoke", "App Smoke")
        if credentials_in(asmk):
            fail(f"app-smoke job '{aid}' must not reference any credential: {credentials_in(asmk)}")
        for node in [asmk] + steps_of(asmk):
            bad = [k for k in (node.get("env") or {}) if re.match(r"^(GH_TOKEN|GITHUB_TOKEN|CLOUDFLARE_|SMOKE_|PREVIEW_SECRETS|CF_ACCESS_)", k, re.I)] + [k for k in (node.get("with") or {}) if k in ("smoke_username", "smoke_password", "smoke_env", "preview_secrets")]
            if bad:
                fail(f"app-smoke job '{aid}' must not receive {bad}")
        if "environment" in asmk:
            fail(f"app-smoke job '{aid}' must not use a deployment environment")
        perms = asmk.get("permissions")
        if not isinstance(perms, dict) or not set(perms.items()) <= {("contents", "read")}:
            fail(f"app-smoke job '{aid}' permissions must be subset of {{contents: read}}, found {perms!r}")
        for target in TARGETS:
            c = dctx(target)
            if job_runs(asmk, c, c["needs"]) != (target == "preview"):
                fail(f"app-smoke job '{aid}' must run for Preview only (failed on {target})")

        sid, smoke = the_job(dlv, "verify", "Smoke")
        if aid not in needs_of(smoke) or f"needs.{aid}.result" not in refs_in(smoke):
            fail(f"Smoke job '{sid}' must directly need '{aid}' and read needs.{aid}.result")
        for jid, job in dlv["jobs"].items():
            if reads_secret(job, "PREVIEW_SECRETS") or any("preview_secrets" in (st.get("with") or {}) for st in steps_of(job)):
                fail(f"delivery job '{jid}' must not receive PREVIEW_SECRETS")

        read = {}
        for ref in refs_in(smoke):
            parts = ref.split(".")
            if parts[0] == "steps" and len(parts) >= 4 and parts[2] == "outputs":
                read.setdefault(parts[1], set()).add(parts[3])
        step_ids = list(read.items())

        pctx = dctx("preview", step_ids=step_ids)
        if any(is_checkout(st) and condition(st.get("if"), {**pctx, "env": rendered(smoke.get("env"), pctx)}) for st in steps_of(smoke)):
            fail(f"Smoke job '{sid}' must not check out a Preview's PR code")
        def job_text(c):
            e_ctx = {**c, "env": rendered(smoke.get("env"), c)}
            return "\n".join(json.dumps([e_ctx["env"], rendered(st.get("env"), e_ctx), rendered(st.get("with"), e_ctx), render(st.get("run", ""), e_ctx)], default=str) for st in steps_of(smoke))
        ptxt, prod_txt = job_text(pctx), job_text(dctx("production", step_ids=step_ids))
        for name in SMOKE_SECRETS:
            if f"<<SECRET:{name}>>" in ptxt:
                fail(f"Smoke job '{sid}' must not pass {name} for a Preview")
        for name in ("SMOKE_USERNAME", "SMOKE_PASSWORD"):
            if f"<<SECRET:{name}>>" not in prod_txt:
                fail(f"Smoke job '{sid}' must pass {name} for Production")

        rid, rb = the_job(dlv, "rollback", "Rollback")
        def rb_runs(target="production", **kw):
            c = dctx(target, **kw)
            res = {**c["needs"], sid: {**c["needs"][sid], "result": "failure" if kw.get("smoke_status", "failure") == "failure" else "success"}}
            return job_runs(rb, c, res)
        if not rb_runs(target="production"):
            fail(f"rollback job '{rid}' must run for Production + automatic + failed smoke")
        for why, kw in {"a Preview": {"target": "preview"}, "Dev": {"target": "dev"}, "a manual policy": {"policy": "manual"},
                        "a disabled policy": {"policy": "disabled"}, "a successful smoke": {"smoke_status": "success"},
                        "a blocked cross-service gate": {"target": "production", "gate_blocked": "true"}}.items():
            if rb_runs(**kw):
                fail(f"rollback job '{rid}' must NOT run for {why}")

    def check_smoke_env():
        v2, dlv = WF[V2], WF[DELIVERY]
        if "smoke_env" in call(v2).get("inputs", {}) or "smoke_vars" not in call(v2).get("inputs", {}):
            fail("_cf-worker-v2.yml: `smoke_env` must not be a public input; `smoke_vars` replaces it")
        if "SMOKE_ENV" not in (call(v2).get("secrets") or {}) or "SMOKE_ENV" not in (call(dlv).get("secrets") or {}):
            fail("SMOKE_ENV secret must be declared by v2 and delivery workflows")
        trusted = {(DELIVERY, the_job(dlv, s, s)[0]) for s in ("verify", "rollback")} | {(V2, j) for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-delivery.yml")}
        for path, d in WF.items():
            if reads_secret(d.get("env") or {}, "SMOKE_ENV"):
                fail(f"{path}: no workflow-level SMOKE_ENV")
            for jid, job in d["jobs"].items():
                if (reads_secret(job, "SMOKE_ENV") or job.get("secrets") == "inherit") and (path, jid) not in trusted:
                    fail(f"{path}: job '{jid}' must not receive SMOKE_ENV")
            for value in values_of_key(d["jobs"], "smoke_env"):
                if refs_in(value) != {"secrets.SMOKE_ENV"}:
                    fail(f"{path}: `smoke_env: {value}` must reference only secrets.SMOKE_ENV")

    # ---- report names (batched bash execution) ----
    def check_report_names():
        dlv = WF[DELIVERY]
        fixtures = [(e, s, a) for e, s in (("blog/preview", "native-branch"), ("www/preview", "native-branch"), ("blog/dev", "persistent-dev"), ("blog/prod", "production")) for a in ("1", "2")]
        for jid, job, up in [(j, jb, st) for j, jb in dlv["jobs"].items() for st in steps_of(jb) if is_upload(st)]:
            m = re.fullmatch(r"\$\{\{\s*steps\.([\w-]+)\.outputs\.([\w-]+)\s*\}\}", str((up.get("with") or {}).get("name", "")))
            gen = [st for st in steps_of(job) if m and st.get("id") == m.group(1)]
            if len(gen) != 1 or "run" not in gen[0]:
                fail(f"{jid}: uploaded report must be named by a script step output")
                continue
            if condition(up.get("if"), {"_status": "failure", "steps": {}, "needs": {}}) and not condition(gen[0].get("if"), {"_status": "failure", "steps": {}, "needs": {}}):
                fail(f"{jid}: report name step must run whenever upload runs")
            cases = [(env_name, slot, att, {"inputs": {"descriptor": json.dumps({"environment": env_name, "slot": slot})}, "github": {**push_github(), "run_attempt": att}}) for env_name, slot, att in fixtures]
            with tempfile.TemporaryDirectory() as tmp:
                driver = []
                for i, (_, _, att, ctx) in enumerate(cases):
                    sp = os.path.join(tmp, f"s{i}.sh")
                    Path(sp).write_text(render(gen[0]["run"], ctx))
                    envs = " ".join(f"{k}={json.dumps(str(v))}" for k, v in rendered(gen[0].get("env"), ctx).items())
                    driver.append(f'out="{tmp}/o{i}"; : > "$out"; GITHUB_OUTPUT="$out" GITHUB_RUN_ATTEMPT={att} GITHUB_RUN_ID=99 {envs} bash -eo pipefail "{sp}" || exit 1')
                p = subprocess.run(["bash", "-eo", "pipefail", "-c", "\n".join(driver)], cwd=tmp, env={"PATH": os.environ["PATH"], "HOME": tmp}, capture_output=True, text=True, timeout=30)
                names = []
                for i, (env_name, slot, att, _) in enumerate(cases):
                    out_p = Path(tmp) / f"o{i}"
                    got = dict(line.split("=", 1) for line in (out_p.read_text().splitlines() if out_p.exists() else []) if "=" in line).get(m.group(2), "")
                    if p.returncode or not got or re.search(r'[\\/:*?"<>|\r\n]', got):
                        fail(f"{jid}: invalid report name for {env_name} {slot} #{att}: {got!r} {p.stderr.strip()}")
                    names.append(got)
            if len(set(names)) != len(names):
                fail(f"{jid}: smoke report names are not unique: {names}")

    # ---- PR context & permissions ----
    def check_pr_context():
        guards = [st for st in load(ACTION)["runs"]["steps"] if (engine_command(st) or "").startswith("guard ")]
        guarded = {s for s in ("precheck", "migrate", "publish", "verify", "app-smoke", "rollback", "build") for t in TARGETS if any(condition(st.get("if"), action_ctx(s, t)) for st in guards)}
        if not guarded:
            fail(f"{ACTION}: no stage runs stale-SHA guard")
        pr_cases = [(7, "feat", HEAD_SHA), (42, "fix/bar", "3" * 40)]
        for path, d in WF.items():
            defs = input_defaults(d)
            for jid, job in d["jobs"].items():
                eng = [st for st in steps_of(job) if uses_action(st, "cf-deploy")]
                if not eng:
                    continue
                for st in eng:
                    merged = {**(d.get("env") or {}), **(job.get("env") or {}), **(st.get("env") or {})}
                    for num, href, hsha in pr_cases:
                        ctx = {"github": pr_github(False, number=num, head_ref=href, head_sha=hsha), "inputs": defs, "needs": {}, "steps": {}, "env": {}, "secrets": {}}
                        for k, exp in (("PR_NUMBER", num), ("PR_HEAD_REF", href), ("PR_HEAD_SHA", hsha)):
                            got = render(merged.get(k), ctx)
                            if got in (None, ""):
                                fail(f"{path}: job '{jid}' missing {k} on pull_request")
                            elif str(got) != str(exp):
                                fail(f"{path}: job '{jid}' {k}={got!r} on PR #{num}, expected {exp!r}")
                    for k in ("PR_NUMBER", "PR_HEAD_REF", "PR_HEAD_SHA"):
                        if render(merged.get(k), {"github": push_github(), "inputs": defs, "needs": {}, "steps": {}, "env": {}, "secrets": {}}) not in (None, ""):
                            fail(f"{path}: job '{jid}' {k} must be empty on non-PR events")
                if (set(stages_of(job, jid)) & guarded) and (job.get("permissions") or {}).get("pull-requests") not in ("read", "write"):
                    fail(f"{path}: job '{jid}' runs guarded engine stage without pull-requests read permission")

    # ---- dev_on_pr invariance when dev_driver == 'none' ----
    def check_dev_on_pr():
        v2 = WF[V2]
        v2_def = input_defaults(v2)
        def all_exprs(node):
            if isinstance(node, dict):
                for k, v in node.items():
                    yield from ((v, True),) if k == "if" and isinstance(v, str) else all_exprs(v)
            elif isinstance(node, list):
                for v in node:
                    yield from all_exprs(v)
            elif isinstance(node, str):
                for e in expressions(node):
                    yield e, False
        using = [(s, c) for s, c in all_exprs(v2) if "inputs.dev_on_pr" in references(s if c else "${{" + s + "}}", bare=c)]
        ghs = [push_github(), push_github("refs/heads/feat"), {**push_github(), "event_name": "workflow_dispatch"},
               {**push_github(), "event_name": "merge_group"}, pr_github(False, "synchronize"), pr_github(False, "closed"), pr_github(True, "synchronize"),
               pr_github(False, "synchronize", actor="dependabot[bot]")]
        for src, cond in using:
            for g, pol, ph, disp in [(g, p, ph, d) for g in ghs for p in ("none", "pr") for ph in ("all", "verify") for d in ("", "dev")]:
                vals = [condition(src, {"github": g, "inputs": {**v2_def, "dev_driver": "none", "dev_on_pr": on, "preview_policy": pol, "pipeline_phase": ph, "dispatch_target": disp}})
                        if cond else render("${{" + src + "}}", {"github": g, "inputs": {**v2_def, "dev_driver": "none", "dev_on_pr": on, "preview_policy": pol, "pipeline_phase": ph, "dispatch_target": disp}})
                        for on in (True, False)]
                if repr(vals[0]) != repr(vals[1]):
                    fail(f"{V2}: `{src[:100]}` depends on inputs.dev_on_pr when dev_driver is 'none'")
                    break

    # ---- run-level concurrency: representative parity with runLockGroup() + independent YAML relations ----
    def check_lock_group():
        v2 = WF[V2]
        v2_def = input_defaults(v2)
        ev_map = {
            ("push", "refs/heads/main", False, "", "octocat"): push_github("refs/heads/main"),
            ("push", "refs/heads/feat", False, "", "octocat"): push_github("refs/heads/feat"),
            ("workflow_dispatch", "refs/heads/main", False, "", "octocat"): {**push_github("refs/heads/main"), "event_name": "workflow_dispatch"},
            ("merge_group", "refs/heads/gh-readonly-queue/main/x", False, "", "octocat"): {**push_github("refs/heads/gh-readonly-queue/main/x"), "event_name": "merge_group"},
            ("pull_request", "refs/pull/7/merge", False, "synchronize", "octocat"): pr_github(False, "synchronize"),
            ("pull_request", "refs/pull/7/merge", False, "closed", "octocat"): pr_github(False, "closed"),
            ("pull_request", "refs/pull/7/merge", True, "synchronize", "octocat"): pr_github(True, "synchronize"),
            ("pull_request", "refs/pull/7/merge", False, "synchronize", "dependabot[bot]"): pr_github(False, "synchronize", actor="dependabot[bot]"),
        }
        cases, from_yaml = [], []
        for (ev, ref, fork, act, actor), gh in ev_map.items():
            for drv in ("none", "worker", "native-preview"):
                for on_pr, pol, d1, scope, disp in ((True, "pr", False, "", ""), (False, "pr", True, "shared", "dev"), (True, "none", True, "shared", "")):
                    ins = {"app_name": "app", "dev_driver": drv, "dev_on_pr": on_pr, "preview_policy": pol, "d1_migrations": d1, "d1_lock_scope": scope, "dispatch_target": disp}
                    cases.append({"event": ev, "ref": ref, "inputs": ins, "runId": "99", "isFork": fork, "actor": actor, "prNumber": "7" if ev == "pull_request" else "", "prAction": act})
                    from_yaml.append(render(v2["concurrency"]["group"], {"github": gh, "inputs": {**v2_def, **ins}}))
        p = subprocess.run(["node", "--input-type=module", "-e", "const m = await import(process.env.MOD); const fs = await import('node:fs'); console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map((c)=>m.runLockGroup(c))));"],
                           input=json.dumps(cases), env={**os.environ, "MOD": "file://" + os.path.abspath(os.path.join(root, "actions/cf-preview/delivery.mjs"))}, capture_output=True, text=True)
        if p.returncode:
            raise RuntimeError(f"cannot run runLockGroup: {p.stderr.strip()[-200:]}")
        for case, yg, jg in zip(cases, from_yaml, json.loads(p.stdout)):
            if yg != jg:
                fail(f"{V2}: concurrency group '{yg}' differs from runLockGroup() '{jg}' for {case['event']} {case['inputs']}")
                break

        def lock(gh, **ov):
            return render(v2["concurrency"]["group"], {"github": gh, "inputs": {**v2_def, "app_name": "app_a", **ov}})
        disp = {**push_github("refs/heads/main"), "event_name": "workflow_dispatch"}
        ndev = lock(disp, dev_driver="native-preview", dispatch_target="dev")
        prod = lock(push_github("refs/heads/main"), dev_driver="native-preview")
        prev7 = lock(pr_github(False, number=7), dev_driver="native-preview", dev_on_pr=False, preview_policy="pr")
        if ndev != lock({**disp, "run_id": "100"}, dev_driver="native-preview", dispatch_target="dev") or ndev != lock(pr_github(False, number=8), dev_driver="native-preview", dev_on_pr=True, preview_policy="pr"):
            fail(f"{V2}: Native Dev promotion and same-repo dev_on_pr PRs must serialize")
        if lock(pr_github(True), dev_driver="native-preview", dev_on_pr=True, preview_policy="pr") in (prod, ndev, prev7, lock({**pr_github(True), "run_id": "100"}, dev_driver="native-preview", dev_on_pr=True)):
            fail(f"{V2}: fork PR must isolate in a private per-run concurrency group")
        if lock(pr_github(False, actor="dependabot[bot]"), dev_driver="native-preview", dev_on_pr=True, preview_policy="pr") in (prod, ndev, prev7, lock({**pr_github(False, actor="dependabot[bot]"), "run_id": "100"}, dev_driver="native-preview", dev_on_pr=True, preview_policy="pr")):
            fail(f"{V2}: dependabot[bot] PR must isolate in a private per-run concurrency group")
        if prev7 != lock({**pr_github(False, number=7), "run_id": "100"}, dev_driver="none", dev_on_pr=False, preview_policy="pr") or len({prev7, lock(pr_github(False, number=8), dev_on_pr=False, preview_policy="pr"), ndev, prod}) != 4:
            fail(f"{V2}: Native Branch Preview must serialize per PR and isolate from other PRs/Dev/Prod")
        if len({prod, lock(push_github(), app_name="app_b")}) != 2 or len({ndev, lock(disp, app_name="app_b", dev_driver="native-preview", dispatch_target="dev")}) != 2:
            fail(f"{V2}: different apps without shared D1 must stay isolated")
        d1p, d1d = lock(push_github(), d1_migrations=True, d1_lock_scope="s"), lock(disp, d1_migrations=True, d1_lock_scope="s", dev_driver="native-preview", dispatch_target="dev")
        if d1p != lock(push_github(), app_name="app_b", d1_migrations=True, d1_lock_scope="s") or d1d != lock(pr_github(False), app_name="app_b", d1_migrations=True, d1_lock_scope="s", dev_driver="native-preview", dev_on_pr=True) or prod == ndev or d1p == d1d:
            fail(f"{V2}: shared D1 must serialize per Prod vs non-Prod environment class")
        if lock(disp, dev_driver="native-preview", pipeline_phase="verify", phase_state='{"group":"cfv2-recorded"}') != "cfv2-recorded":
            fail(f"{V2}: verify call must reuse phase_state.group")
        if v2["concurrency"].get("queue") != "max" or v2["concurrency"].get("cancel-in-progress", False) is not False:
            fail(f"{V2}: run-level group must use queue: max and cancel-in-progress: false")

    # ---- MCP post-deploy ----
    def check_mcp():
        mcp = WF.get(MCP)
        if not mcp:
            fail(f"missing {MCP}")
            return
        defs = {**input_defaults(mcp), "mcp_url": "https://mcp.example/mcp", "portal_server_ids": "srv", "portal_url": "https://portal.example/mcp"}
        def runs(job, upstream="success", github=None, **kw):
            return job_runs(job, {"github": github or push_github(), "inputs": {**defs, "deploy_target": "production", "deploy_verified": "true", "rollback_result": "", **kw}},
                            {n: {"result": upstream, "outputs": {}} for n in needs_of(job)})
        for jid, job in mcp["jobs"].items():
            if not runs(job):
                fail(f"_mcp-post-deploy.yml job '{jid}' must run after verified Production delivery")
            for why, kw in {"the target is a Preview": {"deploy_target": "preview"}, "not verified": {"deploy_verified": "false"}, "rollback ran": {"rollback_result": "restored_verified"},
                            "event pull_request": {"github": {**pr_github(False), "ref": "refs/heads/main"}}, "ref not main": {"github": push_github("refs/heads/feat")}}.items():
                if runs(job, **kw):
                    fail(f"_mcp-post-deploy.yml job '{jid}' must NOT run when {why}")
            if needs_of(job) and runs(job, upstream="failure"):
                fail(f"_mcp-post-deploy.yml job '{jid}' must NOT run after failed upstream")
            if _const_continue_on_error(job) is not False or any(_const_continue_on_error(st) is not False for st in steps_of(job)):
                fail(f"_mcp-post-deploy.yml job '{jid}' must not continue-on-error")
        syncing = [(j, job) for j, job in mcp["jobs"].items() if any(uses_action(st, "mcp-portal-sync") for st in steps_of(job))]
        if len(syncing) != 1:
            fail(f"_mcp-post-deploy.yml: expected one portal sync job, found {[j for j, _ in syncing]}")
            return
        jid, portal = syncing[0]
        conc = portal.get("concurrency") or {}
        grp = lambda app, key: render(conc.get("group", ""), {"inputs": {**defs, "app_name": app, "portal_key": key}, "github": push_github()})  # noqa: E731
        if not grp("a", "p") or grp("a", "p") != grp("b", "p") or grp("a", "p") == grp("a", "q"):
            fail(f"_mcp-post-deploy.yml job '{jid}': must serialize apps sharing a portal_key and isolate distinct keys")
        if conc.get("cancel-in-progress") is not False or conc.get("queue") != "max":
            fail(f"_mcp-post-deploy.yml job '{jid}' must keep cancel-in-progress false and queue max")
        sync_i = next(i for i, st in enumerate(steps_of(portal)) if uses_action(st, "mcp-portal-sync"))
        smoke_i = [i for i, st in enumerate(steps_of(portal)) if uses_action(st, "mcp-smoke")]
        if not smoke_i or sync_i > min(smoke_i):
            fail("_mcp-post-deploy.yml: capability sync must run BEFORE portal smoke")

    # ---- reusable image build: runner chosen here, fork pull requests stay hosted, secretless and push-less ----
    def check_build_image():
        wf = load(BUILD_IMAGE)
        jobs = wf["jobs"]
        sec = {n: f"<<SECRET:{n}>>" for n in (call(wf).get("secrets") or {})}
        defs = {**input_defaults(wf), "image": "ghcr.io/o/app"}

        def pr(fork, event="pull_request"):
            return {**pr_github(fork), "event_name": event}

        deleted_fork = pr(True)
        deleted_fork["event"]["pull_request"]["head"]["repo"] = None
        untrusted = {"fork pull_request": pr(True), "fork pull_request_target": pr(True, "pull_request_target"), "fork PR whose head repository was deleted": deleted_fork}
        trusted = {"main push": push_github(), "same-repo PR": pr(False), "workflow_dispatch": {**push_github(), "event_name": "workflow_dispatch"}}

        for jid, job in jobs.items():
            chosen = sorted(r for r in references(str(job.get("runs-on"))) if r.split(".")[0] in ("inputs", "vars", "secrets"))
            if chosen:
                fail(f"{BUILD_IMAGE}: job '{jid}' runner is chosen here, runs-on must not read {chosen}")
            for want, cases in ((IMAGE_FORK_RUNNER, untrusted), (IMAGE_RUNNER, trusted)):
                for why, gh in cases.items():
                    got = render(job.get("runs-on"), {"github": gh, "inputs": defs, "vars": {}})
                    if got != want:
                        fail(f"{BUILD_IMAGE}: job '{jid}' runs-on {got!r} for a {why}; must be {want!r}")

        builds = [(j, job) for j, job in jobs.items() if any(str(st.get("uses", "")).startswith("docker/build-push-action@") for st in steps_of(job))]
        if len(builds) != 1:
            fail(f"{BUILD_IMAGE}: expected one job running docker/build-push-action, found {[j for j, _ in builds]}")
            return
        jid, job = builds[0]
        build = next(st for st in steps_of(job) if str(st.get("uses", "")).startswith("docker/build-push-action@"))
        planners = {r.split(".")[1] for r in refs_in(build.get("with")) if r.startswith("steps.")}
        planners &= {st.get("id") for st in steps_of(job) if "run" in st}
        if len(planners) != 1:
            fail(f"{BUILD_IMAGE}: expected one script step planning the build, found {sorted(planners)}")
            return

        def executed(gh):
            """What every step that would run receives: the planning script really runs, everything else is only rendered."""
            ctx = {"github": gh, "inputs": defs, "secrets": sec, "vars": {}, "steps": {}, "needs": {}, "env": {}, "runner": {"temp": "/tmp"}, "_status": "success"}
            ctx["env"] = {k: to_env(v) for k, v in rendered({**(wf.get("env") or {}), **(job.get("env") or {})}, ctx).items()}
            seen = []
            for st in steps_of(job):
                if not condition(st.get("if"), ctx):
                    continue
                env, with_ = rendered(st.get("env"), ctx), rendered(st.get("with"), ctx)
                run = to_env(render(st.get("run", ""), ctx))
                seen.append((st, env, with_, run))
                if st.get("id") in planners:
                    with tempfile.TemporaryDirectory() as tmp:
                        out = os.path.join(tmp, "out")
                        Path(out).write_text("")
                        p = subprocess.run(["bash", "-eo", "pipefail", "-c", run], cwd=tmp, capture_output=True, text=True, timeout=30,
                                           env={"PATH": os.environ["PATH"], "HOME": tmp, "RUNNER_TEMP": tmp, "GITHUB_OUTPUT": out, "GITHUB_ENV": os.path.join(tmp, "env"),
                                                **ctx["env"], **{k: to_env(v) for k, v in env.items()}})
                        if p.returncode:
                            raise AssertionError(f"{BUILD_IMAGE}: step '{st['id']}' failed: {(p.stderr + p.stdout).strip()[-300:]}")
                        ctx["steps"][st["id"]] = {"outputs": dict(line.split("=", 1) for line in Path(out).read_text().splitlines() if "=" in line), "outcome": "success"}
            return seen

        def pushes(seen):
            return [to_env(w.get("push")) for st, _, w, _ in seen if str(st.get("uses", "")).startswith("docker/build-push-action@")]

        def leaked(seen):
            text = json.dumps([[env, with_, run] for _, env, with_, run in seen], default=str)
            return sorted(set(re.findall(r"<<SECRET:[^>]+>>", text)))

        own = executed(push_github())
        if pushes(own) != ["true"]:
            fail(f"{BUILD_IMAGE}: a trusted push event must push (push={pushes(own)})")
        ghcr_secrets = leaked(own)
        for why, gh in untrusted.items():
            seen = executed(gh)
            if pushes(seen) != ["false"]:
                fail(f"{BUILD_IMAGE}: must not push for a {why} (push={pushes(seen)})")
            if leaked(seen):
                fail(f"{BUILD_IMAGE}: a {why} must not receive secrets or the token: {leaked(seen)}")
            if any(str(st.get("uses", "")).startswith("docker/login-action@") or re.search(r"\bdocker\s+login\b", run) for st, _, _, run in seen):
                fail(f"{BUILD_IMAGE}: must not log in to a registry for a {why}")
        if not ghcr_secrets:
            fail(f"{BUILD_IMAGE}: a trusted push must receive registry credentials (detector would be blind)")
        def runner_auth_copied(gh):
            """Runs the step(s) that set DOCKER_CONFIG with a runner config.json in HOME; True when it ends up in the private dir."""
            ctx = {"github": gh, "inputs": defs, "secrets": sec, "vars": {}, "env": {}, "steps": {}, "needs": {}}
            ctx["env"] = {k: to_env(v) for k, v in rendered(job.get("env"), ctx).items()}
            copied = False
            for st in steps_of(job):
                if "GITHUB_ENV" not in str(st.get("run", "")) or not condition(st.get("if"), {**ctx, "_status": "success"}):
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    os.mkdir(os.path.join(tmp, ".docker"))
                    Path(tmp, ".docker/config.json").write_text("<<RUNNER-AUTH>>")
                    env_file = os.path.join(tmp, "env")
                    subprocess.run(["bash", "-eo", "pipefail", "-c", to_env(render(st["run"], ctx))], cwd=tmp, check=True, capture_output=True, timeout=30,
                                   env={"PATH": os.environ["PATH"], "HOME": tmp, "RUNNER_TEMP": tmp, "GITHUB_ENV": env_file, **ctx["env"],
                                        **{k: to_env(v) for k, v in rendered(st.get("env"), ctx).items()}})
                    written = dict(line.split("=", 1) for line in Path(env_file).read_text().splitlines() if "=" in line)
                    target = Path(written.get("DOCKER_CONFIG", tmp), "config.json")
                    copied = copied or (target.exists() and "<<RUNNER-AUTH>>" in target.read_text())
            return copied

        if not runner_auth_copied(push_github()):
            fail(f"{BUILD_IMAGE}: a trusted push must get the runner's Docker auth in its private DOCKER_CONFIG")
        for why, gh in untrusted.items():
            if runner_auth_copied(gh):
                fail(f"{BUILD_IMAGE}: must not copy the runner's Docker auth for a {why}")
        if any(st.get("with", {}).get("persist-credentials") is not False for st in steps_of(job) if is_checkout(st)):
            fail(f"{BUILD_IMAGE}: job '{jid}' checkout must set persist-credentials: false")

    # ---- opt-in verify task combining (backward compatibility + wiring) ----
    def check_verify_combine():
        v2, ci = WF[V2], WF[CI]
        v2_ins = call(v2).get("inputs") or {}
        ci_ins = call(ci).get("inputs") or {}
        for path, ins in ((V2, v2_ins), (CI, ci_ins)):
            if "combine_verify_tasks" not in ins or (ins["combine_verify_tasks"].get("default") or "") != "":
                fail(f"{path}: combine_verify_tasks must be declared with empty default (opt-in backward compatibility)")
            if "combine_verify_id" not in ins or (ins["combine_verify_id"].get("default") or "") != "static":
                fail(f"{path}: combine_verify_id must be declared with default 'static'")
        ci_calls = [job for job in v2["jobs"].values() if str(job.get("uses", "")).endswith("/_cf-worker-ci.yml")]
        if len(ci_calls) == 1:
            cwith = ci_calls[0].get("with") or {}
            for k in ("combine_verify_tasks", "combine_verify_id"):
                if f"inputs.{k}" not in refs_in(cwith.get(k, "")):
                    fail(f"{V2}: CI call must forward inputs.{k} to {CI}")
        plan_steps = [(j, st) for j, job in ci["jobs"].items() for st in steps_of(job) if re.search(r"stages\.mjs[\"']?\s+plan\b", str(st.get("run", "")))]
        if len(plan_steps) != 1:
            return
        plan_id, plan_step = plan_steps[0]
        verify_jobs = [job for j, job in ci["jobs"].items() if j != plan_id and f"needs.{plan_id}.outputs.run_verify" in references(str(job.get("if") or ""), bare=True) and job.get("name") != "Gate"]
        if len(verify_jobs) == 1:
            check_steps = [st for st in steps_of(verify_jobs[0]) if uses_action(st, "cf-ci-check")]
            if not check_steps or not any("tasks_json" in (st.get("with") or {}) and "matrix.task.tasks_json" in refs_in((st.get("with") or {}).get("tasks_json", "")) for st in check_steps):
                fail(f"{CI}: verify job cf-ci-check step must forward matrix.task.tasks_json")
        sample = json.dumps([{"id": "lint", "cmd": "pnpm lint"}, {"id": "typecheck", "cmd": "pnpm typecheck"}, {"id": "build", "cmd": "pnpm build"}])
        base_in = {**input_defaults(ci), "verify_tasks": sample, "test_tasks": ""}
        envs = [
            {k: to_env(v) for k, v in rendered(plan_step.get("env"), {"github": push_github("refs/heads/feat"), "inputs": {**base_in, **ov}}).items()}
            for ov in ({}, {"combine_verify_tasks": "lint,typecheck"}, {"combine_verify_tasks": "lint,typecheck", "combine_verify_id": "checks"})
        ]
        code = ("const m = await import(process.env.MOD); const fs = await import('node:fs');"
                "const envs = JSON.parse(fs.readFileSync(0, 'utf8'));"
                "console.log(JSON.stringify(envs.map((e) => JSON.parse(m.planOutputs(e).outputs.verify_tasks))));")
        p = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(envs),
                           env={**os.environ, "MOD": "file://" + os.path.abspath(os.path.join(root, STAGES_JS))}, capture_output=True, text=True)
        if p.returncode != 0:
            fail(f"{CI}: verify combine plan evaluation failed: {p.stderr.strip().splitlines()[-1:]}")
            return
        plain, combined, custom = json.loads(p.stdout)
        if [t.get("id") for t in plain] != ["lint", "typecheck", "build"] or any("tasks_json" in t for t in plain):
            fail(f"{CI}: default inputs must keep verify_tasks uncombined, got {plain}")
        if [t.get("id") for t in combined] != ["static", "build"] or [t.get("id") for t in json.loads(combined[0].get("tasks_json") or "[]")] != ["lint", "typecheck"]:
            fail(f"{CI}: combine_verify_tasks did not combine matching verify tasks through plan step env, got {combined}")
        if [t.get("id") for t in custom] != ["checks", "build"]:
            fail(f"{CI}: combine_verify_id did not reach plan step env, got {custom}")

    for fn in (check_structure, check_ci_gate, check_verify_combine, check_credentials, check_runners, check_gating, check_engine,
               check_checkouts, check_smoke_boundary, check_smoke_env, check_report_names, check_pr_context, check_dev_on_pr, check_lock_group, check_mcp, check_build_image):
        try:
            fn()
        except AssertionError as e:
            fail(str(e))
        except Exception as e:
            fail(f"{fn.__name__}: could not be evaluated ({type(e).__name__}: {e})")
            traceback.print_exc()
    return list(dict.fromkeys(errors)), len(WF)


def main():
    errors, count = check_repo(sys.argv[1] if len(sys.argv) > 1 else ".")
    for e in errors:
        print("FAIL", e)
    print(f"workflow structure: {count} workflows, {'FAILED' if errors else 'clean'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
