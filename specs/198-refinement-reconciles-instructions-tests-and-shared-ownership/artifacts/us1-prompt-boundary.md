# US1 prompt-boundary evidence

Source revision: `4474d546429506b8b0c68ec83308cba2c64da060`

## Negative control

```text
$ uv run pytest -q tests/test_198_us1_testing_brief.py::test_outer_loop_retains_independent_verdict_and_evidence_dependencies
tests/test_198_us1_testing_brief.py::test_outer_loop_retains_independent_verdict_and_evidence_dependencies PASSED [100%]
============================== 1 passed in 0.10s ===============================
```

The control asserts that `required merge-group checks`, `judge evidence`,
`report of success`, and `do not weaken tests` remain explicit in the outer loop.
It also asserts the unchanged anti-weakening language.

## Integration

The focused prompt suite exercised the real assembly caller seam with
`FakeAdapter`; it asserted the adapter received the assembled prompt and that
the task slice, operator answer, and prior-attempt evidence retained their
verbatim markers. No provider or adapter backend was invoked.

## Focused prompt suite

```text
$ uv run pytest -q tests/test_198_us1_testing_brief.py tests/test_prompt.py tests/test_prompt_assembly.py tests/test_prompt_output_check.py
56 passed, 1 warning in 0.54s
```

Relevant test outcome:

```text
tests/test_198_us1_testing_brief.py::test_real_caller_passes_complete_prompt_to_a_fake_adapter PASSED [  8%]
```

## Complete declared handoff gate

```text
$ uv run pytest -q
========== 7039 passed, 58 skipped, 22 warnings in 851.39s (0:14:11) ===========
```

After pytest exited `0`, its worker-cleanup process emitted Temporal retry
warnings for unavailable local addresses at `127.0.0.1:36807` and
`127.0.0.1:37089`; they did not change the gate result. The run was intentionally
live-tier-free, so proxy, Telegram, Temporal, forge, memory, and operator-store
effects remained denied.
