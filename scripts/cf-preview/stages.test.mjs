import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  parseTasks, parseCombineVerifyIds, combineVerifyTasks, routeEvent, ciTargetEnv, runnerFor, planCi, gateVerdict,
  MAX_TASKS, DEFAULT_COMBINE_VERIFY_ID, HOSTED_RUNNER, APPROVED_HOSTED_RUNNERS, RUNNER_CLASSES, planOutputs,
} from '../../actions/cf-preview/stages.mjs';

const T = (id, cmd = 'true') => ({ id, cmd });

test('parseTasks: empty stage is valid, valid list round-trips', () => {
  assert.deepEqual(parseTasks(''), []);
  assert.deepEqual(parseTasks('  '), []);
  assert.deepEqual(parseTasks('[]'), []);
  assert.deepEqual(parseTasks(JSON.stringify([T('lint', 'pnpm lint'), T('unit-2')])), [T('lint', 'pnpm lint'), T('unit-2')]);
});

test('parseTasks: malformed configuration is rejected before anything runs', () => {
  const bad = {
    'invalid json': '[{',
    'not an array': '{"id":"a","cmd":"x"}',
    'non-object entry': '["lint"]',
    'unknown option': JSON.stringify([{ id: 'a', cmd: 'x', timeout: 5 }]),
    'uppercase id': JSON.stringify([T('Lint')]),
    'space in id': JSON.stringify([T('a b')]),
    'missing id': JSON.stringify([{ cmd: 'x' }]),
    'empty cmd': JSON.stringify([T('a', '  ')]),
    'missing cmd': JSON.stringify([{ id: 'a' }]),
    'duplicate id': JSON.stringify([T('a'), T('a')]),
    'too many': JSON.stringify(Array.from({ length: MAX_TASKS + 1 }, (_, i) => T(`t${i}`))),
  };
  for (const [name, text] of Object.entries(bad)) assert.throws(() => parseTasks(text, 'verify_tasks'), /verify_tasks/, name);
});

test('routeEvent: default event strategy', () => {
  assert.deepEqual(routeEvent({ event: 'push', ref: 'refs/heads/feat/x' }).stages, ['verify']);
  assert.deepEqual(routeEvent({ event: 'push', ref: 'refs/heads/main' }).stages, ['verify']);
  assert.deepEqual(routeEvent({ event: 'pull_request', ref: 'refs/pull/1/merge' }).stages, ['verify', 'test']);
  assert.deepEqual(routeEvent({ event: 'merge_group', ref: 'refs/heads/gh-readonly-queue/main/x' }).stages, ['verify', 'test']);
  assert.deepEqual(routeEvent({ event: 'workflow_dispatch', ref: 'refs/heads/feat/x' }).stages, ['verify']);
  assert.deepEqual(routeEvent({ event: 'delete', ref: 'refs/heads/x' }).stages, []);
  assert.deepEqual(routeEvent({ event: 'push', ref: 'refs/tags/v1' }).stages, []);
  assert.deepEqual(routeEvent({ event: 'schedule' }).stages, []);
});

test('ciTargetEnv: production env only for a main push', () => {
  assert.equal(ciTargetEnv({ event: 'push', ref: 'refs/heads/main' }), 'prod');
  assert.equal(ciTargetEnv({ event: 'push', ref: 'refs/heads/feat' }), 'preview');
  assert.equal(ciTargetEnv({ event: 'pull_request', ref: 'refs/pull/1/merge' }), 'preview');
  assert.equal(ciTargetEnv({ event: 'pull_request', ref: 'refs/pull/1/merge', devOnPr: true }), 'dev', 'a dev_on_pr PR validates against the Dev build env');
  assert.equal(ciTargetEnv({ event: 'pull_request', ref: 'refs/pull/1/merge', devOnPr: true, isFork: true }), 'preview', 'a fork PR never gets the Dev env');
  assert.equal(ciTargetEnv({ event: 'push', ref: 'refs/heads/feat', devOnPr: true }), 'preview');
  assert.equal(ciTargetEnv({ event: 'workflow_dispatch', ref: 'refs/heads/main' }), 'dev');
});

test('runnerFor: a fork PR always gets the approved hosted runner, never the privileged one, and a caller cannot choose', () => {
  assert.equal(runnerFor({ event: 'pull_request', isFork: true, runner: 'linux' }), HOSTED_RUNNER);
  assert.equal(runnerFor({ event: 'pull_request', isFork: true, runner: 'self-hosted-big' }), HOSTED_RUNNER, 'the caller runner label is ignored for untrusted code');
  assert.ok(APPROVED_HOSTED_RUNNERS.includes(HOSTED_RUNNER) && /^ubuntu-\d/.test(HOSTED_RUNNER));
  assert.equal(runnerFor({ event: 'pull_request', isFork: false, runner: 'my-pool' }), 'my-pool');
  assert.equal(runnerFor({ event: 'push', isFork: false, runner: 'linux' }), RUNNER_CLASSES.standard);
});

test('planCi: stage selection, empty stages and E2E', () => {
  const base = { verifyTasks: JSON.stringify([T('lint'), T('build')]), testTasks: '', e2eCmd: 'pnpm e2e' };
  let p = planCi({ ...base, event: 'push', ref: 'refs/heads/f' });
  assert.deepEqual([p.run_verify, p.run_test, p.run_e2e], [true, false, false]);
  p = planCi({ ...base, event: 'pull_request', ref: 'refs/pull/1/merge' });
  assert.deepEqual([p.run_verify, p.run_test, p.run_e2e], [true, false, true], 'empty Test list is valid; E2E still runs on PR');
  p = planCi({ event: 'pull_request', ref: 'refs/pull/1/merge' });
  assert.deepEqual([p.run_verify, p.run_test, p.run_e2e], [false, false, false], 'a fully empty configuration plans nothing (gate decides)');
  assert.throws(() => planCi({ ...base, verifyTasks: '[{"id":"a"}]', event: 'push', ref: 'refs/heads/f' }), /cmd/);
});

const ok = { plan: 'success', verify: 'success', test: 'success', e2e: 'success' };
test('gateVerdict: configured must succeed, unconfigured must be skipped, plan must succeed', () => {
  assert.equal(gateVerdict({ planOk: true, expected: { verify: true, test: true, e2e: true }, results: ok }).passed, true);
  assert.equal(gateVerdict({ planOk: true, expected: { verify: true, test: false, e2e: false }, results: { ...ok, test: 'skipped', e2e: 'skipped' } }).passed, true);
  assert.equal(gateVerdict({ planOk: true, expected: { verify: false, test: false, e2e: false }, results: { ...ok, verify: 'skipped', test: 'skipped', e2e: 'skipped' } }).passed, true, 'intentionally empty');
  for (const bad of ['failure', 'cancelled', 'skipped', '']) {
    const g = gateVerdict({ planOk: true, expected: { verify: true, test: true, e2e: false }, results: { ...ok, test: bad, e2e: 'skipped' } });
    assert.equal(g.passed, false, `expected-test result '${bad}'`);
  }
  assert.equal(gateVerdict({ planOk: true, expected: { verify: true, test: false, e2e: false }, results: { ...ok, test: 'success', e2e: 'skipped' } }).passed, false, 'unexpected run');
  assert.equal(gateVerdict({ planOk: false, expected: { verify: false, test: false, e2e: false }, results: { plan: 'failure' } }).passed, false, 'plan failure');
  assert.equal(gateVerdict({ planOk: false, expected: { verify: true, test: false, e2e: false }, results: { plan: 'skipped' } }).passed, false, 'plan skipped');
});

// ---- stage-based resource routing -------------------------------------------------------------------------------------------

const PR = { event: 'pull_request', ref: 'refs/pull/1/merge', verifyTasks: JSON.stringify([T('lint')]), e2eCmd: 'pnpm e2e' };
const picked = (o) => { const p = planCi({ ...PR, ...o }); return [p.runner, p.e2e_runner]; };
const SPLIT = [RUNNER_CLASSES.standard, RUNNER_CLASSES.heavy];

test('routing: the default fleet is split by stage class with nothing to configure (E2E is heavy, everything else standard)', () => {
  assert.deepEqual(picked({ runner: 'linux' }), SPLIT);
  assert.deepEqual(picked({}), SPLIT, 'the default runner input is the default fleet');
  assert.deepEqual(picked({ runner: 'Linux' }), SPLIT, 'labels and GitHub expressions compare case-insensitively');
  assert.notEqual(RUNNER_CLASSES.standard, RUNNER_CLASSES.heavy);
});

test('routing never touches a custom pool or a GitHub-hosted label', () => {
  for (const runner of ['my-pool', 'ubuntu-latest', 'ubuntu-24.04', 'self-hosted', 'linux-arm']) {
    assert.deepEqual(picked({ runner }), [runner, runner], runner);
  }
});

test('routing never gives a fork PR a self-hosted class', () => {
  for (const runner of ['linux', 'my-pool']) assert.deepEqual(picked({ runner, isFork: true }), [HOSTED_RUNNER, HOSTED_RUNNER], runner);
});

test('planOutputs: the CI step environment reaches the plan', () => {
  const env = { EVENT: 'pull_request', REF: 'refs/pull/1/merge', IS_FORK: 'false', RUNNER: 'linux' };
  const runners = (e) => [planOutputs(e).outputs.runner, planOutputs(e).outputs.e2e_runner];
  assert.deepEqual(runners(env), SPLIT);
  assert.deepEqual(runners({ ...env, RUNNER: 'my-pool' }), ['my-pool', 'my-pool']);
  assert.deepEqual(runners({ ...env, IS_FORK: 'true' }), [HOSTED_RUNNER, HOSTED_RUNNER]);
});

// ---- opt-in verify task combining -------------------------------------------------------------------------------------------

test('parseCombineVerifyIds: empty, wildcard, comma/space lists and malformed rejections', () => {
  assert.equal(parseCombineVerifyIds(''), null);
  assert.equal(parseCombineVerifyIds('   '), null);
  assert.equal(parseCombineVerifyIds('*'), '*');
  assert.deepEqual(parseCombineVerifyIds('lint,typecheck,format'), ['lint', 'typecheck', 'format']);
  assert.deepEqual(parseCombineVerifyIds('  lint   typecheck, check  '), ['lint', 'typecheck', 'check']);
  for (const bad of ['*,lint', 'lint,*', 'Lint', 'lint;rm', 'lint,lint', '-bad']) {
    assert.throws(() => parseCombineVerifyIds(bad), /combine_verify_tasks/, bad);
  }
});

test('combineVerifyTasks: disabled by default (100% backward-compatible)', () => {
  const tasks = [T('lint', 'pnpm lint'), T('typecheck', 'pnpm typecheck'), T('build', 'pnpm build')];
  const r = combineVerifyTasks(tasks);
  assert.deepEqual(r.tasks, tasks);
  assert.deepEqual(r.combined, []);
  assert.deepEqual(r.warnings, []);
});

test('combineVerifyTasks: combines 2+ matching tasks into one entry at the first match position, preserving order', () => {
  const tasks = [
    T('unit', 'pnpm test:unit'),
    T('lint', 'pnpm lint'),
    T('build', 'pnpm build'),
    T('typecheck', 'pnpm typecheck'),
    T('format', 'pnpm format:check'),
  ];
  const r = combineVerifyTasks(tasks, { combine: 'format,lint,typecheck' });
  assert.deepEqual(r.combined, ['lint', 'typecheck', 'format']);
  assert.deepEqual(r.warnings, []);
  assert.equal(r.tasks.length, 3);
  assert.deepEqual(r.tasks[0], T('unit', 'pnpm test:unit'));
  assert.equal(r.tasks[1].id, DEFAULT_COMBINE_VERIFY_ID);
  assert.equal(r.tasks[1].cmd, '');
  assert.deepEqual(JSON.parse(r.tasks[1].tasks_json), [
    T('lint', 'pnpm lint'),
    T('typecheck', 'pnpm typecheck'),
    T('format', 'pnpm format:check'),
  ]);
  assert.deepEqual(r.tasks[2], T('build', 'pnpm build'));
});

test('combineVerifyTasks: wildcard merges all verify tasks; custom combine_verify_id is applied', () => {
  const tasks = [T('lint', 'pnpm lint'), T('check', 'pnpm check'), T('build', 'pnpm build')];
  const r = combineVerifyTasks(tasks, { combine: '*', combineId: 'fast-checks' });
  assert.deepEqual(r.combined, ['lint', 'check', 'build']);
  assert.equal(r.tasks.length, 1);
  assert.equal(r.tasks[0].id, 'fast-checks');
  assert.equal(r.tasks[0].cmd, '');
  assert.deepEqual(JSON.parse(r.tasks[0].tasks_json), tasks);
});

test('combineVerifyTasks: 0 or 1 matching task stays untouched; missing ids warn without breaking dynamic task lists', () => {
  const single = [T('lint', 'pnpm lint'), T('build', 'pnpm build')];
  const r1 = combineVerifyTasks(single, { combine: 'lint,typecheck' });
  assert.deepEqual(r1.tasks, single);
  assert.deepEqual(r1.combined, []);
  assert.equal(r1.warnings.length, 1);
  assert.match(r1.warnings[0], /typecheck/);

  const empty = combineVerifyTasks([], { combine: 'lint,typecheck' });
  assert.deepEqual(empty.tasks, []);
  assert.deepEqual(empty.warnings, []);
});

test('combineVerifyTasks: rejects invalid combine_verify_id and collisions with uncombined tasks', () => {
  const tasks = [T('lint', 'pnpm lint'), T('typecheck', 'pnpm typecheck'), T('static', 'pnpm static')];
  assert.throws(() => combineVerifyTasks(tasks, { combine: 'lint,typecheck' }), /collides/);
  // Absorbing a task that itself has the combine_verify_id is NOT a collision.
  const absorbed = combineVerifyTasks(tasks, { combine: 'lint,static', combineId: 'static' });
  assert.equal(absorbed.tasks.length, 2);
  assert.equal(absorbed.tasks[0].id, 'static');
  assert.throws(() => combineVerifyTasks(tasks, { combine: '', combineId: 'Bad_Id' }), /combine_verify_id/);
});

test('planOutputs: wires COMBINE_VERIFY_TASKS and COMBINE_VERIFY_ID into verify_tasks output', () => {
  const verifyTasks = JSON.stringify([T('lint', 'pnpm lint'), T('typecheck', 'pnpm typecheck'), T('build', 'pnpm build')]);
  const baseEnv = { EVENT: 'push', REF: 'refs/heads/feat/x', IS_FORK: 'false', RUNNER: 'linux', VERIFY_TASKS: verifyTasks };

  const plain = planOutputs(baseEnv);
  assert.deepEqual(JSON.parse(plain.outputs.verify_tasks), [T('lint', 'pnpm lint'), T('typecheck', 'pnpm typecheck'), T('build', 'pnpm build')]);

  const combined = planOutputs({ ...baseEnv, COMBINE_VERIFY_TASKS: 'lint,typecheck', COMBINE_VERIFY_ID: 'checks' });
  const legs = JSON.parse(combined.outputs.verify_tasks);
  assert.equal(legs.length, 2);
  assert.equal(legs[0].id, 'checks');
  assert.equal(legs[0].cmd, '');
  assert.deepEqual(JSON.parse(legs[0].tasks_json), [T('lint', 'pnpm lint'), T('typecheck', 'pnpm typecheck')]);
  assert.deepEqual(legs[1], T('build', 'pnpm build'));
  assert.match(combined.summary, /combined=\[lint,typecheck\]->checks/);
});
