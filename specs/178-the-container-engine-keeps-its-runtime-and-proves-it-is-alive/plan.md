# Implementation Plan: the container engine keeps its runtime and proves it is alive

## Landed baseline and reuse

- `factory/supervision/container_project.py:164` owns the shared bare
  environment list; `resolve_project` owns confirmed operational assignments;
  `render_compose` and `render_env` are the pure rendering boundaries.
- `container/compose.demo.yaml` already carries the measured daemon spelling
  `systempaths=unconfined` and an explicit image PATH. Reuse the mechanism, not
  demo literals or its bundled-service topology.
- `factory/controlplane/config.py` owns typed gateway, direct, memory and
  Temporal configuration. Extend that vocabulary for host/engine endpoint views
  rather than adding a second parser.
- `factory/cli/install.py` owns the confirmed interview and engine selection;
  `factory/supervision/container_engine.py` owns preflight, Compose startup,
  readiness and in-engine verification.
- `factory/supervision/container_supervisor.py` owns the point after Temporal is
  ready and before the worker starts; `engine_identity.py` owns the atomic typed
  identity record.
- `factory/supervision/engine_upgrade.py` and `container_manifest.py` contain the
  independently qualified 174 transaction and ownership behavior. Preserve them
  and extend only the inputs needed before disruption.
- `scripts/ergane-env.sh` is the native operator helper and currently exports a
  default `TEMPORAL_ADDRESS`. Do not make a selected container install depend on
  whichever shell last evaluated it.
- Existing test ownership lives in `tests/test_container_project.py`,
  `tests/test_install_container_bringup.py`, `tests/test_container_engine.py`,
  `tests/test_container_supervisor.py`, `tests/test_engine_identity.py`,
  `tests/test_engine_upgrade.py` and the control-plane verification suites.

All symbols and anchors must be re-resolved against the dependency-complete
dispatch base. The lines above describe exact target `69fc9a7` and are not a
license to edit stale offsets.

## Implementation

### US1 — Image-owned runtime environment

Separate inherited image environment from host-provided values: omit `PATH` and
other image-owned runtime defaults rather than copying the installer's shell.
Use Docker Compose `config --format json` as a parser-only test with a
nonexistent socket, explicit empty env file and hostile host PATH. Retargeting
continues to change only owned image/version declarations. Image-metadata
inspection belongs to final artifact qualification, not factory gates.

### US2 — Declared credential names

Replace the fixed bare-name renderer with typed environment declarations derived
from confirmed configuration. Validate configured environment-variable names
before project writes. Required credentials use Compose's pre-create required
form; optional names remain optional; neither form persists a value. Cover a
custom master-key name, all supported subsystems, absent values and 174's
pre-disruption ownership snapshots.

### US3 — Endpoint projections

Add explicit host-facing and engine-facing endpoint projections to the existing
typed control-plane configuration or a typed installed-container view derived
from it. Managed same-project services use service DNS internally. External
loopback values need an explicit supported mapping or a pre-write refusal; never
guess the Docker bridge address. Keep the host CLI's published Temporal endpoint
separate from the engine supervisor's internal endpoint.

### US4 — Tier ownership and command selection

Before writing or starting a container project, inspect the existing supported
native unit/status seams and declared notifier/registry/landing identities.
Refuse conflicting ownership by default. Do not stop the live tier and do not
invent an unsafe `--force`. Endpoint resolution for later host commands reads
the installed selected tier, so a stale native shell export cannot outrank it;
native-only behavior remains unchanged when that tier is selected.

### US5 — Nested sandbox parity

Unify the nested-bwrap system-path option across generated project variants with
the exact equals spelling the daemon accepts. Strengthen verification so its
effective probe uses the same mount/`/proc` shape as the real sandbox launch.
The probe reports a refusal/remedy; it never edits AppArmor, seccomp or daemon
configuration.

### US6 — Image identity

Carry the full generated image reference into the supervisor and carry a digest
only from a captured host inspection with explicit provenance. Write those typed
values at the existing readiness boundary. Do not derive a repository reference
by treating `ERGANE_VERSION` as one, and do not fabricate a digest from a tag.
Re-run every 174 predecessor/retention control.

### US7 — Named-service liveness

Add a bounded Compose service-state read using structured `ps` output and make it
part of every readiness iteration. Terminal state ends the wait immediately.
Port reachability never substitutes for the named service, and in-engine
verification remains authoritative after both service and endpoint are ready.
Preserve the successful onboarding sequence and the existing retry boundary.

### US8 — Diagnostics and guidance

On failure, read only a bounded log tail through the captured runner, redact it
with the existing credential/path hygiene vocabulary, and report state/exit
code without claiming continued liveness. Failed or malformed diagnostics stay
non-successful. Update the container/engine docs, not the README overview unless
a proven broken command requires a narrow change. Preserve its command flow and
state the gateway/container, subscription and final-image qualification limits.

## Traps

1. **Omission preserves image PATH.** Rendering the host value, even explicitly,
   still erases the image's virtualenv. Test the resolved service environment.
2. **A bare Compose name is ambient state.** It is neither durable nor required;
   direct recreate from another shell can silently turn it into unset.
3. **A secret name is configuration; a secret value is not.** Derive and validate
   names, but never write values into `.env`, Compose, manifests, logs or tests.
4. **One URL has two observers.** Host loopback and container loopback are
   different machines. Do not “fix” this with an unverified bridge IP.
5. **Tier selection is ownership.** Two healthy processes can still corrupt one
   notifier, namespace, registry or landing branch. A free port is insufficient.
6. **The probe must match the launch.** A weaker bwrap probe has already said
   usable while every real launch failed at `/proc`.
7. **A version is not an image reference.** Preserve repository/tag and digest
   as separate fields with separate provenance.
8. **A port is not a process.** Combine endpoint reachability with the named
   Compose service's state and exit code.
9. **Diagnostics can leak.** Bound and redact logs; do not dump Compose inspect
   objects, environment arrays or labels wholesale.
10. **174 is already correct.** Keep its pre-stop read, ownership, atomic
    retarget, verification-gated cleanup and exact-repository policy intact.
11. **No live Docker in gates.** Parser and captured-child evidence is necessary
    but not final deployment proof. The operator later owns an isolated daemon.
12. **Subscription is a separate trust path.** This spec must not make a generic
    env mechanism look like container subscription qualification.

## Qualification

Each story runs focused tests first and the declared full gate, records compact
red/green evidence and stays below 64 KiB. Independent qualification uses a
detached exact-head candidate to parse both generated projects with Compose,
inspect the built image environment and identity, and exercise all captured
failure matrices. After a future container-support release candidate exists,
the operator must use a uniquely owned isolated container environment to
perform clean install, drained upgrade, rollback, nested-bwrap launch, service
crash and post-rollback checks. This qualification is not part of 0.6.0. No
shared daemon lifecycle or image cleanup is implied by this plan.
