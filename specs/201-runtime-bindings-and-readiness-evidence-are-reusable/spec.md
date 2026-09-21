---
state: landed
---

# Runtime and readiness foundations

## Outcome and scope

This implementation spec delivers **runtime and readiness foundations** within the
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

### User Story 1 - Inspection reports the bindings a host actually uses (Priority: P1)

As an operator, I inspect absolute runtime/store paths with their sources without
inspection creating a directory, database or migration.

**Independent Test**: Temporary repositories with differing working directories,
modern/legacy names and explicit overrides exercise the projection and existing
resolver callers. Compare filesystem snapshots before and after reads.

**Acceptance Scenarios**:

1. **Given** current or legacy overrides and differing host working directories,
   **When** bindings are projected, **Then** absolute paths record their actual
   host and precedence/source; a remote path is never resolved against the CLI's
   directory.
2. **Given** neither runtime directory exists, legacy-only data or both names,
   **When** inspection runs, **Then** it reports the existing selection rule and
   missing/competing locations without creating, opening writable, moving or
   deleting data; the existing creating resolver retains its behavior. When an
   explicit `ERGANE_ROOT` selects an absent path while both default directory
   names exist, the explicit path/source still wins and its unavailable reason
   names that missing selection rather than claiming either default won.
3. **Given** independent ledger, verification, packet and launch-journal overrides,
   **When** projection is compared with actual reader/writer resolvers, **Then**
   every binding agrees with its caller, distinct stores stay distinct and
   unavailable observations carry reasons; include the active CLI verification
   binding and before/after filesystem evidence.

### User Story 2 - Each receipt has precise identity and durable provenance (Priority: P1)

As an operator, I distinguish preliminary observations from an execution check
and retrieve each beside its existing launch identity.

**Independent Test**: Receipt and temporary launch-journal fixtures cover colliding
local ids across targets, duplicate recording, conflict, redaction and old stores.

**Acceptance Scenarios**:

1. **Given** preliminary or actual-execution observations, **When** a receipt is
   serialized, **Then** schema, scope, host/boot identity, known target/revision,
   role/route, policy sources and check outcomes are explicit; unavailable fields
   cannot appear as agreement or approval.
2. **Given** an existing launch invocation with multiple deliveries, **When**
   execution receipts are recorded, **Then** immutable records bind target,
   invocation, delivery and role to that launch; identical recording is idempotent,
   conflicting reuse refuses and deliveries never overwrite one another.
3. **Given** an old journal or secret-bearing failed probe, **When** receipts are
   stored/read, **Then** old rows remain unchanged, absence stays unavailable and
   bounded output excludes credentials, authentication content, raw prompts and
   secret-bearing command arguments.
4. **Given** resolved policy values and a refinement diff estimate, **When** a
   receipt is rendered, **Then** values and sources remain distinct from estimates;
   the common uncertainty setting supplied by 193 is represented without another
   adapter default or a change to its policy.

### User Story 4 - Receipt readback enforces the closed receipt contract (Priority: P1)

As an operator, I can trust that a receipt read from JSON or the launch journal
was validated as strictly as one written through the canonical serializer.

**Independent Test**: Start from one canonical version-1 receipt, mutate its
top-level and nested mappings, and exercise direct dictionary/JSON decode plus
the existing duplicate-record and store-read paths. The valid receipt must round
trip exactly; every malformed or widened payload must fail closed without
rewriting the journal.

**Acceptance Scenarios**:

1. **Given** a version-1 receipt payload with an unknown top-level or nested key,
   an unsupported scope/status/role, a missing required field, a wrong field
   type or duplicate check identity, **When** any public deserialization path
   reads it, **Then** a typed receipt-validation failure is returned before a
   `Receipt` can escape; ignored extension fields cannot widen the closed schema.
2. **Given** the exact canonical payload emitted for a valid receipt, **When** it
   is decoded directly, decoded from JSON, returned from the idempotent duplicate
   record path or loaded by the read-only receipt-store path, **Then** the same
   complete validation runs and the receipt round trips byte-for-byte under the
   canonical serializer.
3. **Given** an externally inserted journal payload containing secret-bearing or
   oversized bounded text, inconsistent unavailable values, or an otherwise
   invalid nested record, **When** readback encounters it, **Then** it refuses
   deterministically with bounded typed evidence and does not repair, replace,
   delete or partially return the stored row.

### User Story 3 - Static readiness is reused without becoming stale authority (Priority: P1)

As an operator, I declare extra executable requirements in the common manifest
and receive inexpensive role-specific results without a provider probe.

**Independent Test**: Temporary manifests, fake executable metadata and controlled
clocks exercise the real parser/checker. Deny network, model and arbitrary command
execution; count cache reuse and invalidations.

**Acceptance Scenarios**:

1. **Given** a manifest with or without optional readiness requirements, **When**
   it is parsed, **Then** executable names and cache duration resolve once;
   malformed names, unknown fields and invalid bounds refuse, while omitted
   requirements preserve existing manifests.
2. **Given** a missing declared browser/tool, known unsupported runner/role/model
   combination or unqualified account, **When** checks run, **Then** missing and
   unsupported remain distinct from unavailable qualification; no installation,
   login, credential mutation, model call or paid canary occurs.
3. **Given** cached static evidence, **When** executable identity, configuration,
   standards, boot identity, credential-owner generation or expiry changes,
   **Then** affected evidence is invalidated; unchanged evidence is reused only
   within its bound and dynamic owner/admission state is always rechecked.
4. **Given** differently deployed workers or an empty floor, **When** preliminary
   evidence is requested, **Then** it covers only the observed host and missing
   worker evidence stays unavailable without a sacrificial epic or invented boot
   revision; prove this through the real collector.

## Functional Requirements

- **FR-001**: Inspection MUST project actual absolute bindings without creating or migrating data.
- **FR-002**: Shared path selection MUST preserve existing precedence and actual caller agreement.
- **FR-003**: Receipts MUST distinguish schema, scope, identity, provenance, outcomes and unavailable evidence.
- **FR-004**: Execution receipts MUST append idempotently to existing launch evidence without rewriting history or leaking secrets.
- **FR-005**: Readiness requirements MUST resolve from the common active manifest with strict validation and compatible omission.
- **FR-006**: Static caching MUST expire/invalidate by relevant identity; dynamic ownership MUST be rechecked without a provider probe.
- **FR-007**: Receipt deserialization and every journal readback MUST apply the
  same closed-schema and semantic validation as construction/serialization,
  refusing unknown or invalid fields before returning a receipt.
- **FR-008**: Corrective readback MUST preserve canonical version-1 round trips
  and idempotent reads while surfacing malformed stored data as a bounded typed
  failure without rewriting history.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  implements:
  - FR-003
  - FR-004
US4:
  depends_on: []
  depends_on_merged:
  - US2
  implements:
  - FR-007
  - FR-008
US3:
  depends_on: []
  depends_on_merged:
  - US4
  implements:
  - FR-005
  - FR-006
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.
