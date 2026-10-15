# US2: the ENQUEUED line names its queue state

Base: `00d4da8c77f898ff922cea6a0b9adf61d1b942d2`.
The named `NodeStatus`, `epic_status`, `_poll_landing` and `render_status`
symbols were resolved at this base; the plan's line numbers had moved.

Pending polls previously retained no queue reading. The workflow now keeps a
per-node reading from each successful snapshot/classifier answer, before any
page or cleanup await. A successful enqueue resend replaces a removal with an
arm; `epic_status` distinguishes a repeated arm using `Landing.rearmed_once`.
A new enqueue clears the preceding reading. These are workflow-memory updates
rebuilt by replay, with no new commands. The only new wire field has a `None`
default. Legacy payload decoding and JSON rendering are exercised together.

## Failing control before implementation

`uv run pytest -q tests/test_258_us2_status_names_the_queue_state.py`
(excerpts from the initial test-first run):

```text
>       assert lines == [f"{OLD_LINE}  queue: {expected}"]
E       AssertionError: assert ['us2  ENQUEU...tory/258/us2'] == ['us2  ENQUEU...ITING_CHECKS']
E         
E         At index 0 diff: 'us2  ENQUEUED  attempt 1  factory/258/us2' != 'us2  ENQUEUED  attempt 1  factory/258/us2  queue: AWAITING_CHECKS'
======================== 13 failed, 11 passed in 0.27s =========================
```

## Passing development check and rendered lines

`uv run pytest -q -s tests/test_258_us2_status_names_the_queue_state.py tests/test_ergane_build.py`

`tests/test_ergane_build.py` is unchanged. The new tests run the real poll method
with scripted activity/timer boundaries, call `epic_status`, round-trip through
Temporal's actual converter, and render the resulting JSON document. They also
sample before page/cleanup awaits, cover successful and refused re-arms, replace
a prior removal with a fresh queue reading, decode a missing wire field, and
compare every non-ENQUEUED state's complete rendering byte-for-byte.

Pasted output excerpts:

```text
tests/test_258_us2_status_names_the_queue_state.py::test_poll_to_query_to_json_to_render[snapshot0-False-AWAITING_CHECKS] us2  ENQUEUED  attempt 1  factory/258/us2  queue: AWAITING_CHECKS
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_poll_to_query_to_json_to_render[snapshot1-True-MERGEABLE] us2  ENQUEUED  attempt 1  factory/258/us2  queue: MERGEABLE
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_poll_to_query_to_json_to_render[snapshot2-False-armed] us2  ENQUEUED  attempt 1  factory/258/us2  queue: armed
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_poll_to_query_to_json_to_render[snapshot3-True-re-armed once] us2  ENQUEUED  attempt 1  factory/258/us2  queue: re-armed once
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_removal_is_visible_before_the_route_replaces_it[RemovedFromMergeQueueEvent-manual-None-False] us2  ENQUEUED  attempt 1  factory/258/us2  queue: removed (manual)
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_removal_is_visible_before_the_route_replaces_it[RemovedFromMergeQueueEvent-failed_checks-None-False] us2  ENQUEUED  attempt 1  factory/258/us2  queue: removed (failed_checks)
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_removal_is_visible_before_the_route_replaces_it[RemovedFromMergeQueueEvent-GitHub's Unknown Reason: EXACT-None-True] us2  ENQUEUED  attempt 1  factory/258/us2  queue: removed (GitHub's Unknown Reason: EXACT)
PASSED
tests/test_258_us2_status_names_the_queue_state.py::test_older_payload_defaults_and_missing_field_renders_the_original_line older worker: us2  ENQUEUED  attempt 1  factory/258/us2
PASSED
============================= 70 passed in 14.29s ==============================
```

Full development logs are outside the patch in `.cache/258-us2/`.

## Preserve the workflow import contract

The first full gate found one failure: the existing forge-landing test pins
the workflow's classifier import set. Its raw aggregate was:

```text
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'call-failed:tests/test_forge_landing.py::test_the_epic_workflow_imports_and_calls_exactly_what_it_did']"]}
```

The extra `QueueDecision` import was removed. The status reading now uses the
same non-`QueueOutcome` result distinction already used by the poller. No guard
or existing test was edited. The development check was rerun with that guard:

`uv run pytest -q tests/test_258_us2_status_names_the_queue_state.py tests/test_ergane_build.py tests/test_forge_landing.py`

```text
============================= 77 passed in 13.79s ==============================
```
