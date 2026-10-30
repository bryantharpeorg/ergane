# US1 evidence

## Unchanged-base failing control

Production base: `4f3492d04256866281e16575dff185ce157db7ff`.
The test supplied the proposed context field through a namespace before the
payload field existed, so it reached the reservation rather than failing at
construction. Three charged slots were reserved first.

Command: `uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py`

```text
                if len(rows) >= policy["limit"]:
>                   raise AllowanceRefused("launch allowance exhausted; further builder launch refused")
E                   factory.workgraph.builder_allowance.AllowanceRefused: launch allowance exhausted; further builder launch refused

factory/workgraph/builder_allowance.py:277: AllowanceRefused
============================== 1 failed in 0.35s ===============================
```

## Passing development run

Command:

```sh
uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py tests/test_builder_launch_allowance.py tests/test_launch_is_not_an_attempt.py tests/test_answered_question_unparks_the_node.py tests/test_temporal_payload_shape.py
```

```text
============================= 301 passed in 12.40s =============================
```

This covers exhausted charged slots, per-question bounds (including a new
invocation and a redelivery), duplicate identities, strict damaged-state
refusals, unchanged old policy digests, the 32 KiB file bound, and real adapter
reservation before spawn with no refund on failure. Scripted subscription
contexts cover answered and expired questions, the verbatim exchange across a
pre-start failure, clearing after start, another question, plain launch retry
and conflict recovery. Existing regression files were left unedited.

Status from a JSON round trip of the workflow query:

```sh
uv run pytest -q -s tests/test_252_us1_answered_resume_is_not_charged.py::test_status_json_shows_launch_and_ladder_counts
```

```text
tests/test_252_us1_answered_resume_is_not_charged.py::test_status_json_shows_launch_and_ladder_counts us1  RUNNING  attempt 4  ladder 3  factory/252/us1
============================== 1 passed in 0.09s ===============================
```

Full logs are retained under ignored `.cache/us1/` outside the judged patch.
