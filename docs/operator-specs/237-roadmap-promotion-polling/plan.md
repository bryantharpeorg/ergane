# Test-only polling repair plan

## Frozen input and actual diagnosis

The operator approved this exact bounded US5 work order; the staged approval below is authoritative. Base commit 12d0b43767ce62ac58f2f305915b965fe76b814b, tree 522fda4d7f9358cc6d8899cdf34a1b77262a0657. US4 completed unchanged native:8527 passed,57 allowed skips,8584 collected,zero deselected; Kimi passed all four scenarios with complete input. Production replay and all three authentic legacy histories passed. Operator acceptance is FAIL_TEST_RELIABILITY because a new test asserts before initialization completes.

The exact unchanged candidate passes the ordinary promotion test. A source-preserving external real SDK activity interceptor holding the first read_corpus_activity for two seconds makes that same test fail at _status_of on RoadmapStatus(specs=[]). The original 30-second deadline remains. This is retained reproduction, not a failure of the production replay repair.

Verified anchors in the frozen base:
- tests/test_roadmap_operator_surface.py:92 — _status_of raises when a row is absent.
- tests/test_roadmap_operator_surface.py:314 — original no-carry promotion test.
- tests/test_roadmap_operator_surface.py:335 — polling loop; line340 dereferences absent row.
- tests/test_237_combined_pipeline.py:312 — complete candidate owner and exact inverse guard.
- tests/test_237_combined_pipeline.py:380 — actual unapproved path refusal.

## Narrow mechanism and shared regression seam

Replace the eager _status_of lookup in the promotion polling condition with a non-raising lookup for the matching spec row. Return only when that row exists and is promoted. Keep strict _status_of assertions for terminal states. Preserve the 30-second wait_for deadline and 0.01-second polling interval.

A small test-local helper may be extracted from this one US4 promotion scenario so both the existing test ID and a new regression exercise the same corrected poll. No duplication in which a new safe helper passes while the original unsafe poll survives. Existing signal-before-first-task, dispatchable, final landed and promoted assertions must remain on the ordinary path and be meaningful on the delayed path.

Use real SDK Worker activity interception at read_corpus_activity to hold only the first corpus read using asyncio Events. Observe a genuine empty roadmap_status query in the shared poll while the activity is held. Assert the poll has not completed; release the activity, then verify the matching promoted row, dispatchability and final landing. All barrier and child-task ownership must be released/cancelled in finally, including assertion failure. Do not change workflow code, replace the query with a fabricated status, or treat arbitrary sleeps as proof. Retain RED with the frozen eager lookup and GREEN with the correction using the same regression and real server.

## Exact write scope

Production source owners are limited to:
- tests/test_roadmap_operator_surface.py
- tests/test_237_combined_pipeline.py
- docs/237-us5-roadmap-promotion-polling-evidence.md

The first owner permits the original US4 promotion case refactoring and test-local regression/helper additions only. Preserve every other existing test body and helper contract. The second permits only additive exact US5 evidence and planning owner/required entries; preserve every old assertion, path, policy and inverse. The evidence document contains bounded verbatim development commands/outcomes and honest failed costs. Planning owners:
- docs/operator-specs/237-roadmap-promotion-polling/spec.md
- docs/operator-specs/237-roadmap-promotion-polling/plan.md
- docs/operator-specs/237-roadmap-promotion-polling/tasks.md

All factory production files and fixture bytes must match frozen US4. No other source, manifests, routes, workflow/gate files, constitution or decisions changes.

## Verification and evidence

1. Retain the exact old-source failure and new committed regression RED/GREEN. Exercise the same polling path, including legal empty snapshots and final terminal assertions.
2. Run complete tests/test_roadmap_operator_surface.py, tests/test_ergane_roadmap.py, tests/test_237_combined_pipeline.py, tests/test_233_activation_stage_regression.py and tests/test_temporal_payload_shapes.py; no focused-only substitution. Run actual composed inverse and negative owner guard after adding the evidence/planning files.
3. Repeat the ordinary promotion case 20 times and the deterministic delayed-read regression 20 times with the unchanged real SDK fixture/deadlines, stopping on the first failure. Retain actual counts/durations and every failed output. These are repetitions, not additional producing attempts or comparison cells.
4. Replay all three authentic fixtures byte-for-byte and preserve payload checks. US4 pause100/100 and resume100/100 receipts are historical reusable evidence only if their test/helper/fixture and production bytes remain identical; do not relabel those repetitions as new. Full native reruns their cases normally.
5. Audit all8584 original IDs and inventory entries, account for each new regression ID, and audit existing AST assertions/bodies with only the expressly allowed promotion refactoring and additive composed guard exceptions. Every production blob and fixture must match US4. New IDs inherit the existing lane policy without a policy edit.
6. Run exact diff/output/hygiene refusal checks and keep whole review input below98304 bytes. Native gate remains uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400, outer2700 seconds, existing4-worker CPU/ownership bounds. Independent Kimi follows without truncation or fallback. Retain full raw native packets, judge evidence, producer stream/final source and cleanup.

## Traps

- **Query readiness is asynchronous**: first-task-started proves workflow entry, not corpus availability. Empty specs is a legal intermediate response.
- **One poll must be exercised**: a copied safe poll cannot repair or qualify the original case.
- **No test weakening**: waiting for row existence changes only readiness handling; preserve final promotion/landing assertions and all original deadlines.
- **Green native does not close the race**: require deterministic barrier coverage plus RED/GREEN, then whole native/Kimi again on the returned source.
- **Producer cap**: US4's sole producing grant is consumed. This new US5 now has an explicitly approved single producing attempt; no closer/debugger source patch can bypass that boundary.
- **Evidence is not throughput**: neither these gates nor repeated controls count as a matched ordinary assignment-to-merge pilot or hosted delivery.

## Admission and stop boundary

One approved GLM5.3Full/gateway producer, max_attempts1,max_launch_retries0,max_pre_agent_failures1,debugger_cycles0,promotion_cycles0,max_concurrent_nodes1,halt_after_pass. Preserve baseline GPT6.1Sol subscription closer/debugger and KimiK2.7Code/gateway/no fallback. No complete-input exception. If ordinary review limit cannot fit required evidence, stop and report; do not trim required review.

Before any separately approved dispatch, stage actual immutable qualification/source/audit receipts in the new target admission directory and name sandbox-accessible paths in the work order. Qualify capture_base_ref/worktree.ensure/prove_spec_revision against the final planning commit; private target has no origin overriding planning HEAD. Preserve actual worker, canonical and protected heads; no service refresh. Any inactive debugger receipt renewal follows existing scope and must remain unused, with baseline restored after cleanup.

Approved planning allocations: producer1.0h,native3.0h,active monitor0.15h,terminal0.25h,preparation0.5h (4.9h total). All failed work and unknown costs remain; no aggregate recovery-hour permission cap. Per-run watchdogs and source/attempt limits remain binding. Stop on first failure or genuine escalation; never answer the escalation for the operator. Zero new hosted runs, protected delivery, canonical adoption, attestation, worker refresh, pilot, broad resume, promotion or publication.

## Frozen receipts

Actual final acceptance: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-replay-native-01/final-acceptance-review.json
Source identity: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-replay-native-01/final-candidate-source-identity.json
Source/inventory audit: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-replay-native-01/final-source-and-inventory-audit.json
Actual SDK control/probe: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-replay-native-01/operator-review-qualification/qualification-result.json
Owned qualification cleanup: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-replay-native-01/operator-review-qualification/qualification-terminal.json
Terminal accounting: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/known-cost-update-85.json

## Refinement Record

```yaml
version: 1
reviewed_revision: 12d0b43767ce62ac58f2f305915b965fe76b814b
stories:
  US5:
    tests:
    - path: tests/test_roadmap_operator_surface.py
      status: existing
      disposition: replace
      assertion: Preserve the existing promotion case ID, deadline and terminal assertions; correct its empty-query readiness check and add a deterministic real-SDK regression exercising the same poll.
      decision: spec.md:FR-001
    - path: tests/test_237_combined_pipeline.py
      status: existing
      disposition: preserve
      assertion: Preserve all prior owner and required paths, historical inverse and actual unapproved-path refusal; add only exact US5 documentation owners.
      decision: spec.md:FR-004
    preserved_behavior:
    - All8584 existing case IDs, original deadlines, policy and skip contracts.
    - All factory production and authentic historical fixture bytes unchanged from US4.
    - All existing assertions and test bodies except declared one promotion-case refactoring and exact additive composed guard extension.
    - Real SDK fixture, legacy replay, query payloads, module-local isolation and cleanup contracts.
    checks:
      development:
      - Same-poll deterministic barrier RED/GREEN,20 ordinary and20 delayed repetitions, five complete affected modules, payloads, three authentic replays, exact inverse and negative owner guard.
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Separate exact-candidate approval before hosted delivery, protected writes, worker refresh or pilot.
    writes:
    - tests/test_roadmap_operator_surface.py
    - tests/test_237_combined_pipeline.py
    - docs/237-us5-roadmap-promotion-polling-evidence.md
    shared_writes: []
    open_questions: []
```

## Actual approved admission inputs

Read /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-promotion-polling-native-01/native-target/.factory/operator-admissions/237-roadmap-promotion-polling-20261008-01/inputs-manifest.json and its files. These are accessible immutable input paths, not write owners. Approval: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-promotion-polling-native-01/native-target/.factory/operator-admissions/237-roadmap-promotion-polling-20261008-01/approval.json. The prior complete native inventory is `original-native-plan.json`; preserve every8584 ID and policy entry. The source-preserving two-second reproduction and its actual failure are supplied; the new committed regression must prove the same legal empty response using an event barrier.

Retain raw development, RED/GREEN, collection, replay, repetition and cleanup evidence under `.cache/roadmap-promotion-polling/` in the attempt worktree. Keep old failed evidence honest. Production code and authentic fixture bytes are immutable. The operator will retain evidence; no new tracked owners beyond this work order.
