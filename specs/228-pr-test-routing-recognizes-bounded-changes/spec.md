---
state: landed
depends_on_landed:
- 219-validator-optimization-preserves-fresh-evidence
- 229-planning-only-changes-run-planning-checks
- 227-hosted-shadow-execution-preserves-job-identity
- 230-required-ci-proves-opened-pr-identity-and-keeps-failures
---

# Ordinary PR changes select their required test coverage

## Release selection and authority

On September 29 the user selected the routing-only correction for 0.7 and
requested this spec. This is one new story; accepted 219 stories remain
immutable. It supplies the reviewed routing policy to 221 before activation
and its real performance pilot. The larger factory-gate and implementer-handoff
redesign is excluded. Planning selection is not readiness, implementation,
dispatch, hosted activation or release authority.

## User Scenarios & Testing

### User Story 1 - Ordinary PR changes select required coverage without unnecessary full-suite fallback (Priority: P1)

As an Operator, I can route reviewed source and test changes to routine or
targeted admission while ambiguous or shared governing inputs still require
complete coverage.

**Independent Test**: Exercise the actual selector CLI on disposable Git
histories for pull-request and native merge-group events, compare results to
independently declared path-set expectations, reconcile selected and deselected
test identities against the existing inventory, and retain compact before/after
selection evidence for representative complete patches.

**Exclusions**: No local gate, implementer prompt, test-marker/family, assertion,
skip/xfail, workflow, ruleset, worker count, deadline, dependency, publication or
actual pilot change. No dependency-analysis engine, cached test verdict or new
timing service. One routing story does not guarantee a 15-minute median.

**Acceptance Scenarios**:

1. **Given** the bounded source/test routing table in the plan and exact candidate identities, **When** committed controls invoke the real selector for both event types on source-plus-test-plus-documentation patches, **Then** reviewed routine patches select every routine/live node without unrelated extended families, shared-model exceptions retain validator qualification, existing validator/image changes retain their families, and a story evidence file under specs still adds the existing validator family without forcing unrelated image/profiler work.
2. **Given** mixed changes, governing inputs, unknown paths, additions, deletions or renames across routing classes, **When** committed Git-history controls evaluate the complete change set, **Then** required families are the union across every affected old and new path, governing or unknown input selects all extended work, routine matches cannot override stricter matches, and a newly added direct test module remains routine and is executed rather than omitted.
3. **Given** the existing independently collected complete, routine, extended and live inventories, **When** committed envelope controls apply each corrected selection, **Then** selected identities and permitted deselections are exact complementary sets, every routine identity remains selected, all six extended-family definitions and their markers/controls remain unchanged, and missing, duplicate, foreign or falsely deselected identities are rejected by the existing inventory/verification contract.
4. **Given** missing or ambiguous base/head, stale policy, wrong checkout, dirty/untracked source or malformed event evidence, **When** committed refusal controls exercise the actual selector, **Then** all extended work remains required with attributable reasons, candidate/event/policy bindings and the fixed boolean/JSON contract remain intact, and no fast-path result authorizes activation or substitutes for complete release regression.
5. **Given** the committed representative patch matrix and its predecessor policy, **When** the compact implementation evidence records actual selector outputs and relevant controls, **Then** before/after family selections are reproducible and independently reconciled, required negative controls and the declared handoff gate are recorded, available timing observations name their real source and boundary, unavailable timing remains unknown, and neither selection counts nor estimates claim the later 221 landing thresholds passed.

## Functional Requirements

- **FR-001**: The implementation MUST extend the existing selector/policy only for the bounded routing table in the plan; routine admission remains unconditional and every unclassified deterministic test remains in the routine role.
- **FR-002**: The implementation MUST combine every affected old and new path conservatively, retain stricter overlapping routes and require all extended work for governing, unknown or ambiguous inputs.
- **FR-003**: The implementation MUST preserve every existing test, assertion, family, marker, expected skip, fresh-inventory and exact selected/complement identity contract; no sampling or blanket test deferral is permitted.
- **FR-004**: The implementation MUST preserve the selector's current external schema, event/candidate/policy binding and conservative identity failures, and MUST NOT change the local full gate, handoff obligations, hosted workflow, deadlines or worker envelope.
- **FR-005**: Committed controls and bounded evidence MUST exercise real CLI/Git/event boundaries and independent expected selections, including complete story patches and negative cases; full logs remain outside the judged patch.
- **FR-006**: The corrected policy MUST be consumed by 221 before its activation/pilot proof is frozen; 222 still requires complete exact-candidate regression, measured median PR-to-merge at most 900 seconds, delivery ratio at most 0.70, runner-minute ratio at most 1.20 and explicit retention authority.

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

## Post-return qualification

The Operator proves the returned patch, exact-head/native checks and actual
landing through the existing protected path. Before 221 dispatch or activation
preparation, reconcile the landed policy digest, inventories and real selector
interface. Before the pilot, measure actual selected hosted workloads and their
setup/collection/aggregation costs. A remaining slow lane needs measured
follow-up; this spec does not authorize wider routing or the excluded local
gate redesign. Hosted activation, pilot and release decisions retain their
existing boundaries.
