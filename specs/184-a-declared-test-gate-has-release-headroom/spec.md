---
state: landed
# Source-attested 2026-09-15: US1 d632cf38c5c5a9b20d77655f1158679c88c5e1c4.
depends_on_landed:
  - 163-a-declared-gate-deadline-reaches-the-workflow
fixes:
  - verify/gate-timeout-headroom-collapses-under-concurrent-suites
---

# Feature Specification: a declared test gate has release headroom

**Created**: 2026-09-13

## Why this repair exists

The repository's active manifest gives its full pytest gate 900 seconds. That
window was chosen when the suite measured about 599 seconds. The suite has since
grown: spec 181 US1 attempt 1 reached 87 percent with no failure in its retained
84–87 percent tail, then recorded `TIMEOUT` at 900.0539 seconds with
`concurrent_gates=0`. The automatic retry inherited the same immutable
900-second dispatch pin, so it could only repeat the boundary rather than
repair an implementation defect.

This is the fifth recorded occurrence of the existing headroom finding. The
normal GitHub head suite for PR563 completed in 17m25s, so the repository's
declared full-test deadline needs a measured release-era margin. Spec 163
already makes manifest deadlines reach direct and roadmap dispatch; this story
changes the repository-owned declaration, not that mechanism.

The earlier spec-159 incident is an explicit trap: a `TIMEOUT` can mask assertion
failures earlier in the log. Qualification here must inspect the bounded output
for failures and require a complete pytest summary under the widened deadline;
absence of a timeout alone is not a passing result.

## User Scenarios & Testing

### User Story 1 - The full repository gate can finish before its declared boundary (Priority: P1)

As the release operator, I can run the repository's complete declared pytest
gate with enough headroom for its measured release-era runtime, without
weakening which tests run or how failures are classified.

**Independent Test**: Load the checked-in `ergane.yaml` through the production
manifest and dispatch configuration readers, prove the `test` gate still runs
exactly `uv run pytest -q`, its deadline pins 1800 seconds into a new epic, and
the existing workflow scheduling seam adds only its established 60-second
heartbeat grace. Then run the unchanged complete gate and require its final
pytest summary and exit code 0 before the 1800-second subprocess boundary.

**Acceptance Scenarios**:

1. **Given** the active repository manifest, **When** its gate and loop
   configuration are loaded, **Then** the `test` command remains exactly
   `uv run pytest -q`, its per-gate deadline is 1800 seconds, and a newly
   dispatched epic pins `gate_timeout_s=1800`.
2. **Given** that pinned epic configuration, **When** the workflow schedules
   `run_gates`, **Then** Temporal receives the existing 1860-second heartbeat
   bound without a real 30-minute sleep, a new timeout source, or a changed
   global default.
3. **Given** a test assertion that exits nonzero before the deadline or a gate
   that actually exceeds 1800 seconds, **When** verification composes the gate
   result, **Then** it still records `FAIL` or `TIMEOUT` respectively; the
   wider window does not turn failures into passes.
4. **Given** the repository's complete declared gate, **When** it runs under
   the new deadline, **Then** it reaches a complete pytest summary with exit
   code 0 and retains every existing test, skip, selection and ordering rule.
5. **Given** an epic already dispatched with 900 seconds, **When** the manifest
   changes, **Then** that historical input remains immutable; killed release
   epics are reset and relaunched from the landed declaration rather than
   silently rewritten in flight.

## Functional Requirements

- **FR-001**: The active `ergane.yaml` MUST declare `timeouts.test: 1800`.
- **FR-002**: The declared `test` gate command MUST remain exactly
  `uv run pytest -q`; the implementation MUST NOT omit, deselect, skip, xfail,
  shard or parallelize tests to obtain a shorter result.
- **FR-003**: The generic 600-second default, per-gate timeout semantics,
  subprocess termination behavior, 60-second workflow grace and immutable
  dispatch pin established by spec 163 MUST remain unchanged.
- **FR-004**: A committed regression MUST read this repository's real active
  manifest through production readers and prove the exact command, 1800-second
  gate deadline, 1800-second dispatch pin and 1860-second scheduled heartbeat
  bound. A fixture containing only the desired number is insufficient.
- **FR-005**: Existing negative controls for nonzero exits, actual timeouts,
  malformed declarations, omitted deadlines and already-pinned inputs MUST
  remain active and green.
- **FR-006**: Independent qualification MUST run the unchanged complete gate,
  inspect the retained output for earlier `FAILED`/`ERROR` results, and require
  the complete pytest summary plus exit code 0 before calling the finding
  resolved.
- **FR-007**: The repair MUST NOT change package behavior, dependencies,
  personas, models, routes, attempt budgets, Docker/container scope, release
  credentials, publication permissions or the paused roadmap.

## Scope Boundaries

- This story repairs only the repository-owned gate window. It does not repair
  any spec-181 audit behavior, spec-183 wheel validation or spec-182 assertion.
- It authorizes no worker deployment, account access, provider call, Docker
  action, release publication or operator-written production implementation.
- Specs 181 and 183 depend on this story so their fresh executions are pinned
  from the landed declaration. Running and historical executions are not
  mutated.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
```
