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
