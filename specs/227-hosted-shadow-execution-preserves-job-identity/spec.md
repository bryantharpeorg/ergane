---
state: landed
depends_on_landed:
- 220-hosted-partitions-prove-complete-execution
- 229-planning-only-changes-run-planning-checks
---

# Hosted shadow execution preserves job identity

## Authority and scope

The Operator explicitly approved this one-story correction on 2026-09-28.
Protected planning landing and fresh dispatch precede implementation. Spec 227
adds one selected 0.7 story; landed 220-US1–US4, decisions and evidence remain
immutable. Accepted 227 is required before 221 uses hosted correctness evidence.
Read this trio and the shared CI contracts in
`docs/ci-q07-refinement-2026-09-22/contracts.md` together; actual landed APIs
govern over the contracts' older proposed command spellings.

## User Scenarios & Testing

### User Story 1 - The real hosted shadow commands produce attributable complete evidence (Priority: P1)

As an Operator, I can qualify the dormant hosted shadow path without shell
argument corruption, impossible shared-runner assumptions or a shortened serial
deadline, while retaining every existing landing protection.

**Independent Test**: Render and execute the committed workflow's serial,
collection, partition and aggregation commands against a disposable small suite
and frozen provider job metadata, with distinct space-containing runner names,
then introduce argument, identity, completeness and deadline regressions.

**Exclusions**: No live activation or pilot, ruleset/required-context change,
new dependency or credential/permission, local timeout change, suite selection
change, historical evidence rewrite, release action or refusal-ceiling increase.

**Acceptance Scenarios**:

1. **Given** distinct hosted runner names containing spaces and fixed run, attempt and checkout identities, **When** committed integration controls execute the actual rendered workflow commands on a disposable suite, **Then** serial recording, fresh collection, all assigned workers and aggregation complete successfully, names remain single literal arguments, only the declared pytest arguments reach pytest, and the raw evidence proves complete disjoint execution with serial outcome parity.
2. **Given** independently supplied current-attempt provider job metadata, **When** the workflow constructs expected worker identities and the aggregator checks recorded results and raw packets, **Then** each worker is bound to its own declared job and runner rather than the aggregator's runner; missing, duplicate, wrong-run, wrong-attempt, wrong-job or mismatched-runner evidence refuses, and changing both worker result and packet cannot manufacture matching independent expectations.
3. **Given** the existing 60-minute hosted jobs and unchanged 1800-second local gate, **When** committed timeout controls inspect the workflow and exercise a scaled deadline boundary, **Then** the hosted serial recorder permits the measured 2471-second suite with explicit teardown/upload headroom, a restored 1800-second hosted cutoff is rejected, a genuine timeout remains non-success with attributable evidence, and the local gate deadline remains unchanged.
4. **Given** the corrected dormant workflow and legacy manifest fixtures, **When** preserved policy, recorder, worker and aggregate controls run with missing artifacts, incomplete phases or unsuccessful jobs, **Then** none can become success, supported legacy same-runner evidence remains correctly verified, shadow opt-in remains disabled by default, and the required full serial test, triggers, locked setup, four-worker envelope and all historical acceptance evidence remain intact.

## Functional Requirements

- **FR-001**: Workflow command construction MUST preserve runner values as literal arguments and MUST NOT send identity fragments to pytest or a shell for execution.
- **FR-002**: Aggregation MUST validate each worker result and raw record against independent current-run/current-attempt job and runner expectations; worker artifacts MUST NOT define their own expected identity or override unsuccessful job evidence.
- **FR-003**: Hosted recorder timing MUST fit the existing 60-minute whole-job deadline with explicit cleanup/artifact headroom and cover the observed 2471-second serial workload; the local 1800-second gate MUST remain unchanged and timeout MUST remain failure.
- **FR-004**: Committed executable workflow controls MUST prove complete serial/partition parity and preserve all existing identity, bounds, phase, job-conclusion and required-gate negative controls, including compatible verification of legacy manifests.
- **FR-005**: Implementation MUST remain dormant until separate activation approval and MUST NOT change required contexts, rulesets, selection, concurrency, dependencies, credentials, privileges, historical stories or release authority.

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

The factory judges committed deterministic controls and compact evidence, not
future CI observations. The Operator separately verifies exact-head and native
merge-group gates, actual landed content and the independent workflow replay
before attesting 227 and releasing 221. A fixture PASS neither enables shadow
jobs nor establishes real hosted correctness, pilot improvement or release PASS.
