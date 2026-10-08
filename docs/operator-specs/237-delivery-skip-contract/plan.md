# Plan

## Mechanism and reuse

Native planning base descends directly from frozen `fd647da7b76cb6bcbed59d00c518cc575a662da6` and adds only this separately refined trio under docs/operator-specs/237-delivery-skip-contract. Read `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/native-target/.factory/operator-admissions/237-delivery-skip-contract-20261008-03/approval.json` and work-order.txt. Old closed epic compiled old scope and remains untouched.

Copy the retained three factory-authored files from `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/native-target/.factory/operator-admissions/237-delivery-skip-contract-20261008-03/prior-factory-source/` into their corresponding relative paths. Preserve policy and test219 exact hashes; extend the retained evidence document only with newly executed output. Retained SHA256:
- scripts/ci_evidence/test-lanes.json: 911bf57af62f54570f6614710687a1462172739f04c37c130b7edb5acbcafc9e
- tests/test_219_test_lanes.py: 482577ee44531f392b715fd36757be2cfcd6d5cbb1bb25fba0d283bff838240f
- docs/237-us2-live-demo-skip-contract-evidence.md: 470b0fd2e5e6ba9fc34c55e6f175b8d93eb159116412f7f14ef34c46c78d45f3

The approved fourth owner is tests/test_237_combined_pipeline.py. Its two failures are at the current symbols test_selector_and_landed_decision_bytes_stay_immutable (line181) and test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse (line263); recheck symbols before editing. First compares entire old policy bytes at immutable0662a44; second's old allowlist omits policy, evidence and this planning trio. Keep every historical decision assertion and exact inverse to0662a44. Do not substitute f71 or current HEAD for that historical regression baseline. Operator separately proves delivered composed rollback to f71.

## Implementation and focused verification

Retain all original assertions outside the two narrow guard adjustments. Prefer stripping exactly the approved entry from the current policy and comparing to frozen original bytes; otherwise use an equally strict frozen historical comparison preserving every unrelated value and rejecting incorrect entry reasons/environment. Never copy current source as expected output. Negative controls must fail against actual reusable guard logic, not a duplicated fake predicate. Keep all original237 test IDs. New focused controls in this approved file may add IDs.

The complete-patch guard adds only missing explicit owners: scripts/ci_evidence/test-lanes.json; docs/237-us2-live-demo-skip-contract-evidence.md; docs/operator-specs/237-delivery-skip-contract/spec.md; docs/operator-specs/237-delivery-skip-contract/plan.md; docs/operator-specs/237-delivery-skip-contract/tasks.md. tests/test_219_test_lanes.py and tests/test_237_combined_pipeline.py already belong to the original plan. No broad directory/prefix owner, no blanket current-path acceptance. Demonstrate an unapproved file is refused by that guard before inverse application. Retain binary inverse and exact historical tree equality.

Run `uv run pytest -q tests/test_219_test_lanes.py tests/test_237_combined_pipeline.py::test_selector_and_landed_decision_bytes_stay_immutable tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse` plus all new directly related controls before the expensive full gate. Retain output under .cache/guard-repair-focused and paste bounded exact fresh output into the approved evidence document. Also run `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/native-target/.factory/operator-admissions/237-delivery-skip-contract-20261008-03/replay_retained.py` with `uv run python`; label the8566-node replay as historical reader verification without test bodies.

## Traps

- **Frozen-policy exception**: exactly one full-node entry with two reasons; no fixture/body/live-marker/credential guard, skip,xfail,dependency,routing or workflow changes. Tests/test_109_us2_demo_compose.py stays unchanged. Preserve all selected-test routing values and original entries.
- **Whole-patch owner proof**: both actual failed guards need repair; passing one is insufficient. Preserve required paths, unapproved-path refusal and exact inverse. Do not blindly replace the0662 historical snapshot.
- **Retained work**: reuse the sealed policy/test219 bytes. Existing evidence is historical; append fresh output instead of rewriting provenance. Actual prior full gate failed and Kimi was never invoked.
- **Timeout evidence**: a timeout is not evidence of a performance-only failure. Inspect and retain assertion failures and progress separately.
- **Original inventory**: retain every original8566 test ID and six already approved added test219 IDs. New meaningful guard controls may increase count; explicitly account for them instead of freezing8572 blindly.
- **Output bound**: run the exact attempt-prompt output/hygiene check before costly gates and before return; ordinary98304 bytes, no complete_input exception. Four source files only in the native diff; do not commit this planning trio again or .factory operator inputs. Evidence output stays bounded.
- **Native evidence**: the factory alone runs the full unfiltered manifest gate and independent untruncated Kimi review. Do not edit native records or replace a fresh verdict with historical evidence. One producing attempt, halt_after_pass, no automatic retry.
- **Shared host**: preserve unrelated/tmp paths and qualification checkouts. Run commands from your own factory worktree; the operator's target and worker checkout are immutable inputs.

## Delivery boundary

No agent PR,push,queue,worker redeployment,escalation answer or broader roadmap resume. Operator retains exact source/raw evidence before cleanup, freezes one descendant of fd only after fresh native/Kimi PASS, then uses normal PR799 tests, native merge-group, protected push and genuine US1+US2 attestation. Serial comparison remains explicitly deferred; this is not a pilot.

## Refinement Record

```yaml
version: 1
reviewed_revision: fd647da7b76cb6bcbed59d00c518cc575a662da6
stories:
  US2:
    tests:
    - path: tests/test_219_test_lanes.py
      status: existing
      disposition: preserve
      assertion: Reuse retained real-policy production-reader acceptance and unexpected-reason,foreign-node,incomplete-phase refusals.
      decision: spec.md:FR-001
    - path: tests/test_237_combined_pipeline.py
      status: existing
      disposition: preserve
      assertion: Preserve both original guard IDs, frozen unrelated-policy and landed-history invariants, exact owner refusals and complete inverse proof around one approved exception.
      decision: spec.md:FR-002
    preserved_behavior:
    - All original test IDs and assertions outside the two approved narrow guards remain, including decision history and whole-patch inverse proof.
    - Only the exact approved demo entry and exact approved source/planning owners are exceptions; other policy/routing/path drift remains refused.
    checks:
      development:
      - Focused existing test219 module, both actual failed237 guard nodes and new meaningful negative controls before costly complete gates.
      - Retained raw production-reader replay with historical provenance and no successor CI claim.
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Fresh protected PR, native merge-group, protected push and genuine per-story attestation.
    writes:
    - scripts/ci_evidence/test-lanes.json
    - tests/test_219_test_lanes.py
    - docs/237-us2-live-demo-skip-contract-evidence.md
    - tests/test_237_combined_pipeline.py
    shared_writes: []
    open_questions: []
```
