---
state: landed
# Attested landed 2026-09-25: US1 5f1eb33dcca72c5c2cb147fda0284d5384576ff9 (#671).
depends_on_landed:
- 198-refinement-reconciles-instructions-tests-and-shared-ownership
---

# A delta preflight preserves complete refinement coverage

## Authority and recovery boundary

This one-story corrective spec is the exact 36-to-37 selected-story expansion
approved on 2026-09-24. It repairs the deterministic refusal encountered while
recovering 219-US2. It does not authorize 220-222, a hosted shadow, protected
pilot, release identity, promotion, tag, publication, shared-service change or
route change.

The accepted failure is not a reason to bypass preflight: a full US1+US2 graph
passes refinement coverage, while the generated US2-only delta is refused
because the complete refinement record also names landed US1. The correction
must make the compiled remainder prove what was subtracted, not weaken the
record or repeat landed work.

## User Scenarios & Testing

### User Story 1 - A reconciled remainder carries every declared story to dispatch (Priority: P1)

As an Operator, I can dispatch an honestly derived remainder while the factory
still refuses an unexplained omission or stale refinement record.

**Independent Test**: Derive and round-trip a two-story spec after US1 is
observed landed; run both direct-build and roadmap preflight with the complete
US1+US2 refinement record, then corrupt the record and the remainder provenance.

**Exclusions**: No removal of US1 from the authored record, hand-authored
remainder, external completion race, altered specs root, re-dispatch of landed
work, network-dependent proof or weakening of existing refinement checks.

**Acceptance Scenarios**:

1. **Given** US1 is observed landed and unchanged while US2 remains unlanded,
   **When** delta derivation is serialized, loaded and preflighted, **Then** only
   US2 is runnable, the artifact accounts for US1 with its landing revision,
   and the complete US1+US2 refinement record passes without making US1
   dispatchable.
2. **Given** a remainder omits a declared story without landed provenance,
   overlaps one story between runnable and satisfied sets, or names malformed
   satisfaction evidence, **When** the graph is loaded or validated, **Then**
   dispatch refuses before workflow creation or model invocation with the
   owning story and stable cause.
3. **Given** a refinement record is missing a runnable or satisfied story or
   adds a story accounted for by neither, **When** direct-build and roadmap
   preflight run, **Then** both refuse with the same coverage finding while
   retaining all existing structure, reference, contention and question checks.
4. **Given** an ordinary full graph produced before this additive schema or a
   legacy remainder without the new account, **When** it is loaded, **Then**
   the complete full graph remains dispatch-compatible and the unexplained
   remainder still refuses rather than guessing that omitted work landed.

## Functional Requirements

- **FR-001**: A compiled delta MUST durably carry the story key and exact landing
  revision for every unchanged landed story it subtracts, through JSON
  serialization, every supported loader and Temporal graph transport.
- **FR-002**: Workgraph validation MUST reject malformed satisfied-story
  provenance, a story present as both runnable and satisfied, and any shape that
  could make a satisfied story runnable.
- **FR-003**: Refinement coverage at dispatch MUST compare record keys with the
  union of runnable and provenance-backed satisfied stories; missing and extra
  keys remain refusals, and prompt assembly MUST still run only for runnable
  nodes.
- **FR-004**: Direct-build and roadmap preflight MUST apply the same correction
  before a workflow, key, worktree or model call. Ordinary full graphs without
  satisfied stories remain backward compatible; an old unexplained remainder
  does not gain an implicit success.
- **FR-005**: Delta provenance MUST be computed only from the existing landed
  baseline and current fingerprints. Operators and agents MUST NOT infer it
  from node absence, ambient history or a mutable refinement record.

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
```

## Post-return recovery hold

After this story lands, the Operator proves an empty floor, refreshes only to
the exact accepted buildout, and freshly rederives 219. Dispatch remains refused
unless US1 is satisfied and only US2 is runnable. Specs 220-222 remain held.
