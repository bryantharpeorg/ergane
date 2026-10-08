# Plan

## Mechanism and frozen base

Dispatch only after the separate explicit repair approval. Use one isolated target based on protected4c5010cc53cf07158872741948e1a3a60a93940c, tree654a7992406f9c8f770dbb564b94768bc7383050; diagnosticf235 has that same tree. Preserve the canonical target, live worker, registry and prior US1/US2 history. This is new US3 work.

Read the reviewed proposal, evidence.json and supplied historical-fixtures from this operator review. The operator must stage these immutable inputs under the new target's private admission directory before dispatch; the final work order must name that actual path and hashes. Do not rely on access to an operator home from the implementer sandbox.

Verified anchors:
- factory/roadmap/workflow.py:623 — RoadmapWorkflow.__init__
- factory/roadmap/workflow.py:686 — RoadmapWorkflow.resume_roadmap
- factory/roadmap/workflow.py:901 — RoadmapWorkflow._run_inner
- tests/test_ergane_roadmap.py:88 — env
- tests/test_ergane_roadmap.py:107 — _worker
- tests/test_roadmap_operator_surface.py:53 — env
- tests/test_237_combined_pipeline.py:312 — test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse
- tests/test_temporal_payload_shape.py:153 — test_the_zero_state_query_reports_the_bounds_in_force
- tests/test_temporal_payload_shape.py:211 — test_the_query_snapshot_overlays_current_parked_state

The authentic successor history records resume as event2, before its first workflow task. Offline SDK replay observes paused=False before the original _run_inner, then paused=True before read_corpus_activity. The original B test is waiting at its final handle.result(), after its paused-state assertion and resume signal. No activity retry is pending. This confirms initialization overwrites the signal. The earlier query deadline/TimeoutError occurs before resume and is a distinct test-server transport symptom; do not claim the initialization repair alone fixes that transport.

## Minimal implementation

Establish carry-over before signal effects, or retain and replay ordered early operator effects after restoration. Choose the smallest coherent implementation that preserves all five existing signals and the original no-carry case. Do not change dispatch, capacity, retries, landing rules, payload requirements, child ownership or operator signal semantics.

Replay compatibility is required. Where corrected state would change historical workflow commands, use an explicit Temporal version/patch boundary and prove old histories still replay. A constructor-only change without that proof is insufficient. Preserve the existing zero-argument constructor tests and older payload shapes; an SDK initialization hook has signature constraints and must not silently break those callers.

Use the SDK-owned real CLI dev server for the two module-local env fixtures, pinned to CLI1.8.2, bound to127.0.0.1 with an OS-selected port and UI disabled. No hard-coded operator binary path, production service, fixed port, custom downloader, new package, fallback, optional skip or timeout retry. Retain CLI address/namespace mapping, scripted-state resets and awaited shutdown. Before expensive implementation dispatch, the operator qualifies the pinned startup API in the isolated target using the actual gate environment. Preserve every pre-existing test body and deadline.

## Test first and runtime evidence

Add the deterministic regression to tests/test_roadmap_operator_surface.py. Start the actual RoadmapWorkflow with a paused carry-over before a worker exists, record resume, then start the worker. Reuse tests/test_ergane_roadmap.py's _worker and RoadmapWorld.apply/restore rather than editing the shared scheduler harness. Assert the actual history places the signal before the first WorkflowTaskStarted; then require completion and paused=False under a finite new-test deadline. No arbitrary scheduling sleep establishes the condition. Run it RED against the original production implementation before changing workflow.py and retain exact output.

Add meaningful ordered pause/resume, promotion, unpark and rescan controls at the same real SDK seam. Preserve carried landings, parked facts and bounds. A no-early-signal control must retain ordinary carry behavior. Reset all scripted state and restore the world even on failure. New regression deadlines are explicit and finite; the two original tests' deadlines are unchanged.

Copy both authentic supplied histories unchanged into the two exact approved fixture paths. Replay both through the repaired workflow: the early-resume partial history and the completed late-resume history. Treat replay as historical compatibility evidence, not fresh success of a live workflow.

After the repair run the complete two affected modules, tests/test_temporal_payload_shape.py, the exact whole-patch guard and its unapproved-path control. Then repeat each original A and B node100 times on the actual real-server fixture, serially under bounded native ownership, stopping on the first failure. Retain actual counts, failures, durations, backend version, cleanup and source identity. These are development qualification; they never substitute for the manifest's full unfiltered gate or independent Kimi review.

## Composed patch guard and output

Extend the existing exact owners only for the seven reviewed source/fixture/evidence paths and the new planning trio under docs/operator-specs/237-roadmap-signal-initialization. Preserve all prior required paths and the immutable0662a44 historical inverse baseline. Admit no broad prefix or directory owner. Run the actual guard and actual unapproved-path refusal before the expensive full gate. The native source diff must contain only the seven source owners; the operator commits the planning trio before dispatch.

Commit bounded verbatim red/green, replay and focused/repetition output in the approved evidence document. Keep full logs in .cache and retain them outside the judged diff. The two historical fixtures total25816 bytes; code, controls and bounded evidence must fit comfortably under the ordinary98304-byte assembled refusal. Run the exact prompt-provided output/hygiene check before costly verification and again immediately before return. Do not trim required controls or truncate judgment to fit.

## Traps

- **Signal before run**: Temporal can deliver recorded signals before the run method starts. A resume before carry restoration is confirmed lost; promotion, unpark and rescan fields are also overwritten by that block.
- **Real backend exposes application behavior**: A passed100 real-server trials; B stalled at final result. Do not call both harness changes verified until repaired B passes.
- **Legacy replay**: An old completed history and the old stalled partial history must both remain deterministic. Future-correct behavior is not permission to break old command histories.
- **Original inventory**: Preserve all8574 existing IDs, assertions and skip contracts; explicitly account for added regression IDs. No removal, blanket skip, xfail, deadline increase or exception swallowing in original tests.
- **Whole-patch baseline**: Preserve historical policy/decision invariants and exact binary inverse. Do not advance a baseline to current HEAD or accept whatever files appear.
- **Shared host and authority**: Own only the attempt's processes, temporary paths and worktree. Never edit the worker checkout, services, registry, live roadmap or journals.
- **Independent judgment**: Ordinary complete Kimi review and fresh full native evidence are mandatory. No synthetic verdict, historical PASS, manual attestation or combined-story subject supplies acceptance.

## Stop boundary

Exactly one producing attempt; halt_after_pass. Preserve GLM5.3 Full gateway implementer, GPT-6.1 Sol subscription closer/debugger and KimiK2.7 gateway judge without fallback. No automatic additional producing retry. The unchanged manifest gate remains parallel_gate --timeout2400 with outer2700seconds and existing total CPU/ownership limits. On failure retain everything and stop; never answer an escalation for the operator.

No agent push, PR, queue, worker refresh, hosted CI, protected evidence adoption, pilot, broad roadmap resume, promotion or publication. After native PASS the operator freezes the exact candidate and prepares a separate concrete delivery review.

## Refinement Record

```yaml
version: 1
reviewed_revision: f23535bd6986191d05e2ef7df813c3e88ad1a8ca
stories:
  US3:
    tests:
    - path: tests/test_roadmap_operator_surface.py
      status: existing
      disposition: preserve
      assertion: Preserve original assertions and add deterministic pre-first-task signal, ordered intent and legacy replay controls.
      decision: spec.md:FR-003
    - path: tests/test_ergane_roadmap.py
      status: existing
      disposition: preserve
      assertion: Preserve original CLI test bodies/deadlines and address mapping while requiring owned real-server startup/shutdown.
      decision: spec.md:FR-004
    - path: tests/test_237_combined_pipeline.py
      status: existing
      disposition: preserve
      assertion: Preserve exact composed inverse and unapproved-path refusal around only reviewed owners.
      decision: spec.md:FR-005
    preserved_behavior:
    - All existing test IDs, assertions, deadlines, skip contracts, models and manifest gates remain.
    - Old workflow histories and direct zero-argument query construction remain supported.
    checks:
      development:
      - Deterministic queued-signal RED then GREEN, meaningful ordered controls, both authentic replays, affected modules, payload tests, path refusals and100 bounded repetitions of each original target.
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Separate exact-candidate review before any new protected delivery, hosted CI or worker refresh.
    writes:
    - factory/roadmap/workflow.py
    - tests/test_ergane_roadmap.py
    - tests/test_roadmap_operator_surface.py
    - tests/test_237_combined_pipeline.py
    - tests/fixtures/roadmap_signal_init/legacy_resume_before_first_task.json
    - tests/fixtures/roadmap_signal_init/legacy_resume_after_first_task.json
    - docs/237-us3-roadmap-signal-initialization-evidence.md
    shared_writes: []
    open_questions: []
```


## Admitted operational inputs

The explicit approval is recorded in /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-repair-native-01/native-target/.factory/operator-admissions/237-roadmap-signal-initialization-20261008-01/approval.json. Read the immutable input manifest at /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-repair-native-01/native-target/.factory/operator-admissions/237-roadmap-signal-initialization-20261008-01/input-manifest.json and verify the two historical fixtures against its hashes. The actual accessible input directory is /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-repair-native-01/native-target/.factory/operator-admissions/237-roadmap-signal-initialization-20261008-01. Copy fixture bytes from its historical-fixtures directory to the two exact approved tests/fixtures paths. Keep all fresh focused, red/green, replay and repetition records under .cache/roadmap-signal-repair so the operator can retain them before factory cleanup. The full native gate and judge remain factory-owned. One producer; no hosted delivery or worker change.

Pinned startup qualification passed through the actual SDK downloader and locked Python3.12 environment. Use dev_server_download_version="v1.8.2" (the SDK release identifier includes v). The qualified binary SHA256 is13b951331692851476ce087a2a63e56fcf9f6ec65434ae18560c902f92b1d97b on this aarch64 host; platform binaries differ. Startup receipt: /home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/237-consolidated-recovery-20261006/delivery-policy-correction-20261008-01/guard-repair-03/successor-delivery-02/roadmap-signal-repair-native-01/native-target/.factory/operator-admissions/237-roadmap-signal-initialization-20261008-01/startup-qualification.json. No hard-coded operator binary path or fallback is required. The initial identifier404 was a setup error and is retained without test/producer success credit.
