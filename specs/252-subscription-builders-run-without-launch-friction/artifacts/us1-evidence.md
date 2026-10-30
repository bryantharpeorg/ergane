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

## Handoff blocked by an undeclared test edit

Command: `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600`

The unchanged gate completed all 9,412 outcomes at implementation checkpoint
`8971bb6`: 9,355 passed, 56 skipped, one failed. All 57 new US1 cases passed.
The only failure is an existing exact-field contract whose expected set omits
the field US1 requires. Its file is outside US1's declared Writes list; it was
left untouched and a scope question was sent through the attempt archive.
No answer arrived within the bounded three-minute ferry window.

Raw failure excerpt:

```text
E       AssertionError: assert {'agent', 'at...me_path', ...} == {'agent', 'at...me_path', ...}
E         
E         Extra items in the left set:
E         'resumes_question'
E         Use -v to get more diff

tests/test_workgraph_models.py:576: AssertionError
```

Audited aggregate:

```text
aggregate status: FAIL
aggregate errors: ["worker 1: failed: ['exit-1', 'call-failed:tests/test_workgraph_models.py::test_the_attempt_context_carries_exactly_the_adapters_inputs']"]
outcome count: 9412
```

Raw partition summaries:

```text
worker-0 2768 passed, 20 skipped, 21 warnings in 787.28s (0:13:07)
worker-1 1 failed, 2705 passed, 22 skipped, 14 warnings in 869.96s (0:14:29)
worker-2 3608 passed, 2 skipped, 14 warnings in 1040.59s (0:17:20)
worker-3 274 passed, 12 skipped in 76.20s (0:01:16)
```

The proposed repair adds only `"resumes_question"` to the expected set in
`tests/test_workgraph_models.py::test_the_attempt_context_carries_exactly_the_adapters_inputs`,
preserving its exact equality check. It requires the Operator to extend US1's
write scope to that file, then a full unchanged handoff rerun. No test, gate or
acceptance requirement has been weakened to mask this refusal.
