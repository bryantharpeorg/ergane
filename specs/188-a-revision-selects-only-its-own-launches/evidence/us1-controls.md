# US1 observed red/green

## T001–T002 red

Command:

```sh
uv run pytest -q tests/test_188_us1_revision_filtering.py::test_show_subject_filters_revisions_within_one_exact_subject
```

Observed failure excerpt:

```text
FAILED tests/test_188_us1_revision_filtering.py::test_show_subject_filters_revisions_within_one_exact_subject
E assert ['launch-one', 'launch-two', 'launch-three'] == ['launch-one', 'launch-two']
E Left contains one more item: 'launch-three'
```

## T005 focused green

Command:

```sh
uv run pytest -q tests/test_134_*.py tests/test_181_*.py tests/test_attestation_*.py tests/test_188_us1_revision_filtering.py
```

Observed tail:

```text
224 passed, 3 warnings in 47.27s
```

## T006 declared full gate

Command:

```sh
uv run pytest -q
```

Observed tail:

```text
6845 passed, 58 skipped, 17 warnings in 759.71s (0:12:39)
```

## T006 judge-input bound

Assembled the complete story prompt with `factory.verify.judge.build_prompt`
against the attempt base `6e2ce7e`, the snapshot for `188:US1`, and the passing
declared `test` gate. Observed:

```text
diff_bytes=7776
judge_input_bytes=14284
judge_limit_bytes=65536
truncated_input=False
gates_shown=True
```
