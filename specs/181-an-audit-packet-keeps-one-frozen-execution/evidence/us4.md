# US4 verification evidence

- Failing T014 and T015 controls were committed before the target-qualified join.
- `uv run pytest -q tests/test_181_us4_selected_launch.py`: 6 passed.
- `uv run pytest -q tests/test_attestation_archive.py`: 10 passed.
- Twelve `tests/test_attestation_*.py` modules: 76 passed, 2 warnings.
- Declared full gate `uv run pytest -q`: 6842 passed, 58 skipped in 755.05s.
