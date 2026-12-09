# Testing standards

For the shared Cloudflare Worker engine in this repository and the repositories that call it. What the engine must DO is specified in
`openspec/specs/cloudflare-worker-delivery/spec.md`, the proposals under `openspec/changes/` and [cf-worker-v2.md](cf-worker-v2.md); this
page only says how to test it. Where a spec and the implementation disagree, record the disagreement and ask: a test must not pick a side.

## Layers and their responsibilities

| Layer | Proves | Does not prove | Here |
| --- | --- | --- | --- |
| Static (`actionlint` / `shellcheck`) | workflow syntax, `inputs.*` / `needs:` / non-`uses:` output refs, shell correctness | `$/` local action/callee existence, `$/` `with`/`secrets`/`outputs`, composite action `if:`/ordering, policy | `.github/actionlint.yaml`, `shellcheck-actions.py` |
| Unit | pure decisions: routing, planning, gate verdicts, lock identity, validation at trust boundaries | that a workflow wires them in | `scripts/cf-preview/*.test.mjs` |
| Integration | a script's behaviour against stubbed providers: what it calls, what it refuses, what it never leaks, order of remote effects | the provider's real behaviour | `scripts/cf-preview/test-*.sh`, `scripts/mcp/*.test.mjs` |
| Contract & Architecture | workflow wiring and structural boundaries not covered by `actionlint`: `$/` refs/callees, Required Checks, credential isolation, stage ordering, gating, YAML-vs-JS lock parity | GitHub scheduling, permissions, Environments | `check-workflows.py` + minimal `gha_expr.py`; callers' own boundary tests |
| E2E | real GitHub scheduling, permissions, reusable-workflow calls and Cloudflare | every branch of the policy | the canary on `cf-v2-scratch-caller` against the candidate SHA |

Put a rule in the cheapest layer that can actually fail when the rule is broken. Do not claim a higher layer from a lower one: a stub is not
Cloudflare, and `gha_expr.py` is not GitHub.

## Stable contract or implementation detail

Assert the contract. Let the detail change.

| Stable contract | Implementation detail |
| --- | --- |
| a public input, output or secret name | internal job display names (not Required Checks), step display names |
| public Required Check display names (`<caller job> / CI / Gate`, `Pipeline Gate`) | internal job IDs when references are updated, temporary file names under `.wrangler/` |
| "no credential or sensitive var reaches the build" | which line or step index holds the credential-free build, non-sensitive build env settings (`NODE_OPTIONS`) |
| "a fork pull request runs on an approved hosted runner" | the text of the `runs-on` expression |
| "these two runs serialize, those are isolated" | the exact concurrency group string |
| "refused, naming the stage / credential / id" | the sentence of the error message |
| "this option has this value" | the order of command-line options |
| "verify before the first remote effect" | the order of independent steps |
| `engine.sh <subcommand>`, cf-deploy `stage`, descriptor schema (internal interfaces between jobs) | YAML formatting and unrelated non-blocking additions |

## Contract boundaries: names, allowlists, engine, and callers

1. **Internal names**: Internal job IDs (when all `needs` / `jobs.*.outputs.*` / `needs.*.result` references are updated), internal job display names that are not Required Checks, step display names, and temporary filenames may be refactored freely.
2. **Public Required Check names**: `<caller job> / CI / Gate` is a public branch-protection contract (`_cf-worker-v2.yml` CI call display name `CI` and `_cf-worker-ci.yml` verdict job display name `Gate`), alongside `Pipeline Gate` in `.github/workflows/cf-worker-v2-ci.yml`. Note: on GitHub Free private repositories (`heaven-monorepo`, `blog`, `innovation-apps`), the rulesets and branch-protection API endpoints return HTTP 403, and `.github`'s `main` ruleset is disabled without required status checks; documented contracts in `docs/cf-worker-v2.md` and caller workflows are therefore the authoritative source, and tests must never alter branch protection.
3. **Security allowlists**: Approved hosted runners (`ubuntu-24.04`), job `permissions`, credential/sensitive env boundaries (including build-step sensitivity checks and `SMOKE_ENV`), resource allow/deny lists, and descriptor format checks (`validateDescriptor`) are security contracts and must never be widened or relaxed for extensibility.
4. **Engine contract**: Owned and verified in this repository (`scripts/cf-preview/`).
5. **Caller contract**: Owned and verified in each caller repository (`with:` inputs, change detection, bindings, app integration, and product behavior). Callers must NOT copy `gha_expr.py` or introduce large custom workflow checkers.

## When a hardcoded assertion is legitimate

Only when the literal value IS the contract, and the test says which one:

* **public**: input / output / secret names, documented output values (`production | preview | dev`);
* **compatibility**: retired symbols that must not return, an input kept so existing callers do not break, Environment names that carry protection rules;
* **security**: the approved hosted runners, permission sets, a credential or resource allowlist, a trust-boundary format check (`validateDescriptor`'s group regex);
* **branch protection**: a check context a ruleset requires. Name the ruleset or document that requires it.

Everything else is compared as a relation (equal / different / subset / before) or evaluated in a scenario.

## Proving a test is valid

A green test proves nothing until it has been seen to fail for the right reason.

1. **Negative**: break the contract on purpose; the test must fail with the message of THAT contract, not with a crash or another check.
2. **Positive**: make an equivalent refactor (rename, reorder independent steps, reformat, add something unrelated); the test must pass.
3. Every "must not happen" assertion is paired with a "does happen" case in the same harness (the smoke-secret detector must see the
   credentials in Production before its silence for a Preview means anything).

`scripts/cf-preview/test_workflow_policy_mutations.py` does 1 and 2 durably for the workflow policy: a new check comes with a mutation in it.

## Rules for AI agents (and people) adding tests

* No tautologies: the test must execute or evaluate the real thing. Re-implementing the logic inside the test and testing the copy proves nothing.
* Identify by behaviour (the stage a step runs, the output a job produces, the command it calls), never by display name or position.
* Never `substring in file`: parse the structure, evaluate the expression, run the script. A comment or an inverted operator satisfies a substring.
* Unsupported means FAIL. An expression, shape or command the test cannot judge is a failure, never a skip or a pass.
* Every path of a shell case ends in exactly one PASS or FAIL. `cmd && bad || { grep -q "message" && ok; }` can print neither.
* Never make a test green by deleting an assertion, widening a pattern or adding an exception. If the contract changed, say so in the PR.
* Report what was not run as NOT RUN with the reason.

## Ownership: shared engine and callers

| Engine (this repository) owns and tests | Caller repository owns and tests |
| --- | --- |
| event routing (which event delivers which target) | its app inputs: the values it passes to the public workflow |
| generic Verify / Test / E2E policy and the fail-closed Gate | change detection, and which app checks are required for which change |
| deployment lifecycle: build, publish, ledger, stale-SHA protection, artifact integrity | deployment ownership: which app, Worker, Environment and ref it delivers |
| migration orchestration (precheck, exact D1, once) | its resource bindings (D1, R2, KV, services) and that Preview / Dev never name Production ones |
| smoke and rollback behaviour | integration dependencies between its apps (order, upstream gates) |
| credential isolation (fork, build, Preview smoke, secret redaction) | app security: what its smoke / build commands do with what they receive |
| concurrency semantics | its business contracts (routes, schemas, content, SEO, accessibility) |
| public workflow input / output / secret compatibility | its own branch-protection check names |

Callers **do not re-test engine internals**: no assertions on engine expressions, job ids, step names, removed engine inputs or concurrency
strings. A caller asserts what it chooses (parsed values of its `with:` and its own files) and runs its own scripts to prove their behaviour.
The engine's resource audit is a second line of defence, not a reason to drop a caller's binding test.

## Running

```bash
cd actions/cf-preview && npm ci --ignore-scripts --omit=optional --no-audit --no-fund
```

```bash
scripts/cf-preview/test.sh full
```

`static` needs python3 with PyYAML, node, actionlint and shellcheck. The `Pipeline Gate` workflow runs the three suites.

## Limits of the policy checks

`gha_expr.py` implements ONLY the minimal expression subset used by these workflows (`==`, `!=`, `&&`, `||`, `!`, `()`, `fromJSON`, `toJSON`,
`format`, `success`, `failure`, `cancelled`, `always`, string/integer/bool/null literals, and property/string-key access); unused operators
(`<`, `<=`, `>`, `>=`), functions (`contains`, `startsWith`, `endsWith`, `join`), floats/hex, object filters, and `hashFiles` raise `Unsupported`
and fail closed. Scenarios model direct `needs` with `success` / `failure` / `cancelled` / `skipped` status propagation, enforce fail-closed
`continue-on-error` (absent or constant `false` only on critical jobs/steps), and execute the actual CI Gate command against fixture inputs
rather than emulating GitHub's scheduler, skip propagation across calls, permissions or Environments. Engine subcommands are recognised only
as `.../engine.sh <subcommand>`. Real behaviour is proven by the E2E canary.
