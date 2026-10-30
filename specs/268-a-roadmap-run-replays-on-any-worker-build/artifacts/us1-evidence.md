# US1 replay evidence

Unchanged production base: `9aca27765c60d10fb507465b7189da17b043c759`.
Only the new failing test was present. It fetches the first execution run,
asserts the single child start is `epic-001-alpha`, and uses the production
`RoadmapWorkflow` and `_WorkerRevisionInterceptor("b0b0b0b")`.

Command (exit 1):

```text
uv run pytest -q tests/test_268_us1_roadmap_replays_across_builds.py
```

Tool output excerpt (full log retained outside the patch):

```text
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_dispatch_replays_on_another_build FAILED [100%]
E       AssertionError: NondeterminismError('Workflow activation completion failed: Failure { failure: Some(Failure { message: "[TMPRL1100] Nondeterminism error: Activity machine does not handle this event: HistoryEvent(id: 67, StartChildWorkflowExecutionInitiated)", source: "", stack_trace: "", encoded_attributes: None, cause: None, failure_info: Some(ApplicationFailureInfo(ApplicationFailureInfo { r#type: "", non_retryable: false, details: None, next_retry_delay: None, category: Unspecified })) }), force_cause: NonDeterministicError }')
tests/test_268_us1_roadmap_replays_across_builds.py:44: AssertionError
FAILED tests/test_268_us1_roadmap_replays_across_builds.py::test_a_dispatch_replays_on_another_build
============================== 1 failed in 0.85s ===============================
```

Development check after the fix (exit 0). This includes all eight hand-built
worker harness modules, the four unchanged 156 tests, the activity-read guards,
the payload-shape sweep and the final sweep. The legacy negative control still
observes TMPRL1100 at the child start under a changed stamp. The recording-failure
cases prove both repeated parks and a subsequent successful dispatch.

```text
uv run pytest -q tests/test_268_us1_roadmap_replays_across_builds.py tests/test_roadmap_scheduler.py tests/test_roadmap_operator_surface.py tests/test_roadmap_first_tick_on_fresh_init.py tests/test_roadmap_failure_notifications.py tests/test_ergane_roadmap.py tests/test_scheduled_epics_carry_the_dials.py tests/test_023_us2_dispatch_pin.py tests/test_163_declared_gate_deadline.py tests/test_131_us3_roadmap_skips_a_built_spec.py tests/test_131_us5_bounded_reads.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
```

Tool output excerpt:

```text
collecting ... collected 1156 items
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_dispatch_replays_on_another_build PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_skew_park_replays_when_the_new_worker_matches_the_old_tree PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_history_without_the_patch_keeps_the_original_replay_behavior PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_recording_failure_parks_verbatim_and_the_line_proceeds[True] PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_a_recording_failure_parks_verbatim_and_the_line_proceeds[False] PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_the_boot_registered_activity_echoes_the_supplied_stamp[None] PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_the_boot_registered_activity_echoes_the_supplied_stamp[] PASSED [  0%]
tests/test_268_us1_roadmap_replays_across_builds.py::test_the_boot_registered_activity_echoes_the_supplied_stamp[feedc0d] PASSED [  0%]
tests/test_roadmap_scheduler.py::test_a_skewed_worker_parks_the_spec_and_the_tick_proceeds PASSED [  3%]
tests/test_roadmap_scheduler.py::test_an_aligned_worker_dispatches_and_the_tree_seam_is_the_answer PASSED [  3%]
tests/test_roadmap_scheduler.py::test_the_park_spends_through_the_existing_unpark_signal PASSED [  4%]
tests/test_roadmap_scheduler.py::test_a_worker_of_unknown_revision_parks_with_the_unknown_wording PASSED [  4%]
======================= 1156 passed, 1 warning in 57.51s =======================
```
