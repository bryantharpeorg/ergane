# Plan: Delivery accounting preserves timing and complete cohort cost

## Source and reproduced failure

Reviewed accepted `ergane-buildout` at
`a6b0aa28ded9e431ed4791f49a822b79e0fcab7f`. The current
`scripts/ci_evidence/delivery.py` SHA-256 is
`f8df2b4375fcd1257878c7805cc74b54a1a6a24acc3ef6c31b397cff232917c2`.
Symbols govern; these line anchors are checked hints:

- `scripts/ci_evidence/delivery.py:170` — `_events_by_pr` groups exported events.
- `scripts/ci_evidence/delivery.py:196` — `_resolve_attempt` joins declared run attempts.
- `scripts/ci_evidence/delivery.py:216` — `_cost_of` reports job-attempt costs.
- `scripts/ci_evidence/delivery.py:260` — `_resolve_pr_evidence` obtains verification boundaries and gaps.
- `scripts/ci_evidence/delivery.py:322` — `_pr_intervals` incorrectly substitutes verification finish for implementation return and ends the proxy at verification finish.
- `scripts/ci_evidence/delivery.py:344` — `import_cohort` checks push completeness but omits completed push costs from recurring cost.
- `scripts/ci_evidence/delivery.py:575` — `main` is the actual shipped CLI boundary.
- `tests/test_218_delivery_accounting.py:229` — the first existing scenario currently encodes the wrong 90/30-minute timing expectations.

Independent frozen fixtures exercised both `import_cohort` and the CLI. Missing
return was reported as 90 minutes; an explicit 09:55 return before a 12:00 merge
also reported 90 instead of 125. Verification starting 10:00 yielded a 30-minute
proxy instead of 120. A declared completed push with ten job minutes increased
observed cost from nine to nineteen but recurring cost stayed nine. These are
synthetic diagnostic cases, not pilot measurements. Reproduce them in committed
tests rather than depending on private Operator artifacts or their availability.

## US1: approach, ownership and checks

Repair the existing pure importer and CLI, without a parallel accounting engine
or a new schema/service. Preserve the existing report fields, units and CLI
arguments. Use exported `implementation_return` events with `at`, `pr` and
`head_sha`, correlated with the existing repository envelope and declared PR
source identity. Where a run/attempt is declared, preserve that exact provenance;
never borrow another attempt's return. Missing authoritative return yields an
unknown real interval even if a valid proxy is available. A duplicate identical
event is not a second observation; conflicting identity or endpoint evidence
must not silently become an earliest/latest winner.

Both real and proxy delivery end at the same authoritative GitHub merged_at.
Use the actual earliest required verification start for the proxy, not its end.
Preserve PR-created-to-merge and merge-to-factory-recognition as separate fields.
The literal control starts verification at 10:00 and ends it at 10:30; return is
09:55 and merge 12:00. Expected real/proxy minutes are 125/120, never 90/30.

Join each declared resulting push to actual exported `event: push` run evidence
at its exact commit and available run/attempt/workflow identity. `complete: true`
alone does not prove that its jobs were exported or their cost charged. Count
the complete attributable job-attempt set once across PR, shared merge-group
and push references; repeated pages or references cannot double-charge a job.
Preserve shared-group attribution, unsuccessful attempts and the distinction
between recurring rollout and explicitly declared one-time qualification work.
The completed-push control has nine PR job minutes plus ten push job minutes,
one merged PR and a cutoff after the push ends: recurring cost must be nineteen.
Unknown or non-cohort work must not be silently swept into that denominator.

Retain incomplete reports and named gaps for missing pages/jobs/attempts, wrong
revision, unfinished or unproven pushes and insufficient cutoff coverage.
Preserve exact duplicate and contradiction behavior. Zero merged PRs, zero or
unknown baseline costs remain undefined/unavailable wherever the existing
report represents comparison readiness; do not introduce fabricated billed
costs or a new statistical comparison framework.

Commit a literal importer/CLI matrix in the new owned test file. Write fixture
exports to disposable directories, invoke the actual parser/main or subprocess
CLI with explicit inputs and output, and compare known arithmetic independently
of `_pr_intervals`, `_cost_of` or generated summaries. Include matched positive,
missing-return, wrong-source/attempt, contradictory-time, completed/missing-push,
duplicate-reference, missing-page and zero-merge cases. Compare input byte hashes
before and after. A private Operator probe is not a replacement for these tests.

The existing 218 test file may change only where its fixture/assertion encodes
the demonstrated defect. Preserve every unrelated overlap, retry, shared-group,
qualification, contradiction and zero-merge assertion. Do not edit historical
218 artifacts, frontmatter, story numbering or accepted evidence.

**Writes**: `scripts/ci_evidence/delivery.py`,
`tests/test_218_delivery_accounting.py`,
`tests/test_224_delivery_accounting_boundaries.py`,
`specs/224-delivery-accounting-preserves-timing-and-cost/artifacts/us1-evidence.md`.

**Excluded**: No recorder/profile/partition/pilot implementation, active workflow,
model/service/credential/routing change, accepted-store write, version bump,
promotion, tag, publication or new dependency.

**Sizing**: 16–32 KiB code/tests plus at most 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required. Obtain an Operator decision before any required slicing or larger scope.

**Development checks**:
`uv run pytest -q tests/test_224_delivery_accounting_boundaries.py tests/test_218_delivery_accounting.py`;
then the complete declared gate and independent pipeline. Record exact source
revision, commands, exits and bounded evidence; raw logs remain outside the diff.

## Named traps

- **A verification end is not a return event**: an available timestamp cannot
  fill a different semantic role. Missing return stays unknown; the valid
  verification-start proxy still extends through merge.
- **A completed push is not free**: both completeness and its attributable jobs
  must be proven. Observed totals cannot hide omission from the recurring
  numerator. Duplicate references cannot charge the same job twice.
- **An existing green test can encode the defect** (memory
  c42042d6-409a-4d08-b244-de4b52a6ee80): derive 125/120/19 from literal timestamps
  and jobs; do not reuse the importer's arithmetic as the expected result.
  Correct only the demonstrated wrong assertions and preserve independent ones.
- **Partial evidence is not a cheap cohort**: missing work and unknown costs
  must hold comparison. Do not remove difficult attempts, rename recurring
  retries as qualification, or divide by a fabricated nonzero merge count.
- **A helper pass is not the command boundary**: exercise the shipped CLI on
  each central counterexample, including read-only inputs and output identity.
- **Timeout does not erase a failure** (memory
  4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain any earlier assertion evidence;
  a partial or timed-out gate never qualifies this correction.
- **Fixtures do not establish pilot results**: no live provider or protected
  workflow is needed for these tests. Exact final landing qualification and
  any pilot authority remain separate Operator steps.

## Refinement Record

```yaml
version: 1
reviewed_revision: a6b0aa28ded9e431ed4791f49a822b79e0fcab7f
stories:
  US1:
    tests:
    - path: tests/test_224_delivery_accounting_boundaries.py
      status: new
      disposition: add
      assertion: Exercise literal 125/120-minute timing and 19-minute completed-push cost through actual importer and CLI, including independent missing, wrong-identity, contradictory, duplicate, incomplete and zero-merge controls and unchanged input bytes.
      decision: specs/224-delivery-accounting-preserves-timing-and-cost/spec.md US1
    - path: tests/test_218_delivery_accounting.py
      status: existing
      disposition: replace
      assertion: Correct only demonstrated wrong timing and completed-push fixture expectations; preserve every independent overlap, retry, shared-group, qualification, contradiction, immutability and zero-merge control.
      decision: Operator-approved 224 correction supersedes defective 90/30-minute expectations; no unrelated coverage removal authorized.
    preserved_behavior:
    - Existing report shape, supported CLI arguments, repository identity and minute units remain compatible.
    - Historical 218 story identities, artifacts, accepted evidence and attestations remain unchanged.
    - Exact duplicates remain idempotent, contradictory identities refuse and missing evidence never becomes complete.
    - Local 1800-second serial gate, required context, judge and native merge-group controls remain authoritative.
    - No hosted pilot, active configuration, release identity or publication authority is inferred.
    checks:
      development:
      - uv run pytest -q tests/test_224_delivery_accounting_boundaries.py tests/test_218_delivery_accounting.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator verifies exact candidate, required head and native merge-group checks, landed content and independent post-landing timing/cost controls before 221 consumes corrected evidence.
    writes:
    - scripts/ci_evidence/delivery.py
    - tests/test_218_delivery_accounting.py
    - tests/test_224_delivery_accounting_boundaries.py
    - specs/224-delivery-accounting-preserves-timing-and-cost/artifacts/us1-evidence.md
    shared_writes:
    - path: scripts/ci_evidence/delivery.py
      other_spec: 218-ci-evidence-measures-complete-delivery
      other_story: US2
      disposition: merge_order
      reason: Existing 218 ownership lands first through the explicit whole-spec prerequisite; 224 owns only the approved correction.
    - path: tests/test_218_delivery_accounting.py
      other_spec: 218-ci-evidence-measures-complete-delivery
      other_story: US2
      disposition: merge_order
      reason: Existing 218 ownership lands first; 224 may correct demonstrated wrong assertions while preserving unrelated controls.
    open_questions: []
```
