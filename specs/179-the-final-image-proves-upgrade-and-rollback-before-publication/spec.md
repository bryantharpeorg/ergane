---
state: deferred
depends_on_landed:
  - 178-the-container-engine-keeps-its-runtime-and-proves-it-is-alive
---

# Feature Specification: the final image proves upgrade and rollback before publication

**Created**: 2026-09-13

## Provenance and boundary

On 2026-09-13 the operator removed Docker/container support from the 0.6.0
release boundary. This qualification route is preserved for a later release
that explicitly restores container support; it is not a 0.6.0 dependency or
promotion gate and MUST be re-refined against that future release workflow.

Spec 174 repaired the immutable upgrade transaction, and spec 178 owns the
remaining generated-environment, endpoint, sandbox, identity and liveness
defects. Their daemon-free tests cannot prove that the exact image actually
installs, survives a drained upgrade, rolls back and re-upgrades. The release
host cannot supply that proof because its only Docker daemon owns Ollama, the
gateway and unrelated services.

GitHub-hosted PR CI already builds the image and starts small CLI probes on an
ephemeral daemon. The existing `test-release.yml` also exists on the default
branch and is manually dispatchable on another branch with `--ref`, but every
current job publishes to TestPyPI or GHCR. This spec adds a structurally separate
non-publishing qualification path and a deterministic lifecycle harness. It
does not run that final qualification, publish any artifact, use a real account,
promote main, change a live service, or authorize the existing publication
rehearsal.

Factory gates for this spec remain Docker-free. They validate workflow reachability
and captured child/state-machine seams. Only a later explicit operator run may
use the job-owned ephemeral daemon against an exact dependency-complete future
container candidate.

## User Scenarios & Testing

### User Story 1 - Qualification cannot reach publication (Priority: P1)

As the release operator, I can select a non-publishing qualification mode whose
token permissions and reachable commands cannot upload a package, image, tag,
release or evidence artifact.

**Independent Test**: Parse the real workflow as a job graph and prove both mode
reachability and permissions without dispatching it.

**Acceptance Scenarios**:

1. **Given** the filename-bound TestPyPI workflow, **When** its dispatch inputs are parsed, **Then** an explicit qualification mode exists, is the safe default, and the trusted-publisher filename remains unchanged — proven by a workflow contract test.
2. **Given** qualification mode, **When** reachable jobs and steps are expanded, **Then** only a job with `contents: read` can run and no OIDC, package-write, registry-login, publish, push, release-create/upload or artifact-upload step is reachable — proven by an allowlist/denylist graph test over executable fields rather than comments.
3. **Given** a candidate input that is absent, short, non-hex or does not match the checked-out commit, **When** qualification starts, **Then** it refuses before Docker inspection or build — proven by captured checkout/preflight tests.
4. **Given** a full forty-hex candidate SHA, **When** qualification checks it out, **Then** the recorded commit and tree come from that immutable SHA and a dirty or different checkout refuses — proven by a disposable Git fixture.
5. **Given** explicit publication-rehearsal mode, **When** the workflow graph is evaluated, **Then** existing TestPyPI/GHCR jobs retain their prior ordering and permissions while qualification is unreachable — proven without running either mode.

---

### User Story 2 - One job-owned daemon proves the candidate starts (Priority: P1)

As the release operator, I can exercise the built wheel and exact local image in
an isolated hosted job without borrowing ambient configuration or touching
resources the job did not create.

**Independent Test**: Drive the harness with captured Git, build, Compose and
probe children plus a synthetic resource inventory; the final operator later
runs the same commands on the hosted daemon.

**Acceptance Scenarios**:

1. **Given** any environment other than a declared GitHub-hosted runner with a unique run identity and runner-temporary root, **When** the lifecycle harness starts, **Then** it refuses before contacting Docker and exposes no force bypass — proven by environment matrices.
2. **Given** an exact candidate, **When** local artifacts are prepared, **Then** wheel, sdist and image all report the same version/commit identity, the image retains `/opt/ergane/.venv/bin` in PATH, runs as the declared numeric user and is never pushed — proven by captured build/inspect/run ordering.
3. **Given** synthetic local control-plane services and empty job-owned roots, **When** clean container installation runs, **Then** the product's generated operational project and supported CLI boundaries are exercised; no hand-written substitute project can satisfy the scenario — proven by command and generated-byte evidence.
4. **Given** the installed candidate, **When** readiness and an in-engine probe run, **Then** named-service state, endpoint reachability, image identity and a real nested-bwrap launch all pass before success is reported — proven by ordered probe evidence.
5. **Given** a controlled engine crash, **When** readiness is repeated, **Then** it fails early with state/exit code and bounded redacted diagnostics, then recovery restores the same candidate without reading credentials or ambient services — proven by crash/recovery evidence.

---

### User Story 3 - Drained upgrade, rollback and re-upgrade are one proof (Priority: P1)

As the release operator, I receive one bounded record showing the released
predecessor and exact candidate both run, the predecessor remains available for
rollback, and no unrelated image or service changes.

**Independent Test**: Execute the lifecycle state machine with captured children
and immutable image identities, then run it once on the final hosted candidate.

**Acceptance Scenarios**:

1. **Given** the public released predecessor and local candidate, **When** the harness inventories them, **Then** it records immutable repository/digest identity for both and refuses mutable, missing or cross-repository inputs — proven by manifest matrices.
2. **Given** a healthy predecessor with zero open epics, **When** upgrade begins, **Then** it records the drained state, uses the supported engine-upgrade CLI, starts the exact candidate and proves candidate identity/liveness before any cleanup — proven by ordered lifecycle evidence.
3. **Given** a verified candidate, **When** retention is inspected, **Then** the exact predecessor remains local and no image outside Ergane's exact repository or newer/equal release is removed — proven by before/after image inventories.
4. **Given** the retained predecessor, **When** the job restores the owned pre-upgrade project snapshot and starts rollback, **Then** predecessor identity/liveness pass; a second supported upgrade then returns to and verifies the same candidate digest — proven by rollback/re-upgrade evidence.
5. **Given** success or any crash point, **When** cleanup and reporting finish, **Then** only resources carrying the exact run identity are removed and one bounded credential-free JSON record names commands, statuses, digests, service states and cleanup results — proven by failure-injection and payload schema tests. The workflow uploads no artifact; the operator retains the exact run log as release evidence.

## Functional Requirements

- **FR-001**: Qualification MUST be an explicit mode of the existing
  filename-bound manual workflow and MUST be the non-publishing default.
- **FR-002**: Qualification MUST have `contents: read` only and MUST make every
  publication, registry-login, tag/release and artifact-upload step unreachable.
- **FR-003**: Qualification MUST require and verify a full immutable candidate
  commit SHA before any Docker contact.
- **FR-004**: The harness MUST refuse outside a uniquely identified
  GitHub-hosted job and MUST have no force override for that ownership check.
- **FR-005**: Wheel, sdist, source and local image identities MUST agree and the
  candidate image MUST never be pushed.
- **FR-006**: Clean install MUST exercise the generated operational project and
  supported host/engine CLI boundaries using only synthetic local services.
- **FR-007**: Candidate qualification MUST prove PATH/runtime identity,
  named-service liveness, in-engine verification, nested-bwrap launch and
  truthful controlled-crash diagnostics.
- **FR-008**: Upgrade MUST begin from the exact released predecessor with zero
  open work, use the supported upgrade boundary and verify the exact candidate
  before cleanup.
- **FR-009**: Qualification MUST prove predecessor retention, rollback
  liveness and re-upgrade to the same candidate digest.
- **FR-010**: Resource cleanup MUST be label/run-identity bounded and MUST NOT
  prune or remove unrelated images, containers, networks, volumes or services.
- **FR-011**: The final evidence record MUST be bounded, structured and free of
  credentials, environment dumps, host-private paths and unbounded logs.
- **FR-012**: Factory gates MUST not contact Docker, providers, credentials,
  live services, Temporal or publication endpoints.
- **FR-013**: The final qualification run MUST target the dependency-complete
  candidate of a future release that explicitly restores container support and
  MUST pass before that container release is promoted or published.
- **FR-014**: The publication-rehearsal mode and trusted-publisher filename MUST
  remain compatible, but running that mode remains a separate operator action.

## Success Criteria

- **SC-001**: Workflow tests prove qualification has zero reachable publication
  capability and publication rehearsal has zero reachable qualification job.
- **SC-002**: Every invalid/mismatched candidate refuses before Docker contact.
- **SC-003**: A final hosted run proves clean install, nested sandbox, controlled
  crash, predecessor upgrade, rollback and re-upgrade at exact digests.
- **SC-004**: The final run changes only resources labeled with its unique run
  identity and reports an empty owned-resource inventory after cleanup.
- **SC-005**: The bounded JSON evidence record and GitHub run identity are
  reconciled into that future container release audit before promotion.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-014]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-007, FR-010, FR-012]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-008, FR-009, FR-010, FR-011, FR-013]
```

## Out of Scope

Publishing to TestPyPI, PyPI or GHCR; creating a tag or GitHub release; changing
main; real account, provider or subscription qualification; modifying the
release host's Docker daemon; automatic product rollback; generic CI platform
support; and resolving findings not named by specs 174/178 remain separate.
