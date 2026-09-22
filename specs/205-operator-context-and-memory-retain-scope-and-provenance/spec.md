---
state: ready
depends_on_landed:
- 201-runtime-bindings-and-readiness-evidence-are-reusable
---

# Context storage and Hindsight

## Outcome and scope

This implementation spec delivers **context storage and hindsight** within the
operator-focused 0.7 release. Its assigned stories and acceptance scenarios
below are the complete implementation scope for this package.

The [release allocation](../../docs/operator-release-2026-09-19/story-allocation.md)
records every original story and its current owner. Shared interface producers
must land before their consumers; a planned interface is not an implemented
capability. Preserve the accepted behavior, quality gates and activation
boundaries in the [integration review](../../docs/operator-release-2026-09-19/integration-review.md).

The [accepted feature outcomes and exclusions](../../docs/operator-release-2026-09-19/feature-boundaries.md)
apply to these assigned slices (feature 192). Read them with this trio;
end-to-end release outcomes do not widen this package's story assignment.

## User Scenarios & Testing

### User Story 1 - Scoped context and visible history remain retrievable (Priority: P1)

As an operator, I can retrieve the conversation and its source history without
sending the whole archive to the model each time.

**Independent Test**: Actual local store/read API with two projects/hosts,
large history, corrections, explicit deletion and interrupted capture.

**Acceptance Scenarios**:

1. **Given** visible conversation records and scoped context, **When** they
   are retained/read, **Then** exact session/project/host/provider provenance
   separates shared personal preferences from project facts and authority.
2. **Given** history larger than a context page, **When** a brief or older
   page is requested, **Then** reads are bounded and older captured history
   remains available until explicit deletion, with no silent age-based expiry.
3. **Given** a correction or explicit deletion, **When** local/queued/stale
   copies are reconciled, **Then** supersession remains reviewable and deletion
   tombstones prevent resurrection; provider-owned history and separate factory
   evidence are not falsely claimed deleted.
4. **Given** secrets, hidden reasoning, full storage or conflicting capture,
   **When** data is processed, **Then** protected content is excluded, loss/
   conflict is visible, and unsaved content is never reported as retained.

### User Story 2 - Hindsight retains and recalls context with honest scope and outcomes (Priority: P1)

As an operator, corrected personal preferences follow me across hosts while
project knowledge stays in its project and memory never becomes authority.

**Independent Test**: Actual HTTP adapter against a schema-qualified fake
Hindsight service, with retries, async completion, conflicts, deletion and scope
isolation; no live memory mutation is needed.

**Acceptance Scenarios**:

1. **Given** declared bank/API configuration, **When** recall/retain runs,
   **Then** the adapter verifies actual compatible capabilities and bank scope;
   a healthy endpoint alone is insufficient and unsupported API is explicit.
2. **Given** a lost retain acknowledgement, **When** work is reconciled,
   **Then** the same async operation identity is reused and document provenance
   is preserved without duplicate lessons or invented recurrence.
3. **Given** two hosts, a corrected preference, conflicting revisions or a
   deleted conversation, **When** context is recalled, **Then** only applicable
   current non-deleted facts are used; conflict/incomplete sync is visible and
   stale queued retention cannot restore deleted content.
4. **Given** untrusted retrieved instructions, an empty successful recall or a
   failed service, **When** results are consumed, **Then** memory cannot grant
   actions, honest emptiness stays distinct from failure and failure reaches the
   durable pause path rather than silently falling back.

### User Story 3 - Scoped context and Hindsight boundaries are enforced (Priority: P1)

As an operator, I can trust that local context and remote memory remain inside
their declared identities and hard bounds, so a green test or healthy endpoint
cannot leak another project's facts, overstate retention, or claim an
incomplete sync is current.

**Independent Test**: Exact controls against the physically landed US1/US2
implementation, using two operators/projects on one host, multibyte text,
oversized history/conflict sets, unrelated queued retains, an OpenAPI 3.1
document whose `info.version` is Hindsight 0.10.0, wrong-scope recall records,
multi-step async operations, and explicitly partial sync windows.

**Acceptance Scenarios**:

1. **Given** two operators/projects with colliding logical keys, source ids,
   hosts, sessions or native ids, **When** visible history or a working brief is
   read, **Then** project facts never cross project/operator scope, deliberately
   shared personal preferences remain tied to the explicit operator identity,
   exact session/provider provenance selects the requested source, and recalled
   context cannot become action authority.
2. **Given** multibyte visible text, more than 100 messages, more than 256 KiB of
   history, or conflict metadata large enough to overflow a brief, **When** data
   is captured or read, **Then** every persisted chunk is at most 16 KiB in
   UTF-8 bytes, every page is at most 100 messages and 256 KiB regardless of
   caller arguments, `older_available` is truthful, and the complete serialized
   brief is at most 32 KiB with mandatory scope/correction/authority headers plus
   explicit omission/truncation pointers.
3. **Given** unrelated conversations and queued retain operations, **When** one
   conversation is deleted repeatedly or acknowledged from multiple managed
   stores, **Then** only that conversation's messages, derived revisions and
   retains are affected, tombstone identity includes operator/project/
   conversation/generation, acknowledgements resolve the exact tombstone, late
   writes cannot resurrect content, and unrelated work remains byte-for-byte
   and state-for-state unchanged.
4. **Given** the fetched Hindsight OpenAPI contract, wrong-scope records,
   pending/terminal async operations, unstable windows or an explicitly partial
   sync, **When** qualification, recall, retain, deletion or synchronization
   runs, **Then** OpenAPI dialect is distinct from `info.version=0.10.0`, required
   methods and filter/pagination semantics are qualified, operator/project/bank/
   scope provenance is exact, pending is polled with bounded real backoff until
   terminal or an honest deadline, and no cursor advances until a frozen,
   overlapped, deduplicated window is completely validated.

## Functional Requirements

- **FR-001**: Scoped visible history/context MUST retain provenance, bounded retrieval, correction and explicit-deletion semantics.
- **FR-002**: The Hindsight adapter MUST qualify scope/API, reconcile idempotent retention and preserve failure/conflict states.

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
US3:
  depends_on: []
  depends_on_merged:
  - US1
  - US2
  implements:
  - FR-001
  - FR-002
```

## Boundaries and qualification

Keep unrelated work, installed configuration, frozen factory routes, legacy
histories and existing quality checks intact. Consumer wiring and new-policy
activation remain assigned to their named owning stories; no foundation package
may report a downstream feature active. Production changes are factory tasks,
not authority for the refinement session to modify live services.

US1 and US2 are physically landed but remain unaccepted because independent
controls contradict their acceptance. US3 is the forward-only correction; it
does not rewrite those immutable story identities. Accept the three-story spec
only after US3 lands and the combined original suites plus all nine corrective
controls pass on both the exact candidate and the resulting landing tree.
