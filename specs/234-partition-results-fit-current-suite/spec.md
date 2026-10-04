---
state: landed
depends_on_landed:
- 220-hosted-partitions-prove-complete-execution
---

# Partition evidence fits the current suite without losing proof

## Approved scope

Approved Stage B corrective scope against accepted source
`48d181824d97ce8e77a4bf41014f3645adea79cf`. The Stage A full four-worker run
collected every one of 8,300 test identities exactly once. Three result
documents measured 2,354,293, 1,336,238 and 1,569,484 bytes and exceeded the
worker publisher's 1,048,576-byte limit. Two affected workers had complete
passing sealed records. The existing consumer admits individual JSON inputs
up to 64 MiB and retains its separate aggregate input bound.

This correction proposes an explicit 8 MiB worker-result publication bound.
It preserves the existing schema and every recorded identity, outcome,
duration and hash. It does not change the 96 KiB judged-story output limit.
No activation, selector, cadence, model, service or deadline change belongs
to this story. Spec 233 is the separately approved next correction; live activation remains held.

## User Scenarios & Testing

### User Story 1 - Publish and verify complete evidence at present suite scale (Priority: P1)

As an Operator, I receive independently verifiable worker results when a
passing partition's complete evidence exceeds 1 MiB and remains within its
declared finite publication budget.

**Independent Test**: Execute the actual serial recorder and partition worker
against a generated disposable pytest suite, then validate the published
result through the actual aggregate consumer. Exercise failed, interrupted,
foreign, incomplete, oversized and replacement cases from real records.

**Acceptance Scenarios**:

1. **Given** a freshly collected disposable suite and its complete serial reference, **When** the actual worker produces a passing result larger than 2,354,293 bytes but at most 8 MiB, **Then** it publishes the complete document and the actual consumer verifies its assignment, raw phases, outcomes, duration units and source identities without truncation or omissions.
2. **Given** a valid published result and a matching independently declared consumer context, **When** the complete payload is read back and its evidence is checked, **Then** the existing result schema, exact source-versus-checkout bindings, assignment and collection, per-phase outcomes and durations, seals and raw artifact digests agree, and a changed identity or missing test is refused.
3. **Given** the explicit 8 MiB publication bound and existing parser and total-input bounds, **When** payloads at the publication boundary and one byte beyond it reach the publisher, **Then** the permitted payload is preserved byte for byte, the oversized payload is refused without publishing a result, and malformed or consumer-oversized input remains refused.
4. **Given** real failed and interrupted recordings whose complete result documents exceed the former 1 MiB limit, **When** the worker processes them inside the new bound, **Then** their failure or incomplete status and original raw evidence remain attributable, no complete seal is manufactured, and the aggregate cannot accept them as passing work.
5. **Given** a result already published at the target path, **When** publication repeats with identical or different bytes, **Then** identical replay remains idempotent, a different result cannot replace it, and an oversized or failed publication leaves no partial output accepted as a result.
6. **Given** the correction and compact committed execution evidence, **When** unchanged complete gates, independent judgment and protected source and speculative-merge verification execute, **Then** every required check and prior negative contract remains enforced, with no claim of live activation, pilot performance or restored story-delivery time.

## Functional Requirements

- **FR-001**: The worker MUST publish complete valid result payloads up to an explicit 8 MiB bound, including the observed current-suite scale.
- **FR-002**: Publication and consumption MUST preserve all existing evidence fields and independent checks without a wire-schema change.
- **FR-003**: Finite publication, parser and aggregate-input bounds MUST remain enforced and compatible.
- **FR-004**: Failed and incomplete evidence MUST remain failed or incomplete after publication.
- **FR-005**: Atomic, idempotent publication and different-content refusal MUST remain intact.
- **FR-006**: Complete gates, judgment, protected delivery and compact diff-provable evidence MUST remain required.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
  - FR-004
  - FR-005
  - FR-006
```
