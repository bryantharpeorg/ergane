---
state: landed
fixes:
- verify/the-gate-sandbox-scrubs-ergane-local-profile-so-every-factory-gate-runs-local-4
---

# The gate sees its host's profile

## Scope and authority

253 (D-070, D-072) let each host declare how wide its local gate runs, through
`ERGANE_LOCAL_PROFILE` in the worker's environment. That declaration never
reaches the one consumer it was written for. Every factory gate runs with
`scrubbed_env()`, and `SCRUBBED_ENV_ALLOWLIST` does not name the variable.
So `parallel_gate` falls back to local-4 on every host, whatever the host
declared.

The Operator approved this fix on 2026-10-14 as the first epic on the tharpebox
floor, with the worker staying on local-12. It is one story with one
mechanism: the declared profile name reaches the gate's command, and nothing
else does.

## What happened

**epic-247 us1 attempt 2, 2026-10-13 11:41 PM CT**, worker
`ergane-worker@21314947` (v0.7.0). The worker unit carried
`ERGANE_LOCAL_PROFILE=local-12` (systemd drop-in, confirmed with
`systemctl show`). The factory gate's `plan.json` recorded
`execution_profile` `local-4` with 4 workers. Every factory gate since then
reads the same: 255's two gates ran at local-4, in 2,270 s and 2,278 s.

253's 578 s local-12 PASS was an operator candidate run outside the gate
sandbox, not a factory gate. That is why it never exposed the scrub.

The consequence is operational. Each factory gate takes about 38 minutes
instead of about 10, and D-071's 3,600 s gate deadline cannot be reverted
until a factory gate has actually run at the declared width.

## User Scenarios & Testing

### User Story 1 - A gate runs at the width its host declared (Priority: P1)

As the Operator, I declare my host's gate profile once, in the worker's
environment, and every factory gate on that host runs at that width. The gate
still sees no credential and no other worker variable.

**Why this priority**: It is the whole spec. Until it lands, 253's declaration
is dead configuration.

**Independent Test**: Run real gates through `run_gates` with a parent
environment that declares a profile. Use the subprocess executor everywhere
and the bwrap executor where `/usr/bin/bwrap` exists. Read what the gate's own
command saw.

**Acceptance Scenarios**:

1. **Given** a worker environment with `ERGANE_LOCAL_PROFILE=local-8` and `LITELLM_MASTER_KEY` set, **When** `run_gates` runs a gate through `SubprocessGateExecutor` whose command prints both variables, **Then** the gate's output shows `local-8` for the profile and nothing for the key.
2. **Given** the same worker environment on a host where `/usr/bin/bwrap` exists, **When** `run_gates` runs the same gate through `BwrapGateExecutor` in a worktree nested inside its repository, **Then** the gate's output shows `local-8` and no key. Without bwrap the test is skipped and names the reason.
3. **Given** a gate whose command calls `scripts.ci_evidence.execution_profiles.local_profile` on its own environment, with the CPU count passed explicitly, **When** that gate runs with `ERGANE_LOCAL_PROFILE=local-12`, **Then** it reports `local-12` with 12 workers. The same gate with the variable unset or exported empty reports the local-4 default.
4. **Given** a worker environment with `ERGANE_LOCAL_PROFILE=local-99`, **When** the same gate's command resolves it, **Then** the value reaches the gate unchanged and the existing refusal names it (`unapproved execution profile`). There is no silent fall back to local-4.
5. **Given** the patched module, **When** `SCRUBBED_ENV_ALLOWLIST` is read, **Then** it equals the eleven names it held before plus `ERGANE_LOCAL_PROFILE`, in a test that pins the whole tuple. Every factory credential is still absent, and `scrubbed_env` of a hostile mapping still keeps only allowlisted names.

## Functional Requirements

- **FR-001**: A gate subprocess MUST receive `ERGANE_LOCAL_PROFILE` with its value unchanged whenever the worker process has it set non-empty, under both `SubprocessGateExecutor` and `BwrapGateExecutor`.
- **FR-002**: `SCRUBBED_ENV_ALLOWLIST` MUST gain exactly one name, `ERGANE_LOCAL_PROFILE`. Every factory credential, and every name not already on the list, MUST still be dropped. The entry MUST carry a comment saying why a host fact belongs on a list whose rule is "a gate's needs belong in the repo's own command".
- **FR-003**: With the variable unset or empty, the gate MUST see no `ERGANE_LOCAL_PROFILE`, so `parallel_gate` resolves local-4 as it does today. An unknown or oversized value MUST reach the gate unchanged, so 253's existing refusal fires inside the gate rather than being hidden by a silent local-4 fallback.

## Out of scope

- **The builder sandbox.** An implementer's own pre-handoff gate runs inside
  the agent boundary, which builds its environment from `PASSTHROUGH_ENV`
  after `--clearenv`. It therefore still runs local-4. That boundary carries
  credentials, so widening it is a separate decision for the Operator.
- **Reverting D-071's 3,600 s deadline.** The Operator does that after
  measuring the first factory gate at the declared width on the floor.
- **Choosing any host's profile, and redeploying the worker.** Both are
  Operator actions. The fix reaches the floor only after a worker deploy at
  the landed commit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
```
