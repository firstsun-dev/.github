#!/usr/bin/env python3
"""Contract checks of this repository's reusable-workflow pipeline that actionlint cannot make.

    usage: check-workflows.py [repository root]      (default: the current directory)

The checks judge BEHAVIOUR, not wording: jobs are identified by what they do (the cf-deploy stage they run, the CI output they
produce, the engine.sh subcommand a step calls), and `if:` / `runs-on:` / `env:` / `with:` / concurrency values are EVALUATED in
concrete scenarios (a fork pull request, a Preview target, a failed CI gate). Display names, step order between independent steps,
YAML formatting and unrelated additions are free to change. Rules and examples: docs/testing-standards.md.

LIMITS. gha_expr.py implements a SUBSET of GitHub's expression language and is not GitHub's engine (no object filters, no hashFiles,
no real scheduling or permissions). Anything it cannot parse or evaluate FAILS the check that needed it - it never passes. The engine
subcommands are recognised only in the literal form `.../engine.sh <subcommand>`; any other way of calling engine.sh fails too.

What is checked:
  structure     every `uses: $/<path>` is static, ref-less and exists; reusable-call `with` / `secrets` match the callee; every
                inputs / needs / jobs.outputs reference resolves; the retired fixed-category vocabulary stays retired (compatibility)
  ci gate       the job behind the CI workflow's `validation` output fails closed
  credentials   Migrate / Deploy hold no job-level credential and no Actions artifact; credentials reach only precheck / migrate / publish
  isolation     fork pull requests run on an approved hosted runner; checkouts take the tested revision
  gating        Migrate, Delivery and Release run only when their upstream verdicts allow it
  engine        which cf-deploy steps run in which stage x target
  smoke         the Preview / Smoke / Rollback secret boundary, the SMOKE_ENV interface, smoke report names
  routing       PR_* env and PR permissions for guarded stages; dev_on_pr has no effect without a Dev
  concurrency   the run-level group of the YAML equals runLockGroup() of delivery.mjs (needs `npm ci` in actions/cf-preview)
  mcp           MCP post-deploy: Production only, nothing ignored, serialized per portal, sync before smoke
"""
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import traceback

import yaml

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gha_expr import condition, expressions, references, render  # noqa: E402

os.chdir(sys.argv[1] if len(sys.argv) > 1 else ".")

V2 = ".github/workflows/_cf-worker-v2.yml"
CI = ".github/workflows/_cf-worker-ci.yml"
DELIVERY = ".github/workflows/_cf-worker-delivery.yml"
MCP = ".github/workflows/_mcp-post-deploy.yml"
ACTION = "actions/cf-deploy/action.yml"
STAGES_JS = "actions/cf-preview/stages.mjs"
SHA, HEAD_SHA = "1" * 40, "2" * 40
REPO, FORK_REPO = "o/r", "fork/r"
TARGETS = ("preview", "production", "dev")
ENGINE_TARGET = {"preview": "preview", "production": "prod", "dev": "dev"}

errors = []


def fail(msg):
    errors.append(msg)


def load(path):
    with open(path) as f:
        return yaml.safe_load(f)


def call(d):
    return d[True]["workflow_call"]  # PyYAML parses the key `on` as True


def needs_of(job):
    n = job.get("needs") or []
    return [n] if isinstance(n, str) else list(n)


def steps_of(job):
    return job.get("steps") or []


def uses_action(step, name):
    return str(step.get("uses", "")).rstrip("/").endswith(f"/actions/{name}")


def is_checkout(step):
    return str(step.get("uses", "")).startswith("actions/checkout@")


def stage_of(step, where):
    """The cf-deploy stage a step runs, or None. A stage that is not a literal cannot be judged: fail."""
    if not uses_action(step, "cf-deploy"):
        return None
    stage = (step.get("with") or {}).get("stage")
    if not isinstance(stage, str) or "${{" in stage:
        fail(f"{where}: every cf-deploy step needs a literal `stage` (got {stage!r})")
        return None
    return stage


def stages_of(job, where):
    return [s for s in (stage_of(st, where) for st in steps_of(job)) if s]


def jobs_running(wf, stage):
    return [j for j, job in wf["jobs"].items() if stage in stages_of(job, j)]


def the_job(wf, stage, label):
    """The ONE job of a workflow that runs a cf-deploy stage (identity by behaviour, not by job id or display name)."""
    found = jobs_running(wf, stage)
    if len(found) != 1:
        raise AssertionError(f"{label}: exactly one job must run cf-deploy stage '{stage}', found {found}")
    return found[0], wf["jobs"][found[0]]


def refs_in(value):
    """Every context path read anywhere inside a workflow node; `if` values are bare expressions."""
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
    # `secrets` / `github` alone means the whole context (toJSON, dynamic index), which contains the credentials.
    return r in ("secrets", "github", "github.token") or r.startswith(("secrets.", "github.token."))


def credentials_in(node):
    return sorted(r for r in refs_in(node) if is_credential_ref(r))


def credential_names(node):
    """env keys that NAME a Cloudflare / GitHub credential, whatever their value comes from (vars, an input, a literal)."""
    return sorted(k for k in (node.get("env") or {}) if re.match(r"(CLOUDFLARE_|GH_TOKEN$|GITHUB_TOKEN$)", k, re.I))


def reads_secret(node, name):
    return any(r.lower() in ("secrets", f"secrets.{name.lower()}") for r in refs_in(node))


def rendered(mapping, ctx):
    return {k: render(v, ctx) for k, v in (mapping or {}).items()}


def pr_github(fork, action="synchronize"):
    return {
        "event_name": "pull_request", "repository": REPO, "ref": "refs/pull/7/merge", "sha": SHA, "run_id": "99", "run_attempt": "1", "token": "<<SECRET:github.token>>",
        "event": {"action": action, "pull_request": {"number": 7, "head": {"ref": "feat", "sha": HEAD_SHA, "repo": {"full_name": FORK_REPO if fork else REPO}}}},
    }


def push_github(ref="refs/heads/main"):
    return {"event_name": "push", "repository": REPO, "ref": ref, "sha": SHA, "run_id": "99", "run_attempt": "1", "event": {}}


def input_defaults(wf):
    out = {}
    for name, spec in (call(wf).get("inputs") or {}).items():
        empty = {"boolean": False, "number": 0}.get(spec.get("type"), "")
        out[name] = spec.get("default", "app" if spec.get("required") and spec.get("type") == "string" else empty)
    return out


def job_runs(job, ctx, results):
    """Would GitHub start this job? `results` = the results of upstream jobs; only DIRECT needs are visible in `needs`."""
    direct = needs_of(job)
    needs = {n: results.get(n, {"result": "success", "outputs": {}}) for n in direct}
    status = "success" if all(v.get("result") == "success" for v in needs.values()) else "failure"
    return condition(job.get("if"), {**ctx, "needs": needs, "_status": status})


# ---- structure -------------------------------------------------------------------------------------------------------------------
def check_structure(WF):
    for path, d in WF.items():
        declared = set(call(d).get("inputs", {}))
        jobs = d["jobs"]
        with open(path) as f:
            text = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in f.read().split("\n"))  # comments are not code
        for ref in re.findall(r"(?m)^\s*(?:-\s*)?uses:\s*(\$/\S+)\s*$", text):
            if "@" in ref:
                fail(f"{path}: '{ref}' must not carry a ref")
            target = ref[2:]
            if not os.path.exists(target) and not os.path.exists(f"{target}/action.yml"):
                fail(f"{path}: '{ref}' does not exist in this repository")
        for name in set(re.findall(r"(?<![\w.])inputs\.([A-Za-z_][\w]*)", text)):
            if name not in declared:
                fail(f"{path}: inputs.{name} is not a declared workflow_call input")
        for jid, job in jobs.items():
            for n in needs_of(job):
                if n not in jobs:
                    fail(f"{path}: job '{jid}' needs unknown job '{n}'")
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
        # outputs referenced through needs.<job>.outputs.<name> / jobs.<job>.outputs.<name>
        for scope, j, o in re.findall(r"\b(needs|jobs)\.([\w-]+)\.outputs\.([\w-]+)", text):
            if j not in jobs:
                continue
            job = jobs[j]
            if "uses" in job:
                outs = call(load(job["uses"][2:])).get("outputs", {}) if job["uses"].startswith("$/") else None
            else:
                outs = job.get("outputs", {})
            if outs is not None and o not in outs:
                fail(f"{path}: {scope}.{j}.outputs.{o} is not an output of job '{j}'")
        # retired vocabulary: a compatibility contract (callers must not see these come back with another meaning)
        for bad in ("lint_cmd", "typecheck_cmd", "test_unit_cmd", "test_integration_cmd", "deployment_strategy", "preview_on_branch_push", "shared_dev_on_branch_push",
                    "shared_dev_native_preview_on_branch_push", "persistent_dev_ref", "native_dev_url", "native-branch", "persistent-dev"):
            if re.search(rf"\b{re.escape(bad)}\b", text):
                fail(f"{path}: retired symbol '{bad}'")


# ---- the CI verdict job ----------------------------------------------------------------------------------------------------------
def check_ci_gate(WF):
    """The verdict job is whatever job the CI workflow's `validation` output comes from.
    Its needs must be DIRECT: GitHub propagates a failure to a downstream job as `skipped`, so a job reached only transitively shows up
    as a skip of the intermediate one and the real failure is hidden - and a skip is a legitimate result for some stages."""
    ci = WF[CI]
    value = call(ci).get("outputs", {}).get("validation", {}).get("value", "")
    sources = {r.split(".")[1] for r in references(value) if r.startswith("jobs.")}
    if len(sources) != 1:
        fail(f"{CI}: outputs.validation must come from exactly one job, found {sorted(sources)}")
        return
    gid = sources.pop()
    gate = ci["jobs"][gid]
    for status in ("success", "failure", "cancelled"):
        if not condition(gate.get("if"), {"_status": status, "needs": {}}):
            fail(f"{CI}: verdict job '{gid}' must run under always() (it does not run when the status is {status})")
    others = set(ci["jobs"]) - {gid}
    direct = set(needs_of(gate))
    if direct != others:
        fail(f"{CI}: verdict job '{gid}' must need every other job directly (missing {sorted(others - direct)}, extra {sorted(direct - others)})")
    read = refs_in(steps_of(gate))
    for n in sorted(direct):
        if f"needs.{n}.result" not in read:
            fail(f"{CI}: verdict job '{gid}' needs '{n}' but no step reads needs.{n}.result")


# ---- credential boundary of the jobs that mutate (G1 review P0) ------------------------------------------------------------------
def publish_jobs(WF):
    """(label, workflow, job id, job) of Migrate and Deploy, identified by the stages they run."""
    mid, migrate = the_job(WF[V2], "migrate", "Migrate")
    did, deploy = the_job(WF[DELIVERY], "publish", "Deploy")
    return (("Migrate", WF[V2], mid, migrate), ("Deploy", WF[DELIVERY], did, deploy))


def check_credentials(WF):
    for label, wf, jid, job in publish_jobs(WF):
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
                fail(f"{label} ({jid}) step {i}: credentials {found} may only reach the precheck / migrate / publish steps, never the checkout, the build or any other step")
            if stage == "build" and "env" in st:
                fail(f"{label} ({jid}): the build step must have no env")
        # a partial order: extra stages are allowed (the credential rule above applies to them like to every other step)
        order = stages_of(job, jid)
        required = ("precheck", "migrate") if label == "Migrate" else ("build", "publish")
        first, second = required
        if not (first in order and second in order):
            fail(f"{label} ({jid}): must run the stages {list(required)}, found {order}")
        elif max(i for i, s in enumerate(order) if s == first) > min(i for i, s in enumerate(order) if s == second):
            fail(f"{label} ({jid}): stage '{first}' must come before '{second}', found {order}")
        if label == "Migrate" and "build" in order:
            fail(f"{label} ({jid}): must not build (the Deploy job builds the one copy)")
        if "environment" not in job:
            fail(f"{label} ({jid}): must run in the target's GitHub Environment")
    builders = jobs_running(WF[V2], "build")
    if builders:
        fail(f"{V2}: jobs {builders} build: Deploy builds locally, there is no separate Build job")
    # the credential-bearing delivery jobs never install application dependencies
    for stage in ("publish", "rollback"):
        jid, job = the_job(WF[DELIVERY], stage, stage)
        for st in steps_of(job):
            code = f"{st.get('uses', '')}\n{st.get('run', '')}"
            if uses_action(st, "setup") or re.search(r"\b(pnpm|npm|npx|yarn|bun)\b", code):
                fail(f"credential-bearing delivery job '{jid}' must not install application dependencies")


# ---- runner isolation of untrusted code ------------------------------------------------------------------------------------------
def stages_js(fork, runner, event):
    """The real runnerFor() and the approved hosted runner list of stages.mjs (which has no imports)."""
    code = ("const m = await import(process.env.MOD); const a = JSON.parse(process.env.ARGS);"
            "console.log(JSON.stringify({approved: m.APPROVED_HOSTED_RUNNERS, picked: m.runnerFor(a)}));")
    env = {**os.environ, "MOD": "file://" + os.path.abspath(STAGES_JS), "ARGS": json.dumps({"event": event, "isFork": fork, "runner": runner})}
    p = subprocess.run(["node", "--input-type=module", "-e", code], env=env, capture_output=True, text=True, check=True)
    return json.loads(p.stdout)


def planned_needs(ci, ctx):
    """needs.<job>.outputs of the CI jobs whose step calls `stages.mjs plan`, with the runner that code would really pick."""
    needs = {}
    for jid, job in ci["jobs"].items():
        for st in steps_of(job):
            if re.search(r"stages\.mjs[\"']?\s+plan\b", str(st.get("run", ""))):
                env = rendered(st.get("env"), ctx)
                picked = stages_js(env.get("IS_FORK") in (True, "true"), env.get("RUNNER") or "linux", env.get("EVENT"))["picked"]
                step_ctx = {**ctx, "steps": {st["id"]: {"outputs": {"runner": picked}}}}
                runner_outputs = {k: v for k, v in (job.get("outputs") or {}).items() if k == "runner"}
                needs[jid] = {"result": "success", "outputs": rendered(runner_outputs, step_ctx)}
    return needs


def check_runners(WF):
    ci, dlv = WF[CI], WF[DELIVERY]
    approved = stages_js(False, "x", "push")["approved"]
    jobs = [(CI, ci, jid, job) for jid, job in ci["jobs"].items()]
    jobs += [(DELIVERY, dlv, *the_job(dlv, s, label)) for s, label in (("publish", "Deploy"), ("app-smoke", "App Smoke"))]
    for path, wf, jid, job in jobs:
        inputs = {k: "attacker-label" for k in (call(wf).get("inputs") or {})}
        for fork in (True, False):
            ctx = {"github": pr_github(fork), "inputs": inputs}
            ctx["needs"] = planned_needs(ci, ctx) if path == CI else {}
            got = render(job.get("runs-on"), ctx)
            if fork and not (isinstance(got, str) and got in approved):
                fail(f"{path}: job '{jid}' runs-on {got!r} for a FORK pull request; untrusted code runs only on an approved hosted runner {approved}")
            if not fork and got != inputs["runner"]:
                fail(f"{path}: job '{jid}' runs-on {got!r} for a same-repository pull request; it must be inputs.runner (an EPHEMERAL pool)")


# ---- upstream gating of the public workflow --------------------------------------------------------------------------------------
def check_gating(WF):
    v2 = WF[V2]
    mid, migrate = the_job(v2, "migrate", "Migrate")
    delivery_ids = [j for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-delivery.yml")]
    ci_ids = [j for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-ci.yml")]
    if len(delivery_ids) != 1 or len(ci_ids) != 1:
        fail(f"{V2}: exactly one CI call and one delivery call are expected, found {ci_ids} / {delivery_ids}")
        return
    did, ciid = delivery_ids[0], ci_ids[0]
    plan_outputs = {"has_migrations": "true", "has_delivery": "true", "target": "production"}
    plan_ids = {r.split(".")[1] for r in refs_in([migrate, v2["jobs"][did]]) if r.startswith("needs.") and r.split(".")[-1] in plan_outputs}

    def upstream(ci_result="success", validation="passed", migration="success"):
        res = {p: {"result": "success", "outputs": dict(plan_outputs)} for p in plan_ids}
        res[ciid] = {"result": ci_result, "outputs": {"validation": validation}}
        res[mid] = {"result": migration, "outputs": {}}
        return res

    ctx = {"github": push_github(), "inputs": input_defaults(v2)}
    ci_bad = {"CI failed": upstream(ci_result="failure"), "CI skipped": upstream(ci_result="skipped"),
              "CI gave no verdict": upstream(validation=""), "CI verdict 'failed'": upstream(validation="failed")}
    for jid, label, happy, bad in ((mid, "Migrate", [upstream()], ci_bad),
                                   (did, "Delivery", [upstream(), upstream(migration="skipped")], {**ci_bad, "Migrate failed": upstream(migration="failure")})):
        job = v2["jobs"][jid]
        if ciid not in needs_of(job):
            fail(f"{V2}: public job '{jid}' must need the CI Gate job '{ciid}'")
        for res in happy:
            if not job_runs(job, ctx, res):
                fail(f"{V2}: {label} ('{jid}') must run in the happy path with the default inputs")
        for why, res in bad.items():
            if job_runs(job, ctx, res):
                fail(f"{V2}: {label} ('{jid}') must NOT run when {why}")
    check_release(v2, did, plan_ids)


def check_release(v2, did, plan_ids):
    releasing = [j for j, job in v2["jobs"].items() if "inputs.release_cmd" in refs_in(steps_of(job))]
    if len(releasing) != 1:
        fail(f"{V2}: exactly one job must run inputs.release_cmd, found {releasing}")
        return
    job = v2["jobs"][releasing[0]]
    plan_ids = plan_ids | {r.split(".")[1] for r in refs_in(job) if r.startswith("needs.") and r.endswith(".target")}

    def runs(target="production", verified="true", rollback="", github=None, delivery="success"):
        res = {p: {"result": "success", "outputs": {"target": target}} for p in plan_ids}
        smoke = json.dumps({"deployed_and_verified": verified}) if verified is not None else ""
        res[did] = {"result": delivery, "outputs": {"smoke_json": smoke, "rollback_result": rollback}}
        return job_runs(job, {"github": github or push_github(), "inputs": {**input_defaults(v2), "release_cmd": "release"}}, res)

    if not runs():
        fail(f"{V2}: Release must run after a verified Production delivery of a main push")
    for why, kwargs in {
        "the deployment is not verified": {"verified": "false"}, "no smoke result exists": {"verified": None},
        "a rollback restored the previous version": {"rollback": "restored_verified"}, "a rollback failed": {"rollback": "failed"},
        "the target is a Preview": {"target": "preview"}, "the target is Dev": {"target": "dev"},
        "the event is a pull request": {"github": {**pr_github(False), "ref": "refs/heads/main"}}, "the push is not on main": {"github": push_github("refs/heads/feat")},
        "the delivery failed": {"delivery": "failure"},
    }.items():
        if runs(**kwargs):
            fail(f"{V2}: Release must NOT run when {why}")


# ---- the engine action: which step runs in which stage x target ------------------------------------------------------------------
def engine_command(step):
    code = "\n".join(re.sub(r"(^|\s)#.*", "", line) for line in str(step.get("run", "")).split("\n"))
    if "engine.sh" not in code:
        return None
    found = re.findall(r"engine\.sh[\"']?[ \t]+([a-z][\w-]*)(?:[ \t]+([a-z][\w-]*))?", code)
    if len(found) != 1 or code.count("engine.sh") != 1:
        fail(f"{ACTION}: cannot identify the engine subcommand of step run {step.get('run')!r}")
        return None
    sub, arg = found[0]
    return f"{sub} {arg}" if sub == "guard" else sub


def action_steps():
    return load(ACTION)["runs"]["steps"]


def action_ctx(stage, target, engine_target=None):
    return {"inputs": {"stage": stage, "target": engine_target or ENGINE_TARGET[target], "descriptor": json.dumps({"target": target}), "upstream_gate": ""},
            "env": {}, "steps": {}, "runner": {"environment": "self-hosted"}, "github": push_github()}


def guarded_stages(stages=("precheck", "migrate", "publish", "verify", "app-smoke", "rollback", "build")):
    guards = [st for st in action_steps() if (engine_command(st) or "").startswith("guard ")]
    return {s for s in stages for t in TARGETS if any(condition(st.get("if"), action_ctx(s, t)) for st in guards)}


def check_engine():
    steps = action_steps()
    commands = [engine_command(st) for st in steps]
    setup = [i for i, st in enumerate(steps) if uses_action(st, "setup")]
    known = {c for c in commands if c}
    for needed in ("build", "guard start", "artifact-verify", "prepare", "migrate", "publish", "guard before-migration", "guard before-publish"):
        if needed not in known:
            fail(f"{ACTION}: no step runs `engine.sh {needed}`")
    if not setup:
        fail(f"{ACTION}: no step installs dependencies through $/actions/setup")
    # Dev on a Native Preview is a protected delivery with engine target `preview`: the delivery target (descriptor) decides, not the engine target.
    cases = [(t, ENGINE_TARGET[t]) for t in TARGETS] + [("dev", "preview")]
    for stage in ("precheck", "migrate", "publish", "build", "verify", "app-smoke", "rollback"):
        for target, engine_target in cases:
            ctx = action_ctx(stage, target, engine_target)
            on = [i for i, st in enumerate(steps) if condition(st.get("if"), ctx)]
            at = lambda cmd: [i for i in on if commands[i] == cmd]  # noqa: E731
            where = f"{ACTION}: stage {stage} x {target}"
            may_setup = stage in ("build", "app-smoke") or (stage == "verify" and target != "preview")
            if not may_setup and set(setup) & set(on):
                fail(f"{where}: must not install application dependencies")
            if stage == "build" and not set(setup) & set(on):
                fail(f"{where}: the build must install its dependencies")
            if bool(at("build")) != (stage == "build"):
                fail(f"{where}: `engine.sh build` must run in the build stage and only there")
            if stage in ("precheck", "migrate", "publish") and not at("guard start"):
                fail(f"{where}: the stale-SHA `guard start` must run")
            if stage in ("build", "app-smoke") and any((commands[i] or "").startswith("guard ") for i in on):
                fail(f"{where}: the stale-SHA guard needs a GitHub token; it must not run in the token-less stages")
            if stage == "publish":
                verify, prepare, publish = at("artifact-verify"), at("prepare"), at("publish")
                if not (verify and prepare and publish and max(verify) < min(prepare) and max(verify) < min(publish)):
                    fail(f"{where}: the artifact must be verified BEFORE prepare (the first remote effect) and before publish")
            for mutation, guard in (("migrate", "guard before-migration"), ("publish", "guard before-publish")):
                if stage == mutation:
                    if not (at(mutation) and at(guard) and min(at(guard)) < min(at(mutation))):
                        fail(f"{where}: `engine.sh {guard}` must run before `engine.sh {mutation}`")


# ---- checkouts -------------------------------------------------------------------------------------------------------------------
def check_checkouts(WF):
    mid, _ = the_job(WF[V2], "migrate", "Migrate")
    for path, d in WF.items():
        for jid, job in d["jobs"].items():
            for st in steps_of(job):
                if not is_checkout(st):
                    continue
                with_ = st.get("with") or {}
                if "ref" in with_:
                    ctx = {"github": pr_github(False), "inputs": input_defaults(d), "needs": {}, "steps": {}, "env": {}}
                    got = render(with_["ref"], ctx)
                    if got != SHA:
                        fail(f"{path}: job '{jid}' must check out the tested merge candidate (github.sha), not {'the PR head' if got == HEAD_SHA else repr(got)}")
                if (path == DELIVERY or (path == V2 and jid == mid)) and with_.get("persist-credentials") is not False:
                    fail(f"{path}: job '{jid}' checkout must set persist-credentials: false")


# ---- Preview Smoke boundary (G1 review P0): PR-controlled smoke code runs ONLY in a job without any secret -----------------------
SMOKE_SECRETS = ("SMOKE_USERNAME", "SMOKE_PASSWORD", "PREVIEW_SECRETS")


def delivery_ctx(target, secrets, policy="automatic", smoke_status="failure", step_ids=()):
    handoff = json.dumps({"published": "true"})
    return {
        "github": pr_github(False) if target == "preview" else push_github(),
        "inputs": {**{k: "" for k in secrets["inputs"]}, "phase": "all", "runner": "linux", "descriptor": json.dumps({"target": target, "driver": "worker", "slot": "s", "smoke_mode": "full",
                   "environment": f"app/{target}", "engine_target": ENGINE_TARGET[target], "d1_expected_id": "", "rollback_group": "g", "deploy_group": "g"}),
                   "inputs_json": json.dumps({"smoke_cmd": "x", "production_rollback_policy": policy}), "handoff_json": ""},
        "secrets": secrets["values"],
        "needs": {j: {"result": "success", "outputs": {"handoff": handoff, "smoke_status": smoke_status, "smoke_json": "{}", "migration_used": "{}"}} for j in secrets["jobs"]},
        "steps": {s: {"outputs": {o: "true" for o in outs}, "outcome": "success"} for s, outs in step_ids},
        "env": {}, "runner": {"temp": "/tmp", "environment": "self-hosted"}, "job": {"status": "success"},
    }


def step_outputs_read(job):
    """(step id, [outputs read]) pairs of a job: a scenario sets each to 'true' ("this run published")."""
    seen = {}
    for ref in refs_in(job):
        parts = ref.split(".")
        if parts[0] == "steps" and len(parts) >= 4 and parts[2] == "outputs":
            seen.setdefault(parts[1], set()).add(parts[3])
    return list(seen.items())


def sentinel_secrets(dlv):
    names = set(call(dlv).get("secrets") or {}) | set(SMOKE_SECRETS) | {r.split(".")[1] for r in refs_in(dlv["jobs"]) if r.startswith("secrets.")}
    return {"values": {n: f"<<SECRET:{n}>>" for n in names}, "inputs": list(call(dlv).get("inputs") or {}), "jobs": list(dlv["jobs"])}


def job_values(job, ctx):
    """Rendered (env, with, run) text of every step, the job env merged in."""
    env = rendered(job.get("env"), ctx)
    ctx = {**ctx, "env": env}
    return [json.dumps([env, rendered(st.get("env"), ctx), rendered(st.get("with"), ctx), render(st.get("run", ""), ctx)], default=str) for st in steps_of(job)]


def check_smoke_boundary(WF):
    dlv = WF[DELIVERY]
    secrets = sentinel_secrets(dlv)
    if credentials_in(dlv.get("env") or {}):
        fail(f"{DELIVERY}: no workflow-level credential")

    aid, asmk = the_job(dlv, "app-smoke", "App Smoke")
    if credentials_in(asmk):
        fail(f"app-smoke job '{aid}' must not reference any credential: {credentials_in(asmk)}")
    forbidden = re.compile(r"^(GH_TOKEN|GITHUB_TOKEN|CLOUDFLARE_|SMOKE_|PREVIEW_SECRETS|CF_ACCESS_)", re.I)
    for node in [asmk] + steps_of(asmk):
        bad = [k for k in (node.get("env") or {}) if forbidden.match(k)]
        bad += [k for k in (node.get("with") or {}) if k in ("smoke_username", "smoke_password", "smoke_env", "preview_secrets")]
        if bad:
            fail(f"app-smoke job '{aid}' must not receive {bad} (PR-controlled code)")
    if "environment" in asmk:
        fail(f"app-smoke job '{aid}' must not use a deployment environment")
    perms = asmk.get("permissions")
    if not isinstance(perms, dict) or not set(perms.items()) <= {("contents", "read")}:
        fail(f"app-smoke job '{aid}' needs explicit permissions that are a subset of {{contents: read}}, found {perms!r}")
    for target in TARGETS:
        runs = job_runs(asmk, delivery_ctx(target, secrets), delivery_ctx(target, secrets)["needs"])
        if runs != (target == "preview"):
            fail(f"app-smoke job '{aid}' must {'run' if target == 'preview' else 'NOT run'} for target {target} (Preview only)")

    sid, smoke = the_job(dlv, "verify", "Smoke")
    if aid not in needs_of(smoke):
        fail(f"the Smoke job '{sid}' must need '{aid}' directly (it requires its result)")
    if f"needs.{aid}.result" not in refs_in(smoke):
        fail(f"the Smoke job '{sid}' must read needs.{aid}.result")
    # PREVIEW_SECRETS is accepted-but-unused compatibility: no delivery job receives it, for any target
    for jid, job in dlv["jobs"].items():
        if reads_secret(job, "PREVIEW_SECRETS") or any("preview_secrets" in (st.get("with") or {}) for st in steps_of(job)):
            fail(f"delivery job '{jid}' must not receive PREVIEW_SECRETS")
    read = step_outputs_read(smoke)
    ctx = delivery_ctx("preview", secrets, step_ids=read)
    env_ctx = {**ctx, "env": rendered(smoke.get("env"), ctx)}
    if any(is_checkout(st) and condition(st.get("if"), env_ctx) for st in steps_of(smoke)):
        fail(f"the Smoke job '{sid}' must not check out a Preview's PR code")
    for text in job_values(smoke, ctx):
        for name in SMOKE_SECRETS:
            if f"<<SECRET:{name}>>" in text:
                fail(f"the Smoke job '{sid}' must not pass {name} for a Preview")
    # the same detector must SEE the credentials where they belong, or the Preview assertion above proves nothing
    ctx = delivery_ctx("production", secrets, step_ids=read)
    for name in ("SMOKE_USERNAME", "SMOKE_PASSWORD"):
        if not any(f"<<SECRET:{name}>>" in text for text in job_values(smoke, ctx)):
            fail(f"the Smoke job '{sid}' must pass {name} for Production")

    rid, rb = the_job(dlv, "rollback", "Rollback")

    def rollback_runs(target="production", policy="automatic", smoke_status="failure"):
        c = delivery_ctx(target, secrets, policy=policy, smoke_status=smoke_status)
        results = c["needs"]
        results[sid] = {**results[sid], "result": "failure" if smoke_status == "failure" else "success"}
        return job_runs(rb, c, results)

    if not rollback_runs():
        fail(f"rollback job '{rid}' must run for Production + automatic policy + failed smoke")
    for why, kwargs in {"a Preview": {"target": "preview"}, "Dev": {"target": "dev"}, "a manual policy": {"policy": "manual"},
                        "a disabled policy": {"policy": "disabled"}, "a successful smoke": {"smoke_status": "success"}}.items():
        if rollback_runs(**kwargs):
            fail(f"rollback job '{rid}' must NOT run for {why} (Preview / Dev are fixed forward)")
    if any(uses_action(st, "setup") for st in steps_of(rb)):
        fail(f"rollback job '{rid}' runs no application setup")


# ---- sensitive smoke configuration: interface (compatibility) and reach ------------------------------------------------------------
def values_of_key(node, key):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            yield from values_of_key(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from values_of_key(v, key)


def check_smoke_env(WF):
    v2, dlv = WF[V2], WF[DELIVERY]
    if "smoke_env" in call(v2).get("inputs", {}) or "smoke_vars" not in call(v2).get("inputs", {}):
        fail("_cf-worker-v2.yml: `smoke_env` must not be a (public) workflow input; the non-sensitive `smoke_vars` input replaces it")
    if "SMOKE_ENV" not in (call(v2).get("secrets") or {}) or "SMOKE_ENV" not in (call(dlv).get("secrets") or {}):
        fail("the SMOKE_ENV secret must be declared by the v2 and delivery workflows")
    trusted = {(DELIVERY, the_job(dlv, s, s)[0]) for s in ("verify", "rollback")}
    trusted |= {(V2, j) for j, job in v2["jobs"].items() if str(job.get("uses", "")).endswith("/_cf-worker-delivery.yml")}
    for path, d in WF.items():
        if reads_secret(d.get("env") or {}, "SMOKE_ENV"):
            fail(f"{path}: no workflow-level SMOKE_ENV")
        for jid, job in d["jobs"].items():
            if (reads_secret(job, "SMOKE_ENV") or job.get("secrets") == "inherit") and (path, jid) not in trusted:
                fail(f"{path}: job '{jid}' must not receive the SMOKE_ENV secret (only the trusted Smoke / Rollback jobs do)")
        for value in values_of_key(d["jobs"], "smoke_env"):
            if refs_in(value) != {"secrets.SMOKE_ENV"}:
                fail(f"{path}: `smoke_env: {value}` must reference only secrets.SMOKE_ENV (smoke credentials never come from a public input)")


# ---- smoke report names: run the real script ---------------------------------------------------------------------------------------
REPORT_FIXTURES = (("blog/preview", "native-branch"), ("www/preview", "native-branch"), ("blog/dev", "persistent-dev"), ("blog/prod", "production"))


def check_report_names(WF):
    dlv = WF[DELIVERY]
    uploads = [(jid, job, st) for jid, job in dlv["jobs"].items() for st in steps_of(job) if str(st.get("uses", "")).startswith("actions/upload-artifact@")]
    for jid, job, upload in uploads:
        name = str((upload.get("with") or {}).get("name", ""))
        m = re.fullmatch(r"\$\{\{\s*steps\.([\w-]+)\.outputs\.([\w-]+)\s*\}\}", name)
        gen = [st for st in steps_of(job) if m and st.get("id") == m.group(1)]
        if len(gen) != 1 or "run" not in gen[0]:
            fail(f"{jid}: an uploaded report must be named by the output of a script step of the same job, found name {name!r}")
            continue
        failed = {"_status": "failure", "steps": {}, "needs": {}}
        if condition(upload.get("if"), failed) and not condition(gen[0].get("if"), failed):
            fail(f"{jid}: the report name step must run whenever the upload runs")
        names = []
        for environment, slot in REPORT_FIXTURES:
            for attempt in ("1", "2"):
                ctx = {"inputs": {"descriptor": json.dumps({"environment": environment, "slot": slot})}, "github": {**push_github(), "run_attempt": attempt}}
                with tempfile.TemporaryDirectory() as tmp:
                    out = os.path.join(tmp, "out")
                    open(out, "w").close()
                    env = {"PATH": os.environ["PATH"], "HOME": tmp, "GITHUB_OUTPUT": out, "GITHUB_RUN_ATTEMPT": attempt, "GITHUB_RUN_ID": "99",
                           **{k: str(v) for k, v in rendered(gen[0].get("env"), ctx).items()}}
                    p = subprocess.run(["bash", "-eo", "pipefail", "-c", render(gen[0]["run"], ctx)], cwd=tmp, env=env, capture_output=True, text=True, timeout=30)
                    with open(out) as f:
                        records = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
                got = records.get(m.group(2), "")
                if p.returncode or not got or re.search(r'[\\/:*?"<>|\r\n]', got):
                    fail(f"{jid}: report name for {environment} {slot} attempt {attempt} is not a valid artifact name: {got!r} (exit {p.returncode}) {p.stderr.strip()}")
                names.append(got)
        if len(set(names)) != len(names):
            fail(f"{jid}: smoke report names are not unique per app, slot and attempt: {names}")


# ---- PR runs of the delivery engine -----------------------------------------------------------------------------------------------
# The engine (engine.sh ctx) requires PR_NUMBER / PR_HEAD_REF / PR_HEAD_SHA whenever the event is a pull_request: every cf-deploy step
# needs them (job or step env). The stale-SHA guard of a PR run reads `pulls/<n>` with the job's token, so a job running a GUARDED stage
# (derived from the action) also needs pull-requests: read.
def check_pr_context(WF):
    guarded = guarded_stages()
    if not guarded:
        fail(f"{ACTION}: no stage runs the stale-SHA guard")
    for path, d in WF.items():
        for jid, job in d["jobs"].items():
            engine_steps = [st for st in steps_of(job) if uses_action(st, "cf-deploy")]
            if not engine_steps:
                continue
            ctx = {"github": pr_github(False), "inputs": input_defaults(d), "needs": {}, "steps": {}, "env": {}, "secrets": {}}
            for st in engine_steps:
                merged = {**(d.get("env") or {}), **(job.get("env") or {}), **(st.get("env") or {})}
                missing = [k for k in ("PR_NUMBER", "PR_HEAD_REF", "PR_HEAD_SHA") if render(merged.get(k), ctx) in (None, "")]
                if missing:
                    fail(f"{path}: job '{jid}' runs the delivery engine (stage {stage_of(st, jid)}) without {', '.join(missing)} on a pull request")
            if set(stages_of(job, jid)) & guarded and (job.get("permissions") or {}).get("pull-requests") not in ("read", "write"):
                fail(f"{path}: job '{jid}' runs the delivery engine but has no pull-requests read permission (the PR stale guard needs it)")


# ---- dev_on_pr -------------------------------------------------------------------------------------------------------------------
# `dev_on_pr` is on by default and only means something where the application HAS a Dev. With dev_driver 'none', no expression of the
# public workflow may change its value with it (the JS twin is devOnPrEffective in delivery.mjs).
def all_expressions(node):
    """(source, is_condition) of every expression in a workflow."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "if" and isinstance(v, str):
                yield v, True
            else:
                yield from all_expressions(v)
    elif isinstance(node, list):
        for v in node:
            yield from all_expressions(v)
    elif isinstance(node, str):
        for e in expressions(node):
            yield e, False


def check_dev_on_pr(WF):
    v2 = WF[V2]
    using = [(src, cond) for src, cond in all_expressions(v2) if "inputs.dev_on_pr" in references(src if cond else "${{" + src + "}}", bare=cond)]
    github = [push_github(), push_github("refs/heads/feat"), {**push_github(), "event_name": "workflow_dispatch"}, {**push_github(), "event_name": "merge_group"}]
    github += [pr_github(fork, action) for fork in (False, True) for action in ("opened", "synchronize", "closed")]
    grid = [(g, p, ph, mig, target) for g in github for p in ("none", "pr") for ph in ("all", "deploy", "verify") for mig in (False, True) for target in ("", "dev")]
    for src, cond in using:
        for g, policy, phase, migrations, dispatch in grid:
            seen = []
            for on in (True, False):
                inputs = {**input_defaults(v2), "dev_driver": "none", "dev_on_pr": on, "preview_policy": policy, "pipeline_phase": phase, "d1_migrations": migrations, "dispatch_target": dispatch}
                ctx = {"github": g, "inputs": inputs, "needs": {}, "steps": {}, "env": {}, "secrets": {}}
                seen.append(condition(src, ctx) if cond else render("${{" + src + "}}", ctx))
            if repr(seen[0]) != repr(seen[1]):
                fail(f"{V2}: `{src[:120]}` depends on inputs.dev_on_pr although dev_driver is 'none' ({g['event_name']}, preview_policy {policy}, phase {phase}): "
                     "it would claim a PR delivery for an app without a Dev")
                break


# ---- run-level concurrency: the YAML expression and its JS twin ----------------------------------------------------------------------
# GitHub evaluates `concurrency` before any job, so the calculation lives in YAML AND in runLockGroup() (delivery.mjs; its relations -
# what serializes, what is isolated - are unit tested there, and the Plan proves a verify call's group with it). They must agree.
def check_lock_group(WF):
    v2 = WF[V2]
    events = [("push", "refs/heads/main", False, ""), ("push", "refs/heads/feat", False, ""), ("workflow_dispatch", "refs/heads/main", False, ""),
              ("merge_group", "refs/heads/gh-readonly-queue/main/x", False, "")]
    events += [("pull_request", "refs/pull/7/merge", fork, action) for fork in (False, True) for action in ("synchronize", "closed")]
    cases, from_yaml = [], []
    for event, ref, fork, action in events:
        github = pr_github(fork, action) if event == "pull_request" else {**push_github(ref), "event_name": event}
        for driver, on_pr, policy, d1, scope, dispatch in [(a, b, c, d, e, f) for a in ("none", "worker") for b in (True, False) for c in ("none", "pr")
                                                          for d in (True, False) for e in ("", "shared") for f in ("", "dev")]:
            inputs = {"app_name": "app", "dev_driver": driver, "dev_on_pr": on_pr, "preview_policy": policy, "d1_migrations": d1, "d1_lock_scope": scope, "dispatch_target": dispatch}
            cases.append({"event": event, "ref": ref, "inputs": inputs, "runId": "99", "isFork": fork, "prNumber": "7" if event == "pull_request" else "", "prAction": action})
            from_yaml.append(render(v2["concurrency"]["group"], {"github": github, "inputs": {**input_defaults(v2), **inputs}}))
    code = ("const m = await import(process.env.MOD); const fs = await import('node:fs');"
            "console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8')).map((c) => m.runLockGroup(c))));")
    env = {**os.environ, "MOD": "file://" + os.path.abspath("actions/cf-preview/delivery.mjs")}
    p = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(cases), env=env, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"cannot run runLockGroup (npm ci in actions/cf-preview?): {p.stderr.strip()[-300:]}")
    for case, yaml_group, js_group in zip(cases, from_yaml, json.loads(p.stdout)):
        if yaml_group != js_group:
            fail(f"{V2}: concurrency group '{yaml_group}' differs from runLockGroup() '{js_group}' for {case['event']} {case['ref']} {case['inputs']}")
            break
    verify = {**input_defaults(v2), "app_name": "app", "pipeline_phase": "verify", "phase_state": json.dumps({"group": "cfv2-recorded"})}
    if render(v2["concurrency"]["group"], {"github": push_github(), "inputs": verify}) != "cfv2-recorded":
        fail(f"{V2}: a verify call must schedule under the group its deploy call recorded in phase_state")
    if v2["concurrency"].get("queue") != "max" or v2["concurrency"].get("cancel-in-progress", False) is not False:
        fail(f"{V2}: the run-level group must queue (queue: max) and never cancel a run in progress")


# ---- MCP post-deploy (additive, optional stage) ------------------------------------------------------------------------------------
def check_mcp(WF):
    mcp = WF.get(MCP)
    if not mcp:
        fail(f"missing {MCP}")
        return
    defaults = {**input_defaults(mcp), "mcp_url": "https://mcp.example/mcp", "portal_server_ids": "srv", "portal_url": "https://portal.example/mcp"}

    def runs(job, upstream="success", github=None, **inputs):
        values = {**defaults, "deploy_target": "production", "deploy_verified": "true", "rollback_result": "", **inputs}
        results = {n: {"result": upstream, "outputs": {}} for n in needs_of(job)}
        return job_runs(job, {"github": github or push_github(), "inputs": values}, results)

    for jid, job in mcp["jobs"].items():
        if not runs(job):
            fail(f"_mcp-post-deploy.yml job '{jid}' must run after a verified Production delivery of a main push")
        for why, kwargs in {"the target is a Preview": {"deploy_target": "preview"}, "the delivery is not verified": {"deploy_verified": "false"},
                            "a rollback ran": {"rollback_result": "restored_verified"}, "the event is a pull request": {"github": {**pr_github(False), "ref": "refs/heads/main"}},
                            "the ref is not main": {"github": push_github("refs/heads/feat")}}.items():
            if runs(job, **kwargs):
                fail(f"_mcp-post-deploy.yml job '{jid}' must NOT run when {why} (production only, never a Preview / PR)")
        if needs_of(job) and runs(job, upstream="failure"):
            fail(f"_mcp-post-deploy.yml job '{jid}' must NOT run after a failed upstream job")
        if job.get("continue-on-error"):
            fail(f"_mcp-post-deploy.yml job '{jid}' must not continue-on-error (sync / smoke failures are never ignored)")
        for i, st in enumerate(steps_of(job)):
            if st.get("continue-on-error"):
                fail(f"_mcp-post-deploy.yml job '{jid}' step {i} must not continue-on-error")

    syncing = [(j, job) for j, job in mcp["jobs"].items() if any(uses_action(st, "mcp-portal-sync") for st in steps_of(job))]
    if len(syncing) != 1:
        fail(f"_mcp-post-deploy.yml: exactly one job must sync the portal, found {[j for j, _ in syncing]}")
        return
    jid, portal = syncing[0]
    conc = portal.get("concurrency") or {}

    def group(app, key):
        return render(conc.get("group", ""), {"inputs": {**defaults, "app_name": app, "portal_key": key}, "github": push_github()})

    if not group("a", "p") or group("a", "p") != group("b", "p"):
        fail(f"_mcp-post-deploy.yml job '{jid}': apps sharing a portal_key must share one concurrency group (serialized per portal)")
    if group("a", "p") == group("a", "q"):
        fail(f"_mcp-post-deploy.yml job '{jid}': different portal_keys must not share a concurrency group")
    if conc.get("cancel-in-progress") is not False or conc.get("queue") != "max":
        fail(f"_mcp-post-deploy.yml job '{jid}' must keep cancel-in-progress false and queue max (no pending sync is ever dropped)")
    sync_i = next(i for i, st in enumerate(steps_of(portal)) if uses_action(st, "mcp-portal-sync"))
    smoke = [i for i, st in enumerate(steps_of(portal)) if uses_action(st, "mcp-smoke")]
    if not smoke or sync_i > min(smoke):
        fail("_mcp-post-deploy.yml: the capability sync must run BEFORE the portal smoke")


def main():
    paths = sorted(glob.glob(".github/workflows/_cf-worker-*.yml") + glob.glob(".github/workflows/_mcp-*.yml"))
    WF = {p: load(p) for p in paths if not p.endswith("_cf-worker-preview-gc.yml")}
    checks = [(check_structure, (WF,)), (check_ci_gate, (WF,)), (check_credentials, (WF,)), (check_runners, (WF,)), (check_gating, (WF,)),
              (check_engine, ()), (check_checkouts, (WF,)), (check_smoke_boundary, (WF,)), (check_smoke_env, (WF,)), (check_report_names, (WF,)),
              (check_pr_context, (WF,)), (check_dev_on_pr, (WF,)), (check_lock_group, (WF,)), (check_mcp, (WF,))]
    for check, args in checks:
        try:
            check(*args)
        except AssertionError as e:
            fail(str(e))
        except Exception as e:  # unsupported expression, missing job, malformed YAML ...: a check that cannot judge FAILS
            fail(f"{check.__name__}: could not be evaluated ({type(e).__name__}: {e})")
            traceback.print_exc()
    for e in dict.fromkeys(errors):
        print("FAIL", e)
    print(f"workflow structure: {len(WF)} workflows, {'FAILED' if errors else 'clean'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
