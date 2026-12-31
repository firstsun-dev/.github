import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { spawnSync } from 'node:child_process';
import { formatCheckSummary, runCheckBatch } from '../../actions/cf-preview/run-checks.mjs';

const CLI = resolve('actions/cf-preview/run-checks.mjs');

function runCli(tasksJson, extraEnv = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'cf-run-checks-'));
  const summary = join(dir, 'summary.md');
  const output = join(dir, 'output.txt');
  writeFileSync(summary, '');
  writeFileSync(output, '');
  try {
    const res = spawnSync(process.execPath, [CLI], {
      cwd: dir,
      encoding: 'utf8',
      env: {
        ...process.env,
        TASKS_JSON: tasksJson,
        TITLE: 'Verify static',
        GITHUB_STEP_SUMMARY: summary,
        GITHUB_OUTPUT: output,
        ...extraEnv,
      },
    });
    return {
      status: res.status,
      stdout: res.stdout,
      stderr: res.stderr,
      summary: readFileSync(summary, 'utf8'),
      output: readFileSync(output, 'utf8'),
    };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

test('formatCheckSummary: renders pass/fail table and escapes pipes/backticks/newlines', () => {
  const md = formatCheckSummary('Verify static', [
    { id: 'lint', cmd: 'pnpm lint | cat', ok: true, exitCode: 0, signal: null, durationSec: 2 },
    { id: 'check', cmd: 'echo `hi`\nfalse', ok: false, exitCode: 2, signal: null, durationSec: 1 },
    { id: 'killed', cmd: 'sleep 1', ok: false, exitCode: 1, signal: 'SIGKILL', durationSec: 0 },
  ]);
  assert.match(md, /### Verify static: failure \(2\/3 failed\)/);
  assert.match(md, /\| `lint` \| success \| 2s \| `pnpm lint \\\| cat` \|/);
  assert.match(md, /\| `check` \| failure \(exit 2\) \| 1s \| ``echo `hi` false`` \|/);
  assert.match(md, /\| `killed` \| failure \(signal SIGKILL\) \| 0s \| `sleep 1` \|/);
});

test('run-checks CLI: passes when all tasks succeed, writes summary and summary_written=true', () => {
  const tasks = [
    { id: 'lint', cmd: 'echo "lint env=$VITE_APP_ENV"' },
    { id: 'typecheck', cmd: 'echo "typecheck ok"' },
  ];
  const r = runCli(JSON.stringify(tasks), { VITE_APP_ENV: 'preview' });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /::group::lint/);
  assert.match(r.stdout, /lint env=preview/);
  assert.match(r.stdout, /::group::typecheck/);
  assert.match(r.summary, /### Verify static: success \(2\/2 passed\)/);
  assert.match(r.output, /summary_written=true/);
});

test('run-checks CLI: runs remaining tasks after a failure (fail-fast: false) and exits non-zero', () => {
  const tasks = [
    { id: 'lint', cmd: 'echo "lint failed"; exit 3' },
    { id: 'typecheck', cmd: 'echo "typecheck still ran"' },
    { id: 'format', cmd: 'exit 1' },
  ];
  const r = runCli(JSON.stringify(tasks));
  assert.equal(r.status, 1);
  assert.match(r.stdout, /typecheck still ran/);
  assert.match(r.stderr, /::error::Task 'lint' failed \(exit 3\)/);
  assert.match(r.stderr, /::error::Task 'format' failed \(exit 1\)/);
  assert.match(r.summary, /### Verify static: failure \(2\/3 failed\)/);
  assert.match(r.summary, /\| `typecheck` \| success \|/);
});

test('run-checks CLI: isolates working directory, exported vars and shell operators across subtasks', () => {
  const tasks = [
    { id: 'first', cmd: 'cd /tmp && export LEAKED=yes && false || true' },
    { id: 'second', cmd: 'test "$PWD" != /tmp && test -z "${LEAKED:-}"' },
  ];
  const r = runCli(JSON.stringify(tasks));
  assert.equal(r.status, 0, r.stdout + r.stderr);
});

test('run-checks CLI: fails closed on empty or malformed tasks_json', () => {
  for (const bad of ['', '[]', '{not-json', '[{"id":"a"}]']) {
    const r = runCli(bad);
    assert.equal(r.status, 1, `expected failure for ${bad}`);
    assert.match(r.stderr, /::error::tasks_json/);
    assert.equal(r.output.trim(), '');
  }
});

test('runCheckBatch: treats spawn error or signal as failure (fail closed)', () => {
  const fakeSpawn = () => ({ status: null, signal: 'SIGTERM', error: null });
  const errs = [];
  const r = runCheckBatch([{ id: 'lint', cmd: 'pnpm lint' }], { spawn: fakeSpawn, log: () => {}, err: (m) => errs.push(m) });
  assert.equal(r.ok, false);
  assert.equal(r.results[0].signal, 'SIGTERM');
  assert.match(errs[0], /signal SIGTERM/);
});
