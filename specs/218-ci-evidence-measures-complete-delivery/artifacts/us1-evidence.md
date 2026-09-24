# US1 evidence

## Environment

- Revision: `f15cad77acfe091ab693ce2a5d18601b4b1d084e`
- Working tree: clean except for this story's new files.
- Declared gate: `uv run pytest -q`; workflow, manifest, gates, test policy, installed CLI and dependency declarations were not changed.

## Focused development check

Command: `uv run pytest -q tests/test_218_serial_evidence.py`

Exit status: `0`

```text
============================== 4 passed in 1.90s ===============================
```

## Preserved corpus control

Command: `uv run pytest -q tests/test_133_us4_corpus_parity.py`

Exit status: `0`

```text
================== 4 passed, 5 warnings in 109.59s (0:01:49) ===================
```

## Complete declared gate

Command: `uv run pytest -q`

Exit status: `0`

```text
========== 7453 passed, 58 skipped, 21 warnings in 853.28s (0:14:13) ===========
```

## Static controls

- `uv run python -m py_compile scripts/ci_evidence/pytest_record.py scripts/ci_evidence/record_serial.py`: exit `0`.
- `git diff --check`: exit `0`, no output.
- New patch bytes: `36892` total (`5014` plugin, `16845` wrapper, `12707` tests, `2326` evidence), before any post-check mutation.

## Artifact hashes

```text
03ae852f9addc44430bf9c92a3120d55cff985a344fbaca649a4035adacf04fd  scripts/ci_evidence/pytest_record.py
2a1ebc53c2afff0d10b34f99c0839451bbd741ff84aa13f49b47dea97f35e871  scripts/ci_evidence/record_serial.py
96ec69a3868a1e8f90b928adff0b959d0b57fd5964bf2e46969a9a890e6b54dc  tests/test_218_serial_evidence.py
1d87cc87bf9006a27b8289bc63ba16cd0dba6c1a205ab0f953a0b6c25a21b42e  focused-output-full-log
45d5b8d51a5f1f1102a4ab55a9dc01cdbfc0b9b53d3b5734f9b014d0c46f2015  preserved-output-full-log
69f3d236e115560c29bef664457e8b072516b1b829c369b81254176b0aa40201  full-gate-output-full-log
```

Full command output is outside the judged diff. The independent pipeline remains a post-stop verification obligation and was not substituted for by this evidence.
