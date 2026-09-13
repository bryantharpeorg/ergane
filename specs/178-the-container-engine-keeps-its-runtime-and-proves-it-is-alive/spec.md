---
state: deferred
depends_on_landed:
  - 174-the-engine-upgrade-continuation-keeps-its-predecessor
fixes:
  - container/a-bare-compose-passthrough-resolves-to-unset-so-an-engine-recreated-from-an-ordinary-shell-is-silently-non-functional
  - container/ergane-env-sh-exports-temporal-address-and-silently-points-every-container-tier-command-at-the-native-tier
  - container/nested-bwrap-proc-mount-refused-on-current-kernel
  - container/one-base-url-must-be-valid-on-the-host-and-inside-a-bridged-engine-and-nothing-checks-that-it-is
  - container/the-compose-env-passthrough-is-a-fixed-list-so-an-operator-configured-credential-name-is-never-forwarded
  - container/the-generated-compose-forwards-the-hosts-path-and-erases-the-images-own-venv
  - container/nothing-detects-that-the-native-tier-is-running-so-two-tiers-share-one-bot-one-registry-and-one-landing-branch
  - container/the-engine-identity-record-does-not-identify-the-image-it-is-running
  - container/the-install-reports-the-engine-came-up-and-is-still-running-without-checking-either
---

# Feature Specification: the container engine keeps its runtime and proves it is alive

**Created**: 2026-09-12

## Provenance and boundary

On 2026-09-13 the operator removed Docker/container support from the 0.6.0
release boundary to ship the client-neutral package sooner. This continuation
is preserved for a later container-support release, but it is not a 0.6.0
dependency and MUST NOT be dispatched merely to qualify or publish 0.6.0.

Spec 174 repaired the upgrade transaction itself: exact-repository retention,
pre-stop predecessor identity, persistent requested-image selection and atomic
ownership refusal are landed and independently qualified at `69fc9a7`. A
read-only Compose render of that same target then proved the generated reference
project forwards the host's `PATH`, replacing the image's
`/opt/ergane/.venv/bin` prefix. Current source also still uses a fixed bare-name
environment list, one host/container control-plane document, operational
security options without the measured nested-bwrap `systempaths=unconfined`
requirement, and port-only readiness wording that can call a dead container
running.

This deferred continuation gives those still-current mechanisms new immutable
work. It does not
rerun spec 166 or 174, use the shared Docker daemon, start or stop a container,
touch the live native worker, inspect a real credential, enable a subscription
route, change Ollama/gateway/model settings, or publish an image. Factory gates
must remain daemon-free. A later operator qualification owns a uniquely isolated
final-candidate image, real drained upgrade and rollback.

Codex and Claude subscription execution inside the container tier is explicitly
not established here. The supported container release route is the declared
gateway route. Subscription use remains limited to a separately qualified,
trusted private worker and must not be inferred from generic credential
forwarding.

## User Scenarios & Testing

### User Story 1 - Compose preserves the image runtime path (Priority: P1)

As an operator, regenerating or upgrading the engine cannot replace the
executable environment baked into its image with the shell that invoked Compose.

**Independent Test**: Render the real reference and operational projects, parse
them with Docker Compose using a deliberately hostile host `PATH`, and inspect
the resolved JSON without contacting a daemon.

**Acceptance Scenarios**:

1. **Given** a host `PATH` without `/opt/ergane/.venv/bin`, **When** the reference
   and generated projects are parsed, **Then** neither project forwards that host
   value and the service inherits or explicitly retains the image's executable
   path.
2. **Given** an owned project with unrelated environment and mount selections,
   **When** the image is retargeted, **Then** those selections and ownership
   guarantees from 174 remain unchanged.

### User Story 2 - Compose forwards only declared credential names (Priority: P1)

As an operator, the generated project forwards the validated credential names I
confirmed, without persisting their values or silently turning missing required
configuration into an empty value.

**Independent Test**: Render custom required and optional credential-name
matrices through the real project generator and parser-only Compose boundary
with all values synthetic or absent.

**Acceptance Scenarios**:

1. **Given** `llm.master_key_env` and other supported subsystem credential names
   differ from Ergane's defaults, **When** the operational project is generated,
   **Then** exactly those validated names are forwarded; unrelated credential-
   shaped variables are absent and no credential value is written to a generated
   file, manifest, annotation or command.
2. **Given** a required declared credential is absent during direct Compose
   invocation or `ergane engine upgrade`, **When** startup is requested, **Then**
   it refuses before stop/create with the variable name and remedy rather than
   creating a healthy-looking engine with an unset value.
3. **Given** optional credentials are absent, **When** the same project renders,
   **Then** absence remains explicit and valid; it is not converted to a required
   secret, empty persisted value or guessed default.

### User Story 3 - Host and engine endpoints are explicit views (Priority: P1)

As an operator, host commands and the bridged engine each receive an address
that is valid from their own network namespace.

**Independent Test**: Exercise confirmed managed and external gateway, memory
and Temporal configuration through separate host/engine projections, including
loopback and unavailable mappings, using captured network seams only.

**Acceptance Scenarios**:

1. **Given** an external gateway or memory service named by host loopback,
   **When** the container project is confirmed, **Then** the engine receives a
   separately valid container-reachable endpoint or installation refuses before
   writing/starting; no one URL is asserted valid in both network namespaces.
2. **Given** managed services in the same Compose project, **When** engine
   configuration is rendered, **Then** service DNS names are used inside the
   project while the host retains its published endpoint.

### User Story 4 - One selected tier owns commands and coordination (Priority: P1)

As an operator, installing the container tier cannot silently share coordination
identity with a live native tier or leave later CLI commands pointing at it.

**Independent Test**: Feed simulated native-unit state and installed-tier
declarations through captured preflight and connection seams before any project
or service mutation.

**Acceptance Scenarios**:

1. **Given** a native Temporal/worker/notifier tier is active, **When** container
   installation is requested, **Then** a named preflight refuses before project
   or lifecycle mutation unless an explicit supported coexistence configuration
   proves distinct ports, namespace, notifier ownership, registry and landing
   branch.
2. **Given** the operator selected the container tier, **When** host CLI
   commands run after installation, **Then** installed configuration wins over a
   stale native `TEMPORAL_ADDRESS`; the native environment helper cannot silently
   redirect those commands.
3. **Given** an existing valid native-only setup, **When** no container tier is
   selected, **Then** its environment and commands retain their current behavior.

### User Story 5 - Nested sandbox verification matches the real launch (Priority: P1)

As an operator, container verification exercises the same nested bwrap shape the
factory will launch and refuses a configuration that only passes a weaker probe.

**Independent Test**: Parse every generated security-option variant and exercise
the exact bwrap probe and launch argv under a container-like filesystem fixture
without Docker.

**Acceptance Scenarios**:

1. **Given** the current Docker/kernel masked `/proc` behavior, **When** the
   operational project is generated, **Then** its security options carry the
   daemon-accepted `systempaths=unconfined` spelling alongside the existing
   seccomp/AppArmor/no-new-privileges policy, and the reference/demo/operational
   variants cannot drift.
2. **Given** a host-probe success but a real nested bwrap invocation failure,
   **When** container verification runs, **Then** the actual invocation is the
   deciding control and the remedy names the missing container security option;
   a weaker probe cannot certify the sandbox usable.

### User Story 6 - Engine identity names the selected image (Priority: P1)

As an operator, the running engine identifies the full selected image and its
observed digest instead of presenting a version-like string as an image identity.

**Independent Test**: Drive the real container-supervisor identity writer with
captured image-reference and digest inputs, including missing-digest and upgrade
predecessor cases.

**Acceptance Scenarios**:

1. **Given** a generated project selects an immutable image reference and a
   locally observed digest is available, **When** the supervisor becomes ready,
   **Then** its identity records the full selected repository/tag and digest;
   it never stores a bare version in the image-reference field.
2. **Given** no trustworthy digest, **When** identity is written, **Then** the
   full selected image reference remains present and digest stays explicitly
   unavailable rather than fabricated.
3. **Given** an upgrade/restart, **When** pre-stop and replacement identities are
   read, **Then** 174's sticky predecessor and retention behavior remains green.

### User Story 7 - Readiness proves the named service is live (Priority: P1)

As an operator, installation reports success only when the named Compose service
is running, its endpoint answers and its in-engine verification passes.

**Independent Test**: Script captured `compose up`, structured `ps`, port probes
and in-engine verification across starting, running, crash-exited and mismatched-
listener states.

**Acceptance Scenarios**:

1. **Given** the engine exits before its port opens, **When** readiness polls,
   **Then** polling stops immediately, reports service state and exit code, and
   never says the engine is still running.
2. **Given** the port answers but the named service is absent or exited,
   **When** readiness evaluates the project, **Then** it refuses rather than
   treating reachability as liveness or executing verification in another tier.
3. **Given** the service is running but in-engine verification fails, **When**
   installation returns nonzero, **Then** its message states the observed live
   service status without promising future liveness and preserves the bounded
   diagnostic/retry path.
4. **Given** service-running, correct published endpoint and successful
   in-engine verification, **When** install completes, **Then** the existing
   onboarding success flow remains intact.

### User Story 8 - Failure diagnostics are bounded and public guidance stays true (Priority: P1)

As an operator, a failed container start produces finite sanitized evidence, and
the maintained guidance describes only the deployment path the release proves.

**Independent Test**: Feed malformed, failed, timed-out and secret-shaped
Compose state/log results through captured diagnostics, then validate the
container documentation and unchanged README command flow.

**Acceptance Scenarios**:

1. **Given** `compose ps` or log inspection fails, times out, returns malformed
   JSON or contains credential-shaped text, **When** diagnostics run, **Then**
   failure remains bounded, sanitized and non-successful without hanging or
   exposing raw environment/labels.
2. **Given** the repaired gateway-routed container path and the separately held
   subscription path, **When** an operator reads the container and engine
   guidance, **Then** it preserves the existing README/onboarding commands,
   names the gateway support boundary and requires the later real-image
   qualification without claiming container subscription support.

## Functional Requirements

- **FR-001**: Generated projects MUST NOT forward the invoking host's `PATH` or
  replace the image's executable path; image defaults and installed CLI startup
  MUST be proven through parsed Compose output and the final image.
- **FR-002**: Forwarded credential names MUST derive from the validated confirmed
  configuration, use a strict environment-name grammar and never persist secret
  values or admit unrelated ambient variables.
- **FR-003**: Required startup variables MUST refuse before disruptive lifecycle
  work when absent; optional variables MUST remain optional and explicit.
- **FR-004**: Host-facing and engine-facing endpoints MUST be modeled separately
  whenever network namespaces make one address invalid; loopback MUST NOT be
  rewritten or accepted without a declared, tested mapping.
- **FR-005**: Container installation MUST detect conflicting native-tier
  ownership before mutation and MUST NOT silently share notifier, namespace,
  registry or landing-branch state.
- **FR-006**: Host CLI endpoint resolution MUST honor the installed selected tier
  and MUST NOT be overridden by a stale native helper export.
- **FR-007**: The operational nested-bwrap configuration MUST include the exact
  daemon-accepted system-path option and verification MUST exercise the real
  launch shape rather than certify a weaker probe.
- **FR-008**: Engine identity MUST record the full selected image reference and
  an observed digest or explicit unavailability; a bare version is not an image
  reference.
- **FR-009**: Readiness MUST combine named Compose-service state with endpoint
  reachability, stop early on terminal service state and never describe an exited
  service as running.
- **FR-010**: Failure diagnostics MUST be finite, redacted and structured around
  state/exit code plus bounded logs; malformed or unavailable diagnostics remain
  a failure, not a success default.
- **FR-011**: Spec 174 ownership, atomic retargeting, predecessor retention,
  cleanup gating and no-force/prune behavior MUST remain covered unchanged.
- **FR-012**: README/onboarding behavior MUST remain intact, and container docs
  MUST label gateway support, subscription limitations and the later real-image
  qualification boundary without claiming synthetic evidence is deployment proof.
- **FR-013**: Factory gates MUST use disposable files, parsers and captured child
  seams and MUST NOT contact Docker, live services, credentials, providers,
  Temporal or the native worker.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-011, FR-013]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-002, FR-003, FR-011, FR-013]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-004, FR-013]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-005, FR-006, FR-013]
US5:
  depends_on: []
  depends_on_merged: [US4]
  implements: [FR-007, FR-013]
US6:
  depends_on: []
  depends_on_merged: [US5]
  implements: [FR-008, FR-011, FR-013]
US7:
  depends_on: []
  depends_on_merged: [US6]
  implements: [FR-009, FR-011, FR-013]
US8:
  depends_on: []
  depends_on_merged: [US7]
  implements: [FR-010, FR-012, FR-013]
```

Every story is merge-ordered because the generated project, installed selection
and lifecycle reader are one contract. These eight slices replace the earlier
four cross-cutting draft stories before any dispatch. Re-slice again under new
story IDs if code, tests and evidence still cannot fit the 64 KiB story bound.

## Out of Scope

Enabling container subscription personas; mounting or copying an interactive
operator home; changing model/persona/ladder routing; creating a hosted gateway
or memory service; implementing generic multi-tier clustering; changing Docker
or kernel policy on the operator's behalf; using the shared release host daemon
in factory gates; automatic rollback; image publication/signing; and resolving
the separate SSH-alias or operator-log-stream findings. Those remain explicit
limitations or separately authorized work.
