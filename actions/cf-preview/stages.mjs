// Pure decision logic of the stage-based CI (OpenSpec simplify-cf-ci-stages-and-dev-delivery): task parsing, event routing, gate verdict.
// No I/O except the tiny CLI at the bottom, used by _cf-worker-ci.yml. Unit-tested in scripts/cf-preview/stages.test.mjs.

export const STAGES = ['verify', 'test'];
export const MAX_TASKS = 12;
export const TASK_ID_RE = /^[a-z0-9][a-z0-9-]{0,39}$/;
export const DEFAULT_COMBINE_VERIFY_ID = 'static';
const TASK_KEYS = ['id', 'cmd'];

/**
 * Strict parse of a caller-owned task list: a JSON array of {"id","cmd"}. '' / '[]' = an intentionally empty stage.
 * Rejects (throws, so the run is red BEFORE any command executes): invalid JSON, a non-array, a non-object entry, unknown keys,
 * a malformed or duplicate id, an empty command, more than MAX_TASKS tasks.
 */
export function parseTasks(text, stage = 'tasks') {
  const s = String(text ?? '').trim();
  if (!s) return [];
  let a;
  try { a = JSON.parse(s); } catch (e) { throw new Error(`${stage}: not valid JSON (${e.message})`); }
  if (!Array.isArray(a)) throw new Error(`${stage}: must be a JSON array of {"id","cmd"}`);
  if (a.length > MAX_TASKS) throw new Error(`${stage}: ${a.length} tasks exceed the limit of ${MAX_TASKS}; merge small tasks into one command`);
  const seen = new Set();
  return a.map((t, i) => {
    if (t === null || typeof t !== 'object' || Array.isArray(t)) throw new Error(`${stage}[${i}]: must be an object {"id","cmd"}`);
    const extra = Object.keys(t).filter((k) => !TASK_KEYS.includes(k));
    if (extra.length) throw new Error(`${stage}[${i}]: unsupported option(s) ${extra.join(', ')} (only id and cmd exist)`);
    if (typeof t.id !== 'string' || !TASK_ID_RE.test(t.id)) throw new Error(`${stage}[${i}]: id '${t.id}' must match ${TASK_ID_RE} (lowercase, digits, dashes)`);
    if (typeof t.cmd !== 'string' || !t.cmd.trim()) throw new Error(`${stage}[${i}] '${t.id}': cmd must be a non-empty string`);
    if (seen.has(t.id)) throw new Error(`${stage}: duplicate task id '${t.id}'`);
    seen.add(t.id);
    return { id: t.id, cmd: t.cmd };
  });
}

/**
 * Event -> CI stages. Default policy: feature push = Verify; PR and merge queue = Verify + Test on the merge candidate;
 * main push = Verify (the PR Gate already ran Test before the merge; Production delivery has its own gates); manual dispatch = Verify
 * of the exact revision; delete, tags and every other event = no CI.
 */
export function routeEvent({ event, ref = '' }) {
  switch (event) {
    case 'pull_request': return { stages: ['verify', 'test'], reason: 'PR: Verify + Test on the merge candidate' };
    case 'merge_group': return { stages: ['verify', 'test'], reason: 'merge queue: Verify + Test on the merge-group SHA' };
    case 'push':
      return String(ref).startsWith('refs/heads/')
        ? { stages: ['verify'], reason: 'push: Verify (Test runs on the PR / merge queue)' }
        : { stages: [], reason: 'push of a non-branch ref: no CI' };
    case 'workflow_dispatch':
      return String(ref).startsWith('refs/heads/') ? { stages: ['verify'], reason: 'manual dispatch: Verify of the exact revision' } : { stages: [], reason: 'dispatch on a non-branch ref: no CI' };
    default: return { stages: [], reason: `event ${event || 'unknown'}: no CI` };
  }
}

/**
 * Which build env the validation commands import (and VITE_APP_ENV): the env of the intended deployment.
 * main push = prod; manual dispatch = dev (the only manual target); a same-repository PR of a dev_on_pr caller = dev (its delivery is Dev);
 * everything else = preview. Never prod off main.
 */
export function ciTargetEnv({ event, ref = '', isFork = false, devOnPr = false }) {
  if (event === 'push' && ref === 'refs/heads/main') return 'prod';
  if (event === 'workflow_dispatch') return 'dev';
  if (event === 'pull_request' && devOnPr && !isFork) return 'dev';
  return 'preview';
}

/**
 * Untrusted (fork) code runs ONLY on the approved GitHub-hosted runner - an ephemeral VM that never shares a host with a credential-bearing job. (A same-repository PR is
 * built / smoked on the caller's EPHEMERAL pool, like its Verify / Test.) A fork PR gets
 * exactly this label; it is a constant of this repository, NOT a caller input (a caller-supplied label proves nothing about isolation).
 */
export const HOSTED_RUNNER = 'ubuntu-24.04';
export const APPROVED_HOSTED_RUNNERS = [HOSTED_RUNNER];

/**
 * Stage-based resource routing. Callers describe workloads, never capacity: the engine knows which of ITS stages are heavy (E2E: setup,
 * test build and browser run) and which are standard (everything else). Always on: a caller sets nothing, and runners
 * must carry these labels before a ref with this code is used (docs/cf-worker-v2.md). Only the default fleet label is remapped: a
 * custom pool, a GitHub-hosted label and a fork PR are never touched. The `runs-on` expressions of the workflows are the YAML twin of
 * this function (pinned by check-workflows.py). Comparisons ignore case, like GitHub expressions and runner labels.
 */
export const DEFAULT_FLEET = 'linux';
export const RUNNER_CLASSES = { standard: 'ci-standard', heavy: 'ci-heavy' };
export function runnerFor({ event, isFork, runner, stageClass = 'standard' }) {
  if (event === 'pull_request' && isFork) {
    if (!APPROVED_HOSTED_RUNNERS.includes(HOSTED_RUNNER)) throw new Error('no approved GitHub-hosted runner for an untrusted fork pull request; refusing to run it');
    return HOSTED_RUNNER;
  }
  return String(runner).toLowerCase() === DEFAULT_FLEET ? RUNNER_CLASSES[stageClass] : runner;
}

/**
 * Parse opt-in `combine_verify_tasks`: empty = disabled (null), '*' = combine all verify tasks into one job,
 * otherwise a comma/whitespace-separated list of unique task ids matching TASK_ID_RE. Throws on malformed input.
 */
export function parseCombineVerifyIds(text) {
  const s = String(text ?? '').trim();
  if (!s) return null;
  const tokens = s.split(/[\s,]+/).filter(Boolean);
  if (tokens.includes('*')) {
    if (tokens.length !== 1) throw new Error("combine_verify_tasks: '*' cannot be mixed with specific task ids");
    return '*';
  }
  const seen = new Set();
  for (const id of tokens) {
    if (!TASK_ID_RE.test(id)) throw new Error(`combine_verify_tasks: id '${id}' must match ${TASK_ID_RE} (lowercase, digits, dashes) or '*'`);
    if (seen.has(id)) throw new Error(`combine_verify_tasks: duplicate task id '${id}'`);
    seen.add(id);
  }
  return tokens;
}

/**
 * Optionally combine selected lightweight Verify tasks into ONE matrix entry (so they share a single checkout + pnpm install).
 * When disabled (combine empty) or fewer than 2 tasks match, returns `tasks` untouched (100% backward-compatible).
 * When 2+ tasks match, replaces the first matched slot with `{ id: combineId, cmd: '', tasks_json: JSON.stringify(matched) }`,
 * preserving task order. Missing requested ids emit a warning (supporting dynamic task lists) rather than failing.
 */
export function combineVerifyTasks(tasks, { combine = '', combineId = DEFAULT_COMBINE_VERIFY_ID } = {}) {
  const resolvedId = String(combineId ?? '').trim() || DEFAULT_COMBINE_VERIFY_ID;
  if (!TASK_ID_RE.test(resolvedId)) {
    throw new Error(`combine_verify_id: '${resolvedId}' must match ${TASK_ID_RE} (lowercase, digits, dashes)`);
  }
  const spec = parseCombineVerifyIds(combine);
  if (spec === null) return { tasks, combined: [], warnings: [] };

  const warnings = [];
  let matched;
  let unmatched;
  if (spec === '*') {
    matched = tasks;
    unmatched = [];
  } else {
    const wanted = new Set(spec);
    matched = tasks.filter((t) => wanted.has(t.id));
    unmatched = tasks.filter((t) => !wanted.has(t.id));
    if (tasks.length > 0) {
      const present = new Set(tasks.map((t) => t.id));
      const missing = spec.filter((id) => !present.has(id));
      if (missing.length) warnings.push(`combine_verify_tasks: task id(s) not present in verify_tasks: ${missing.join(', ')}`);
    }
  }

  if (matched.length < 2) return { tasks, combined: [], warnings };
  if (unmatched.some((t) => t.id === resolvedId)) {
    throw new Error(`combine_verify_id '${resolvedId}' collides with uncombined verify_tasks id '${resolvedId}'`);
  }

  const matchedIds = new Set(matched.map((t) => t.id));
  const combinedEntry = { id: resolvedId, cmd: '', tasks_json: JSON.stringify(matched) };
  const result = [];
  let inserted = false;
  for (const t of tasks) {
    if (matchedIds.has(t.id)) {
      if (!inserted) {
        result.push(combinedEntry);
        inserted = true;
      }
    } else {
      result.push(t);
    }
  }
  return { tasks: result, combined: matched.map((t) => t.id), warnings };
}

/** Everything the CI workflow needs from its inputs, validated. Throws on any invalid configuration. */
export function planCi({
  event, ref, isFork = false, verifyTasks = '', testTasks = '', e2eCmd = '', runner = 'linux', devOnPr = false,
  combineVerifyTasks: combineSpec = '', combineVerifyId = DEFAULT_COMBINE_VERIFY_ID,
}) {
  const parsedVerify = parseTasks(verifyTasks, 'verify_tasks');
  const { tasks: verify, combined: combined_verify, warnings } = combineVerifyTasks(parsedVerify, {
    combine: combineSpec, combineId: combineVerifyId,
  });
  const test = parseTasks(testTasks, 'test_tasks');
  const route = routeEvent({ event, ref });
  const pick = (stageClass) => runnerFor({ event, isFork, runner, stageClass });
  const e2e = Boolean(String(e2eCmd).trim());
  return {
    stages: route.stages, reason: route.reason, runner: pick('standard'), e2e_runner: pick('heavy'), target_env: ciTargetEnv({ event, ref, isFork, devOnPr }),
    verify, test, e2e, combined_verify, warnings,
    run_verify: route.stages.includes('verify') && verify.length > 0,
    run_test: route.stages.includes('test') && test.length > 0,
    run_e2e: route.stages.includes('test') && e2e,
  };
}

/**
 * Fail-closed gate. A job that is expected must have succeeded; one that is not expected must have been skipped; the plan must have
 * succeeded. Failure, cancellation, an unexpected skip, a missing result and an unexpected run are all red. Returns { passed, errors }.
 * `expected` = { verify, test, e2e } booleans from the plan; `results` = { plan, verify, test, e2e } needs.<job>.result strings.
 */
export function gateVerdict({ planOk, expected, results }) {
  const errors = [];
  if (planOk !== true) errors.push(`plan finished '${results.plan || 'missing'}' (must succeed)`);
  if (planOk === true) {
    for (const j of ['verify', 'test', 'e2e']) {
      const r = results[j] ?? '';
      if (expected[j]) { if (r !== 'success') errors.push(`${j} finished '${r || 'missing'}' (configured for this event: must succeed)`); } else if (r !== 'skipped') errors.push(`${j} finished '${r || 'missing'}' (not expected for this event: must be skipped)`);
    }
  }
  return { passed: errors.length === 0, errors };
}

/** The CI plan step: its environment -> the `$GITHUB_OUTPUT` records (and the diagnostic summary). */
export function planOutputs(env) {
  const flag = (k) => env[k] === 'true';
  const p = planCi({
    event: env.EVENT, ref: env.REF, isFork: flag('IS_FORK'), verifyTasks: env.VERIFY_TASKS, testTasks: env.TEST_TASKS, e2eCmd: env.E2E_CMD,
    runner: env.RUNNER || DEFAULT_FLEET, devOnPr: flag('DEV_ON_PR'),
    combineVerifyTasks: env.COMBINE_VERIFY_TASKS ?? '', combineVerifyId: env.COMBINE_VERIFY_ID ?? DEFAULT_COMBINE_VERIFY_ID,
  });
  const outputs = {
    stages: p.stages.join(','), runner: p.runner, e2e_runner: p.e2e_runner, target_env: p.target_env,
    run_verify: p.run_verify, run_test: p.run_test, run_e2e: p.run_e2e,
    verify_tasks: JSON.stringify(p.verify), test_tasks: JSON.stringify(p.test),
  };
  const combinedNote = p.combined_verify.length
    ? `; combined=[${p.combined_verify.join(',')}]->${p.verify.find((t) => t.tasks_json)?.id ?? ''}`
    : '';
  return {
    outputs, warnings: p.warnings,
    summary: `CI plan: ${p.reason}; verify=${p.verify.length} test=${p.test.length} e2e=${p.e2e}${combinedNote}; runners standard=${p.runner} heavy=${p.e2e_runner}`,
  };
}

// ---- CLI -------------------------------------------------------------------------------------------------------------------
// stdout = key=value records for $GITHUB_OUTPUT; diagnostics on stderr; failure = non-zero exit.
async function main() {
  const [cmd] = process.argv.slice(2);
  const env = process.env;
  const flag = (k) => env[k] === 'true';
  try {
    if (cmd === 'plan') {
      const { outputs, summary, warnings } = planOutputs(env);
      for (const w of warnings) console.error(`::warning::${w}`);
      for (const [k, v] of Object.entries(outputs)) console.log(`${k}=${v}`);
      console.error(summary);
    } else if (cmd === 'gate') {
      const v = gateVerdict({
        planOk: env.PLAN === 'success',
        expected: { verify: flag('RUN_VERIFY'), test: flag('RUN_TEST'), e2e: flag('RUN_E2E') },
        results: { plan: env.PLAN, verify: env.VERIFY, test: env.TEST, e2e: env.E2E },
      });
      for (const e of v.errors) console.error(`::error::${e}`);
      if (!v.passed) process.exit(1);
      console.log('validation=passed');
    } else {
      console.error('usage: stages.mjs plan|gate');
      process.exit(2);
    }
  } catch (e) {
    console.error(`::error::${e.message}`);
    process.exit(1);
  }
}
if (import.meta.url === `file://${process.argv[1]}`) await main();
