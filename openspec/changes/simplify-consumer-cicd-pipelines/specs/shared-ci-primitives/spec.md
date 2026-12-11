## ADDED Requirements

### Requirement: Consumer CI simplification SHALL keep the existing shared engine unchanged

For the four scoped Cloudflare Worker consumers, CI simplification SHALL use supported v2 inputs, existing shared actions and repository-owned orchestration. All phases of this change SHALL leave shared workflows, composite actions, engine scripts, implementation tests, public inputs/outputs, runner routing and release tags unchanged. A shared-engine improvement is outside this change even when an evidenced blocker exists; it SHALL require a separately approved initiative.

#### Scenario: A caller can group inexpensive tasks using the existing task schema

- **WHEN** compatible short commands can run under the same setup and environment
- **THEN** the consumer MAY group them using the existing id/cmd contract
- **AND** each meaningful check, failure propagation and useful diagnostic output SHALL be preserved
- **AND** the engine interface SHALL remain unchanged.

#### Scenario: A shared limitation is discovered

- **WHEN** a consumer cannot satisfy an approved requirement using the existing supported contract
- **THEN** the consumer SHALL document a reproducible blocker and affected callers
- **AND** unrelated consumer work MAY proceed independently
- **AND** affected acceptance criteria SHALL be reported as blocked rather than falsely passed or bypassed
- **AND** the limitation SHALL be recorded as a deferred follow-up only; no shared modification, candidate rollout or release SHALL occur under this change.

#### Scenario: The four consumer implementations are ready for final review

- **WHEN** Phase 2 begins
- **THEN** the coordination session SHALL review correctness, measured efficiency and remaining risks
- **AND** SHALL verify that this initiative did not change shared executable code or release tags
- **AND** SHALL NOT initiate shared-engine development, even if a possible improvement is identified.

### Requirement: Required checks SHALL remain authoritative under lean triggers

Consumer repositories SHALL prefer PR-first validation where feature-push checks have no distinct purpose. Required validation SHALL apply to the actual PR merge candidate or merge-group revision, not another event's SHA. Consumers SHALL preserve applicable main, manual, lifecycle and security maintenance behavior.

#### Scenario: A feature branch with an open PR receives a new commit

- **WHEN** the PR update triggers required validation
- **THEN** an additional feature-push validation run SHALL NOT execute the same checks without a documented independent need
- **AND** the PR SHALL still execute its configured required Verify/Test/E2E on the actual merge candidate
- **AND** any failure or unexpected skip SHALL fail the required gate.

#### Scenario: A no-op change or workflow rename affects a required check

- **WHEN** classification proves an app unaffected
- **THEN** the applicable required gate SHALL complete with an explicit successful classification and intentional no-op
- **AND** missing/failed classification SHALL NOT be interpreted as unaffected.
- **WHEN** a required check context must change
- **THEN** an approved ruleset/check transition and real PR verification SHALL precede retirement of the old context
- **AND** an inaccessible or unresolved required-check configuration SHALL block that cutover.

#### Scenario: A fork PR or a deployment event is processed

- **WHEN** untrusted fork code is validated
- **THEN** it SHALL remain on the approved GitHub-hosted runner without privileged secrets or deployment.
- **WHEN** a delivery, migration or rollback is active
- **THEN** validation cancellation/concurrency changes SHALL NOT cancel or bypass the active safety-critical operation.

### Requirement: Monorepo affected classification SHALL preserve independent execution

Heaven Monorepo and Innovation Apps SHALL use shared repository-owned classification logic with correct revisions, actual dependencies, safe fallbacks, and explicit per-service decisions. Prefer one invocation per event where it preserves parallelism and correctness. Consumers MAY repeat the lightweight detector in independent workflows when consolidation would serialize v2 calls.

#### Scenario: A shared dependency or lockfile affects several services

- **WHEN** an eligible change impacts multiple applications
- **THEN** the shared classification logic SHALL identify all affected services
- **AND** independent service validation/delivery SHALL run according to their existing contracts
- **AND** detector and release-policy self-tests SHALL not be repeated merely because several services call the same classifier.

#### Scenario: Multiple validation-only calls would share a v2 concurrency group

- **WHEN** independent applications would serialize because reusable calls in the same workflow share the v2 run-ID fallback group
- **THEN** consumers MAY retain separate workflow run IDs and repeat the lightweight detector
- **AND** the consumer SHALL document the affected event class and verify execution with actual CI timestamps
- **AND** a material PR feedback regression SHALL require explicit acceptance before cutover.

#### Scenario: The diff cannot be resolved safely

- **WHEN** a base revision is unavailable or ambiguous
- **THEN** all potentially affected services SHALL be included conservatively
- **AND** an invalid head or failed classifier SHALL fail closed instead of reporting an unaffected result.

### Requirement: Pipeline optimization SHALL be measured against comparable evidence

Every scoped consumer change SHALL record baseline revision, observation window, event/change class, actual started jobs, cumulative assigned-runner duration, workflow wall/queue time where available, and meaningful correctness evidence. Runner label changes SHALL NOT be claimed as enforcing fleet-wide capacity. An all-skipped run SHALL NOT be counted as consumed runner time.

#### Scenario: A workflow run contains skipped jobs or long queue waits

- **WHEN** calculating the before/after resource cost
- **THEN** skipped jobs and queue time SHALL be separated from assigned-job execution
- **AND** any missing timing data or untested scenarios SHALL be reported explicitly
- **AND** reductions SHALL NOT be asserted without comparable evidence.
