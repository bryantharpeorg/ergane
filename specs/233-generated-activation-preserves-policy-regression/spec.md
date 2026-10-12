---
state: deferred
depends_on_landed:
- 221-protected-ci-pilot-measures-real-landing
- 220-hosted-partitions-prove-complete-execution
- 227-hosted-shadow-execution-preserves-job-identity
- 229-planning-only-changes-run-planning-checks
- 230-required-ci-proves-opened-pr-identity-and-keeps-failures
---

# Generated activation preserves executable CI regression contracts

## Approved scope and authority

This corrective scope was approved for Stage B on 2026-10-03. It addresses
reproduced failures after disposable application of the accepted 221-US2
activation generator. Reviewed source is PR774 commit
`19e19f9488f78cb66c5bdc4e46033da04f4ff4e3`; private generated candidate is
`1655e1658bd6ab494ebac57690098e129f058faf`. Neither offline fixture authority
nor this planning admission authorizes live activation. Original story numbers, criteria,
accepted records and the original release goal remain immutable.

Using the actual factory gate environment, the source passed all 180 focused
tests; the generated candidate failed 118. All118 failures occur in seven CI
modules containing 160 collected cases; the remaining 20 terminal walkthrough
cases passed in both stages. The activated full 8300-node record timed out
without a complete pytest exit and retained its earlier failures. It is not a
successful correctness record. Diagnosis is bound in the proposal's
`diagnosis.json` and the referenced raw-phase proof.

A separate deadline mismatch is visible in the actual template: its protected
push serial recorder has 1800 seconds, while PR774's hosted full suite took
2175.75 seconds. The existing hosted serial producer already uses 3300 inside
an unchanged 60-minute job. This proposal aligns only the activation template's
protected-push serial recorder with that existing hosted bound; local factory
verification and active-worker 1800-second bounds stay unchanged.

## User Scenarios & Testing

### User Story 1 - Activation executes preserved CI contracts in their declared stages (Priority: P1)

As an Operator, I can qualify the generated activation and exact rollback with
all original CI regression cases executing their intended contracts, and the
mandatory hosted serial producer using its accepted whole-job budget.

**Independent Test**: Apply the real generator's forward and inverse artifacts
in disposable Git copies. Execute the literal seven-module command in source,
activated and restored stages, binding every original collected ID, actual
outcome and process exit. Inspect and execute the rendered protected-push
serial producer with a bounded scaled deadline control.

**Exclusions**: No live workflow edit or pilot; no selector, policy, required
context, service, model or registry change; no historical acceptance rewrite,
publication or release action. The only template behavior change is the
protected-push serial recorder deadline 1800 to 3300 inside the existing60-minute
job. No whole-job, local native-gate, worker or queue ceiling increases.

**Acceptance Scenarios**:

1. **Given** the pinned serial source and all 160 collected cases in the seven real CI modules, **When** the real generator's complete forward artifacts and inverse are applied and those modules execute in disposable source, activated and restored copies, **Then** all original IDs execute successfully in each stage with no new skip, xfail, deselection, removed assertion or missing-layout exception, and the inverse restores every original patch-owned byte.
2. **Given** preserved serial/shadow negative fixtures and the actual activated workflow, **When** their forbidden changes are exercised on their explicitly declared stage surfaces, **Then** legacy route, identity, quoting, failure, deadline and concurrency cases reach their intended assertions, and corresponding active-stage controls refuse the actual invalid live surfaces; a retained serial fixture cannot conceal a weakened active workflow.
3. **Given** activation-generation and pilot-protocol fixtures executed from an already-activated checkout, **When** they prepare new inert reviews or exercise hash drift and rollback controls using an explicit pinned serial baseline, **Then** the original 221 cases remain meaningful, the real generator still refuses empty activation and missing approval/evidence/drifted anchors or hashes, and no fixture artifact becomes execution authority.
4. **Given** the unchanged 60-minute hosted test job and mandatory full protected-push producer, **When** the template is rendered and a bounded scaled execution exceeds the old internal cutoff, **Then** the serial recorder uses 3300 seconds with 300 seconds reserved inside that job, produces complete evidence on successful completion, preserves actual failure/timeout evidence otherwise, and the local1800-second gate, worker1800-second deadline and queue bound remain unchanged.
5. **Given** corrected inert generation and stage controls, **When** real forward/inverse identities, the full policy inventory and drift refusals are checked, **Then** every generated patch path and original owner hash is bound, all prior node contracts and selector envelopes remain, exact rollback is proven, and the required test, planning refusal, full fallback, dependency-failure refusal and four-worker ceiling remain intact.
6. **Given** the bounded correction and its available execution evidence, **When** the builder returns it for complete unchanged native verification and independent judgment, **Then** the returned artifact truthfully binds the tested source, original collected-case identities and actual completed builder/stage outcomes without truncation or dropped controls, explicitly labels later Factory/Operator results as pending, and claims no acceptance, live activation, measured speed, pilot or release credit.

**Evidence stages and final acceptance.** The pre-delivery judge evaluates the returned source and evidence available before its own verdict. Its verdict and later protected-delivery checks are not inputs the builder can truthfully supply in advance. The Operator MUST separately bind the actual final source and this actual run to a completed unchanged native full gate, independent Kimi PASS, exact protected PR-head, merge-group and protected-push PASS receipts, and genuine per-story attestation before granting acceptance. Every existing gate and all failed outcomes remain mandatory and retained; pending evidence is never a PASS.

## Functional Requirements

- **FR-001**: All160 original seven-module cases MUST execute meaningfully in source, activated and restored stages; stage-dependent fixtures MUST declare the workflow they exercise.
- **FR-002**: Legacy serial/shadow fixtures MUST preserve their exact relevant contracts; actual active-stage controls MUST detect equivalent protection regressions rather than accepting unrelated fixture errors.
- **FR-003**: Inert-generation fixtures MUST use a real pinned serial baseline when the checkout is active, preserving nonempty-patch, authority, hash, anchor, identity and exact-inverse refusals.
- **FR-004**: Only the template's protected-push serial deadline MUST align to 3300 within its existing60-minute job; timeout/failure evidence and all other ceilings MUST remain binding.
- **FR-005**: Generated patch identities, complete collection, selectors and prior protections MUST remain exact and independently checked.
- **FR-006**: All normal output, gate, judge and protected delivery requirements MUST remain; correctness and plausible benefit precede a separately approved live pilot.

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

The Operator runs all three literal seven-module stage commands and the full
recorded activated-candidate regression using the actual native scrubbed
environment. Real process exit, all raw phases, fresh full collection and
policy contracts must agree. Fixture success alone is insufficient.
Correctness and plausible benefit precede concrete pilot approval. Original
pilot thresholds, complete cost accounting and actual-speed-before 231 remain.
