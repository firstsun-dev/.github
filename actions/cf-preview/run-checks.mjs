#!/usr/bin/env node
// Runs a combined batch of CI check tasks (`[{"id","cmd"},...]`) inside ONE cf-ci-check job (sharing checkout + pnpm install).
// Each subtask executes in its own isolated `bash -eo pipefail -c` process so `cd`, `export`, `set +e`, and shell operator precedence
// cannot leak between tasks. Runs every task in order (matching `fail-fast: false` visibility) and exits non-zero if ANY task failed.
import { appendFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { parseTasks } from './stages.mjs';

function escapeMdCode(text) {
  const flat = String(text ?? '').replace(/\r?\n/g, ' ').replace(/\|/g, '\\|');
  const runs = flat.match(/`+/g);
  const fence = '`'.repeat((runs ? Math.max(...runs.map((r) => r.length)) : 0) + 1);
  const pad = flat.startsWith('`') || flat.endsWith('`') ? ' ' : '';
  return `${fence}${pad}${flat}${pad}${fence}`;
}

export function formatCheckSummary(title, results) {
  const failed = results.filter((r) => !r.ok).length;
  const header = failed === 0
    ? `### ${title}: success (${results.length}/${results.length} passed)`
    : `### ${title}: failure (${failed}/${results.length} failed)`;
  const rows = results.map((r) => {
    const status = r.ok ? 'success' : r.signal ? `failure (signal ${r.signal})` : `failure (exit ${r.exitCode})`;
    return `| ${escapeMdCode(r.id)} | ${status} | ${r.durationSec}s | ${escapeMdCode(r.cmd)} |`;
  });
  return [header, '| Task | Outcome | Duration | Command |', '| --- | --- | --- | --- |', ...rows, ''].join('\n');
}

export function runCheckBatch(
  tasks,
  { cwd = process.cwd(), env = process.env, spawn = spawnSync, log = console.log, err = console.error, now = Date.now } = {},
) {
  const results = [];
  for (const task of tasks) {
    const t0 = now();
    log(`::group::${task.id} (${task.cmd})`);
    const res = spawn('bash', ['-eo', 'pipefail', '-c', task.cmd], { cwd, env, stdio: 'inherit' });
    log('::endgroup::');
    const durationSec = Math.max(0, Math.round((now() - t0) / 1000));
    const exitCode = res.error ? 1 : (res.status ?? 1);
    const signal = res.signal ?? null;
    const ok = !res.error && res.status === 0 && !signal;
    if (!ok) {
      const detail = res.error ? res.error.message : signal ? `signal ${signal}` : `exit ${exitCode}`;
      err(`::error::Task '${task.id}' failed (${detail}): ${task.cmd}`);
    }
    results.push({ id: task.id, cmd: task.cmd, ok, exitCode, signal, durationSec });
  }
  return { ok: results.every((r) => r.ok), results };
}

function main() {
  const raw = process.env.TASKS_JSON ?? '';
  const title = process.env.TITLE || 'Verify';
  const summaryPath = process.env.GITHUB_STEP_SUMMARY ?? '';
  const outputPath = process.env.GITHUB_OUTPUT ?? '';
  let tasks;
  try {
    tasks = parseTasks(raw, 'tasks_json');
    if (!tasks.length) throw new Error('tasks_json: must contain at least one task');
  } catch (e) {
    console.error(`::error::${e.message}`);
    process.exit(1);
  }
  const { ok, results } = runCheckBatch(tasks);
  if (summaryPath) {
    appendFileSync(summaryPath, `${formatCheckSummary(title, results)}\n`);
    if (outputPath) appendFileSync(outputPath, 'summary_written=true\n');
  }
  if (!ok) process.exit(1);
}

if (import.meta.url === `file://${process.argv[1]}`) main();
