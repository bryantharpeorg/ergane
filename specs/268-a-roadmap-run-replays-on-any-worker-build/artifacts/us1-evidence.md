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
