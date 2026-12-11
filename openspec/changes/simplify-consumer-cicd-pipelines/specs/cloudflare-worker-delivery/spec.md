## ADDED Requirements

### Requirement: Consumer pipeline simplification SHALL preserve verified delivery

The scoped consumer refactors SHALL preserve existing v2 target/driver, exact revision, credential and environment isolation, migration ordering, smoke verification, recovery, and release contracts. The shared v2 implementation and public contract SHALL remain unchanged throughout this consumer-only initiative. Existing consumer delivery policy SHALL NOT be changed merely to reduce job counts; any shared-engine limitation SHALL be recorded as a deferred follow-up outside this change.

#### Scenario: A consumer delivers two existing nonproduction targets

- **WHEN** Blog's PR Preview and fixed Dev delivery are both authorized by its existing policy
- **THEN** its second call MAY retain the existing empty validation task configuration after its predecessor passes
- **AND** each target SHALL still use its own correct build environment, resource identity, migration policy and verified smoke
- **AND** a separate target policy or unsafe cross-run validation reuse SHALL NOT be introduced by this change.

#### Scenario: A deployment cannot be verified

- **WHEN** delivery is skipped, fails, rolls back, is stale, or is merely reachable via Access liveness
- **THEN** it SHALL NOT be represented as a new content-verified deployment or satisfy a release gate on that basis
- **AND** existing failed/pending deployment reconciliation and safe recovery SHALL remain possible.

### Requirement: Heaven cross-service coordination SHALL be lean without losing reconciliation

Heaven Monorepo SHALL avoid unnecessary completion-event fan-out by using explicit consumer-owned coordination where safe. Production OIDC integration and release SHALL require the relevant verified deployed identities and existing cross-service readiness, including pending integration after earlier failure or stale attempts. Same-run job completion alone SHALL NOT prove readiness.

#### Scenario: Multiple app deliveries complete or successive commits race

- **WHEN** ID, Test Client and/or Checkin complete eligible deployments
- **THEN** coordination SHALL evaluate the actual verified deployment identities and pending work
- **AND** a valid integration verdict and release SHALL not be duplicated or applied to a stale/mismatched deployment
- **AND** unaffected service skips SHALL NOT be mistaken for new deployments.

#### Scenario: A failed integration is followed by an unaffected main commit

- **WHEN** earlier verified deployment changes remain pending integration
- **THEN** the later eligible coordinator SHALL still reconcile that pending work
- **AND** release SHALL remain blocked until the relevant real OIDC integration succeeds.

#### Scenario: A manual Native Dev promotion or an ineligible completion occurs

- **WHEN** the fixed Dev target is explicitly promoted under its existing policy
- **THEN** its applicable deployed OIDC check SHALL remain available
- **AND** no Production release or post-Production ZAP SHALL be triggered by Dev.
- **WHEN** an OIDC completion is skipped, cancelled, failed, stale, or otherwise ineligible
- **THEN** no Production baseline ZAP workload SHALL be launched on its basis
- **AND** weekly/manual ZAP and manual provisioning/backup functionality SHALL remain available.

### Requirement: Heaven backup-site image optimization SHALL preserve ownership and recoverability

The NAS backup-site pipeline MAY reuse unaffected images when compatible immutable image identities are proven healthy and deployment ownership, mutual exclusion across writers, and safe bootstrap are demonstrated. If these prerequisites cannot be verified, the optimization SHALL be deferred and existing deployment behavior preserved. Impact classification SHALL cover shared build inputs and reconcile missed or failed prior deployment/build work; manual recovery SHALL remain supported.

#### Scenario: Only one application has changed

- **WHEN** a known-good unaffected image and complete compatible deployable pair are proven
- **THEN** only the affected image SHALL require rebuild
- **AND** backup-site deployment SHALL use the correct verified image identities.
- **WHEN** an image is stale, missing, unverified, or a prior delivery was missed
- **THEN** the pipeline SHALL reconcile or conservatively rebuild rather than falsely report no work.
