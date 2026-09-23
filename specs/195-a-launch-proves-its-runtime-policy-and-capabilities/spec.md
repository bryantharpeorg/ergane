---
state: landed
depends_on_landed:
- 198-refinement-reconciles-instructions-tests-and-shared-ownership
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Actual builder and scorer readiness

## Outcome and scope

This implementation spec delivers **actual builder and scorer readiness** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 195). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 4 - The builder checks its actual execution environment (Priority: P1)

As an operator, I get early diagnosis from both dispatch paths and a final guard
on the worker that will run the builder.

**Independent Test**: Direct-build, roadmap, actual builder activity and workflow
caller fixtures replace external effects with fakes. Simulate distinct hosts,
configuration drift, redelivery and teardown.

**Acceptance Scenarios**:

1. **Given** either dispatch path, **When** a new receipt-policy execution starts,
   **Then** both freeze the same requirements and retain existing preflight,
   including 198's refinement checks; preliminary evidence cannot waive the
   final worker check.
2. **Given** a good preliminary receipt followed by changed worker, executable,
   configuration or owner state, **When** the actual builder reaches its adapter
   boundary, **Then** it checks that host against the frozen requirements, records
   the outcome and refuses a known mismatch before the adapter starts.
3. **Given** readiness refusal after key/owner admission, **When** the workflow
   handles it, **Then** existing teardown/fence duties finish, useful work survives,
   and no builder success, ordinary failed attempt, recovery charge or duplicate
   retry loop is invented; tests exercise the actual exception path.
4. **Given** legacy payloads and new executions with duplicate delivery,
   **When** histories replay or workers restart, **Then** old command sequences
   retain their policy, new executions keep their snapshot, and delivery-specific
   receipts cannot bypass existing execution fences.

### User Story 5 - Scoring checks its own contract and reports unavailability honestly (Priority: P1)

As an operator, I see scorer readiness separately from an actual verdict and can
trace it to the exact candidate and frozen independent reviewer.

**Independent Test**: Actual scorer callers and journal fixtures use fake gateway
and subscription providers, cancellation and replay controls.

**Acceptance Scenarios**:

1. **Given** a frozen scoring job, candidate, criteria and route, **When** either
   backend is about to execute, **Then** readiness binds that exact invocation,
   delivery, candidate and actual host before the provider call; a builder or
   CLI receipt is insufficient.
2. **Given** scorer refusal or unavailable required capability, **When** the real
   caller handles it under the new policy, **Then** it records unavailable review
   without claiming approval or changing route; 194's pending-review contract
   consumes the distinct result without a rebuild solely for that outage.
3. **Given** cancellation, redelivery or a retained subscription-owner fence,
   **When** readiness or cleanup fails, **Then** existing ownership rules prevent
   overlapping scorers, outcomes/usage stay attributable, and legacy histories
   preserve their original behavior.

### User Story 6 - Receipt readback preserves exact provenance without mutation (Priority: P1)

As an operator, I can inspect scorer-readiness evidence without creating state
or confusing receipts that reuse local identifiers across targets.

**Independent Test**: Archive-service and CLI fixtures use temporary stores,
colliding target-local identifiers, missing tables and malformed receipts; no
external provider or live operator store is touched.

**Acceptance Scenarios**:

1. **Given** receipts with colliding local ids across targets, **When** operator
   text/JSON reads retrieve them through the existing evidence path, **Then**
   target, role, delivery and policy differences remain visible, absent receipts
   remain unavailable and reads do not mutate stores.

### User Story 7 - Builder receipts bind the real Temporal activity execution (Priority: P1)

As an operator, I can trust a builder-readiness receipt to name the exact
Temporal workflow execution that reached the actual adapter boundary.

**Independent Test**: Activity-boundary fixtures use Temporal Python SDK 1.31's
concrete `activity.Info` field contract, not a permissive stand-in. Satisfied,
missing-provenance, mismatch and redelivery cases replace external effects with
fakes and prove the adapter count, receipt identity and teardown behavior.

**Acceptance Scenarios**:

1. **Given** a real Temporal activity info shape with `workflow_run_id` and no
   `run_id` alias, **When** a builder with frozen requirements reaches the
   readiness boundary, **Then** its receipt records the exact workflow id,
   workflow run id, node/activity id and delivery id, and a satisfied check
   reaches the selected adapter exactly once.
2. **Given** an actual activity cannot supply its workflow run id, **When**
   readiness builds execution provenance, **Then** it refuses before the adapter
   instead of substituting an unrelated agent session id; the explicit
   non-activity unit-test seam retains its deterministic fallback.
3. **Given** readiness mismatch, cancellation or redelivery, **When** the
   corrected identity path runs, **Then** existing teardown, attribution,
   no-retry and delivery-specific receipt behavior remains unchanged.
4. **Given** a regression test for the activity boundary, **When** production
   reads a nonexistent `run_id` alias or a fixture invents one, **Then** the test
   fails before it can claim that valid builder readiness reaches the adapter.

### User Story 8 - Builder tool identities cross the JSON boundary without losing provenance (Priority: P1)

As an operator, I can trust the executing worker to serialize the actual tool
identity it observed without losing provenance or combining multiple filesystem
observations.

**Independent Test**: Use a real temporary executable and the installed `codex`
executable, the concrete local identity return type, an observation counter,
disappearance/change controls, and the actual `run_agent_attempt` boundary with
external effects replaced by fakes.

**Acceptance Scenarios**:

1. **Given** a required executable whose resolved identity contains a concrete
   `pathlib.Path`, **When** the executing worker observes it, **Then** the worker
   produces one deterministic JSON-safe identity containing exactly tool name,
   resolved path string, size, and modification time; the path never reaches the
   encoder as an object and no broad fallback stringifies unknown types.
2. **Given** a required tool that is present, absent, replaced, or disappears
   during observation, **When** one delivery checks readiness, **Then** each tool
   is probed exactly once and that single result determines both inclusion and
   value; absence remains the existing explicit readiness mismatch rather than
   an exception or mixed observation.
3. **Given** non-null builder requirements and the real local identity shape,
   **When** the actual activity boundary runs on a satisfied worker, **Then** it
   persists a valid receipt and reaches the selected adapter exactly once; a
   mutation that restores raw `Path` serialization makes this regression fail
   before any success can be claimed.
4. **Given** configuration/owner mismatch, cancellation, redelivery, or legacy
   payloads, **When** the corrected observation boundary runs, **Then** all
   landed US4/US7 refusal, cleanup, execution-identity, attribution, and
   no-retry behavior remains unchanged.

### User Story 9 - A versioned builder records a scalar deployment identity (Priority: P1)

As an operator, I can launch a builder on the actual versioned worker and trust
its readiness receipt to name the exact deployment without admitting an object
that the receipt schema cannot encode.

**Independent Test**: Use the real `WorkerDeploymentVersion` return type and a
versioned worker boot, then exercise the actual `run_agent_attempt` boundary
with non-null requirements, a concrete executable observation and fake external
effects. Include a negative mutation that passes the raw typed object through
the receipt.

**Acceptance Scenarios**:

1. **Given** an actual versioned worker boot carrying a
   `WorkerDeploymentVersion`, **When** builder readiness constructs its
   execution receipt, **Then** it records the exact canonical deployment and
   build identity as a scalar string, validates the receipt, and reaches the
   selected adapter once on a satisfied worker.
2. **Given** an unversioned worker, malformed deployment identity or
   unsupported object, **When** builder readiness observes it, **Then**
   unavailability or invalidity is explicit and the adapter is refused; no
   generic stringification, schema relaxation or false satisfied check occurs.
3. **Given** non-null frozen requirements and a real executable observation,
   **When** `run_agent_attempt` uses a versioned boot and the actual receipt
   validator, **Then** it persists a valid delivery-specific receipt before
   reaching a fake adapter exactly once; restoring the raw typed object makes
   this regression fail before success can be claimed.
4. **Given** landed US4/US7/US8 behavior, **When** the corrected versioned
   worker path handles a host mismatch, cancellation, redelivery or legacy
   payload, **Then** the existing tool identity, execution provenance,
   ownership, teardown, attribution and no-retry boundaries remain intact.

## Functional Requirements

- **FR-007**: Both dispatch paths MUST preserve existing checks and freeze the same requirements.
- **FR-008**: The actual builder MUST refuse known mismatch before execution, preserving cleanup, attribution and legacy replay.
- **FR-009**: The scorer MUST bind candidate/role/route and distinguish readiness unavailability from independent approval.
- **FR-010**: Receipt reads MUST expose target/delivery provenance without mutating stores or treating cached evidence as authority.
- **FR-011**: An actual builder-readiness receipt MUST bind the Temporal activity's exact workflow execution identity through the SDK's supported field contract; unavailable execution provenance MUST refuse before the adapter and MUST NOT be replaced by an unrelated session identifier.
- **FR-012**: The actual builder MUST capture each required executable identity exactly once per delivery and project it through an explicit, versioned, JSON-safe primitive representation that preserves name, resolved path, size, and modification time. A concrete filesystem `Path` or any unsupported value MUST NOT reach a generic encoder fallback, and existing missing-tool refusal semantics MUST remain intact.
- **FR-013**: The versioned worker MUST project its concrete deployment version to the exact canonical scalar identity before placing it in a builder-readiness receipt. The receipt MUST retain the actual deployment/build provenance, refuse unavailable or unsupported values before adapter launch, and preserve the existing receipt schema and all landed builder boundaries.

## Work Graph

```yaml
US4:
  depends_on: []
  implements:
  - FR-007
  - FR-008
US7:
  depends_on: []
  depends_on_merged:
  - US4
  implements:
  - FR-011
US8:
  depends_on: []
  depends_on_merged:
  - US7
  implements:
  - FR-012
US9:
  depends_on: []
  depends_on_merged:
  - US8
  implements:
  - FR-013
US5:
  depends_on: []
  depends_on_merged:
  - US9
  implements:
  - FR-009
US6:
  depends_on: []
  depends_on_merged:
  - US5
  implements:
  - FR-010
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
