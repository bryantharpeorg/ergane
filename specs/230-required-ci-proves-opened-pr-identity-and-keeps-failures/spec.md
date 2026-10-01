---
state: landed
depends_on_landed:
- 220-hosted-partitions-prove-complete-execution
- 227-hosted-shadow-execution-preserves-job-identity
- 229-planning-only-changes-run-planning-checks
---

# Required CI proves opened PR identity and keeps failure evidence

## Approved scope and authority

The user approved one new corrective story, 230-US1, and its validated
private-source admission exception on 2026-09-30. It is not implemented or
accepted. Landed 229-US1 and every earlier story retain their identities and
criteria. Approval is recorded at
`/home/admin/ergane-ops/0.7/230-correction-approval-20260930.json`. The correction addresses 229's remaining
opened-PR qualification boundary and the reproduced loss of fallback failure
output. It does not establish the cause of PR731's hosted pytest failure.

## User Scenarios & Testing

### User Story 1 - An exact opened PR can use planning checks and a failed fallback stays diagnosable (Priority: P1)

As an Operator, I can prove which checkout required CI tested even when the
PR event omits its merge SHA, and I can read the failing test when CI falls back
to the complete suite.

**Independent Test**: Run the actual committed workflow route against disposable
Git histories with distinct PR source and synthetic merge commits, missing and
null PR merge metadata, and an independently supplied exact checkout identity.
Use an explicitly bounded real pytest failure seed to prove child output and
exit-code propagation. Inspect the actual workflow's immutable artifact step
and independently mutate identity, exit and upload bindings. Hosted evidence
is collected separately after exact protected delivery.

**Exclusions**: No ordinary-code routing, broad path exception, marker or gate
reduction, required-context/ruleset change, shadow activation, pilot, model,
credential, service, release or publication action. No assertion that PR731's
hidden failure was unrelated, transient or reproduced.

**Acceptance Scenarios**:

1. **Given** exact available base and source commits, a clean tested checkout that is their synthetic two-parent merge, and a locked workflow-supplied exact checkout SHA, **When** the real opened-PR route receives absent or null merge metadata and an allowed planning-only diff, **Then** it proves the checkout, tree, ordered base/source parents and complete diff, runs supported planning checks without unfiltered pytest, and records the source and tested identities separately.
2. **Given** a non-null event merge SHA or missing, stale, malformed, contradictory or unavailable checkout evidence, wrong parents, source substituted for merge, or dirty/untracked input, **When** the actual identity boundary executes, **Then** contradictions cannot authorize planning checks, uncertain proof retains the unchanged full-suite fallback and reason, and merge-group/push equal source/tested domains retain their existing behavior.
3. **Given** a genuine failing pytest child in the fallback path, **When** a bounded control exercises the real child-process seam, **Then** the failing node and assertion reach the parent process streams, the exact nonzero child status remains the required-check status, and the router records the route, reason, actual command and available identities without dumping environment values or raw event payloads.
4. **Given** successful planning checks, refused planning content or a failed fallback, **When** required CI finishes its route, **Then** an always-run pinned upload step preserves its machine-readable route report under a run/attempt/job-specific name with seven-day retention, and upload errors or missing evidence cannot turn a failed test into success.
5. **Given** the actual required workflow and independently mutated route, checkout-input, integrity, upload or failure-handling bindings, **When** preserved 185/229 controls and new controls execute, **Then** they enforce required test identity, locked setup, full history, triggers, permissions, the 60-minute job deadline, conservative fallback, every original negative protection and dormant shadow jobs; only the explicitly declared checkout and evidence steps change.
6. **Given** the exact approved private trio and the bounded returned implementation, **When** its independently replayed controls, output preflight, unchanged full factory gate, judge, required head/native checks and protected-content reconciliation run, **Then** the implementation carries an exact copy of the approved trio, the matching complete-corpus count snapshot and compact evidence, all existing story criteria remain unchanged, and actual hosted route qualification is distinguished from local fixtures and from 221's later pilot thresholds.

## Functional Requirements

- **FR-001**: The required workflow MUST supply the actual checkout step's exact commit through a declared router input; absent/null PR merge metadata may authorize planning checks only after exact available commit, clean checkout/tree, distinct source/tested and ordered two-parent base/source proof.
- **FR-002**: A present event merge SHA MUST agree with that checkout input and actual Git HEAD. Missing or contradictory proof MUST retain the full fallback; source-head substitution, guessed refs and uncertain identities MUST NOT become planning exceptions.
- **FR-003**: Existing planning allowlists, supported content reconciliation, complete old/new changed paths and conservative mixed/code/test/configuration/unknown behavior MUST remain intact, as must merge-group and protected-push identity contracts.
- **FR-004**: The fallback MUST retain literal unfiltered `uv run pytest -q`, propagate child stdout/stderr through normal process streams and preserve the child return code. Evidence must not dump environment values, credential inputs or raw event payloads.
- **FR-005**: Required CI MUST preserve the router's machine-readable report for successful and failed routes with a pinned always-run upload, exact run/attempt/job naming and seven-day retention, without skipped-route or failure-masking success.
- **FR-006**: Existing 185 and 229 policy controls MUST retain every negative protection while checking the explicitly amended command and upload structure; independently expected new controls MUST execute real Git, CLI and bounded pytest boundaries rather than infer success from route booleans.
- **FR-007**: Implementation MUST copy this approved trio byte-for-byte into the target as the new 230 identity, align only the existing profiler test corpus-count snapshot with the resulting complete corpus while preserving every assertion, and commit compact control evidence. Exact factory/head/native/protected verification and later hosted qualification MUST remain distinct.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
```

## Approved admission and ordering

PR731 is protected-landed at `0e773d12c7a1864495d16397e1ee8ee98b2145ae`.
The protected selection is 15 specs/43 stories, with 35 accepted. Approved
230 would make the reconciled union 16 specs/44 stories; acceptance remains
35 until this implementation is verified and protected-landed. The approved
order is accepted 227/229, then 230, then approved 228, then 221/222.

The approved private-source start was refused before an implementer attempt:
the normal revision guard requires these exact spec bytes in the accepted
base. Existing ordinary planning-PR authority admits this same refined trio
first; a fresh normal factory dispatch then uses that exact protected source
after empty-floor and supported worker-readiness proof. The implementation
preserves and verifies the exact approved trio, with compact evidence. After
its protected implementation landing the sole Operator reconciles release
selection/DAG before dispatching 228. PR731's prior hidden failure remains
unattributed. Planning admission and dispatch create no acceptance credit.
