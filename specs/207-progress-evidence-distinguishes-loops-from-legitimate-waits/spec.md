---
state: ready
depends_on_landed:
- 204-bounded-native-events-have-one-journal
- 195-a-launch-proves-its-runtime-policy-and-capabilities
---

# Progress rules and uncertainty clock

## Outcome and scope

This implementation spec delivers **progress rules and uncertainty clock** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 193). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - Progress evidence stays bounded and honest (Priority: P1)

As an operator, I can tell whether an agent is alive, doing something useful,
waiting for a named reason, finished or simply unobservable.

**Independent Test**: Real124 cursor consumer with changing and incomplete
event streams, source rotation, two projects and bounded retained state.

**Acceptance Scenarios**:

1. **Given** qualified observations from an actual invocation, **When** state
   is projected, **Then** liveness, activity, relevant progress, named wait,
   terminal result and coverage gaps remain separate attributable facts.
2. **Given** fresh heartbeat or growing output without a relevant completion,
   **When** state is assessed, **Then** neither health nor blocked-step completion
   is inferred and no recovery count is reset.
3. **Given** reordered, duplicate, wrong-target or old-generation evidence,
   **When** the projection advances, **Then** it cannot clear or advance another
   incident, and valid per-source cursors remain duplicate-safe.
4. **Given** a large stream, invalid version or retention gap, **When** the
   consumer runs, **Then** read/state bounds hold and incomplete coverage is
   explicit without raw prompt, hidden reasoning, secret or whole-log retention.

### User Story 2 - Known loops and failures are recognized with counterexamples (Priority: P1)

As an operator, Ergane notices confirmed repetitive failure before I have to
watch it, while leaving legitimate quiet or repetitive work alone.

**Independent Test**: Versioned incident corpus through the real projection and
detector caller, including the two audit shapes labelled synthetic until actual
sanitized traces are available.

**Acceptance Scenarios**:

1. **Given** qualified repeated no-op activity or repeated reads of the same
   already-consumed completed result, or recurrence of the same factual question
   after its answer demonstrably reached the resumed agent, **When** the versioned rule's evidence
   and window are satisfied, **Then** one confirmed-loop assessment identifies
   the blocked operation, cause class, evidence and applicable recovery capability.
2. **Given** authoritative unexpected process exit or a qualified impossible
   wait on an already-terminal owned operation, **When** the rule matches,
   **Then** confirmed crash/wedge is distinct from a launch that never started,
   provider outage, normal completion or incomplete telemetry.
3. **Given** quiet reasoning, live tests/CI, declared repeated work, provider
   backoff, an operator decision or a dependency wait, **When** controls run,
   **Then** the detector never confirms failure solely from elapsed silence,
   unchanged files or an arbitrary process id.
4. **Given** unchanged repeated evidence, partial progress or a renamed error,
   **When** the incident is reevaluated, **Then** no repeated model/notification
   work occurs and196's per-cause history remains intact until its own reset proof.

### User Story 3 - Quiet uncertainty asks at the shared operation limit (Priority: P1)

As an operator, I am asked when inconclusive work has waited long enough, using
one configurable rule rather than inconsistent timers in each client.

**Independent Test**: Actual common manifest parsing and durable clock consumer
under time-skipping, including a30-minute test and a nondefault fallback.

**Acceptance Scenarios**:

1. **Given** a quiet test with its own30-minute deadline, **When** ten minutes
   passes, **Then** the uncertainty observer keeps monitoring; it asks at the
   actual operation deadline without altering the test's own timeout behavior.
2. **Given** no trustworthy inner-operation deadline, **When** the resolved
   common fallback expires, **Then** one attention request shows the operation,
   uncertainty evidence and configured limit; an outer multi-hour attempt limit
   cannot hide the missing inner deadline.
3. **Given** heartbeat, reconnect, provider change, source rotation or clock
   skew, **When** uncertainty continues, **Then** the same persisted interval
   is not silently restarted or expired early.
4. **Given** an already-alerted interval or trusted resolution, **When** further
   checks arrive, **Then** unchanged work emits no repeated interruption,
   resolution updates the same incident, and no alert grants termination.

## Functional Requirements

- **FR-001**: Progress projection MUST separate liveness/activity/progress/wait/terminal/gaps and remain bounded and attributable.
- **FR-002**: Known loop/crash/wedge assessments MUST require positive qualified evidence and pass healthy-wait negative controls.
- **FR-003**: Unchanged observations MUST not cause repeated interpretation/alerts or reset recovery allowances.
- **FR-004**: Uncertainty MUST use the shared configurable fallback or actual operation deadline with durable clock identity.
- **FR-005**: Attention MUST preserve running work and update one incident without introducing termination authority.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
US2:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-002
  - FR-003
US3:
  depends_on: []
  depends_on_merged:
  - US1
  implements:
  - FR-004
  - FR-005
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
