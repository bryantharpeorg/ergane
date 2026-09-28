---
state: landed
# Attested landed 2026-09-28: US1 6fa5a11aa552e7bc03d9f2e063488ea1a213d1e1 (#704).
depends_on_landed:
- 218-ci-evidence-measures-complete-delivery
- 219-validator-optimization-preserves-fresh-evidence
---

# Delivery accounting preserves timing and complete cohort cost

## Authority and scope

The Operator approved this one-story correction on 2026-09-25, increasing the
selected 0.7 scope from 37 to 38 stories. Historical 218 story identities,
attestations and evidence remain immutable. This story repairs its current
delivery importer; it does not reopen or relabel accepted historical work.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and this plan as one brief. Dispatch follows accepted and attested 219; accepted
224 is required before 221 consumes affected timing or cost evidence.

## User Scenarios & Testing

### User Story 1 - A delivery comparison includes its real endpoints and every recurring job (Priority: P1)

As an Operator, I can evaluate delivery speed and cost without invented return
times, shortened proxies or omitted completed push work.

**Independent Test**: Exercise the actual importer and shipped CLI on frozen
literal timelines and job exports, comparing results with independent arithmetic
and deliberately missing, mismatched, contradictory or duplicated evidence.

**Exclusions**: No online collector, accepted-evidence edit, pilot execution,
workflow activation, new dependency, service, routing or release action.

**Acceptance Scenarios**:

1. **Given** a correlated authoritative implementation-return event or its explicit absence, verification start and GitHub merged_at, **When** the importer and CLI evaluate the literal timeline, **Then** real return-to-merge uses that return, missing return remains unknown, the verification-start proxy ends at merged_at, distinct PR and recognition intervals remain intact, and malformed or contradictory endpoints refuse instead of inventing data.
2. **Given** declared recurring PR, merge-group and resulting push job attempts including retries and unsuccessful work, **When** complete cohort cost is evaluated, **Then** each attributable job attempt is charged exactly once, completed push work cannot disappear, shared-group attribution remains correct and one-time qualification cost stays separate.
3. **Given** missing job, page, attempt, revision, completed-push or cutoff evidence, zero merged PRs or unknown baseline cost, **When** comparison readiness is evaluated, **Then** appropriate evidence remains incomplete with named gaps and unavailable comparisons, undefined ratios cannot become usable zeros, exact duplicates remain idempotent and contradictions refuse.
4. **Given** the known 09:55 return, 10:00 verification start, 12:00 merge and 9-plus-10 runner-minute controls, **When** committed regressions run through both real entry points and preserved existing cases, **Then** they independently prove 125-minute real delivery, 120-minute proxy and 19-minute recurring cost, preserve input bytes, report shape, CLI and units, and retain overlap, retry, shared-group, qualification and zero-merge controls.

## Functional Requirements

- **FR-001**: The importer MUST correlate authoritative return evidence with the declared repository, PR and source identity; absent return MUST remain unknown and MUST NOT be inferred from verification finish, commit time or another attempt.
- **FR-002**: The verification-start proxy MUST end at GitHub merged_at; distinct PR-to-merge and factory-recognition intervals MUST remain explicit and contradictory or invalid endpoints MUST refuse.
- **FR-003**: Recurring cohort cost MUST include every declared attributable PR, merge-group and resulting push job attempt exactly once, including unsuccessful work, while preserving shared attribution and separate one-time qualification cost.
- **FR-004**: Missing or incomplete evidence MUST prevent usable comparisons with named reasons; zero merges and unknown or zero baseline cost MUST NOT manufacture a finite valid ratio.
- **FR-005**: Committed importer and actual CLI controls MUST use independent literal expectations, preserve input immutability and existing interfaces, and correct only the demonstrated wrong existing assertions without removing unrelated coverage.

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

## Post-return qualification

Factory acceptance uses committed deterministic controls and the declared gate
and judge. The Operator separately proves exact-head CI, native merge-group CI,
landed content and post-landing accounting controls before attesting this story
and allowing 221 to use the corrected measurements. PASS grants no pilot,
activation, release identity, promotion, tagging or publication permission.
