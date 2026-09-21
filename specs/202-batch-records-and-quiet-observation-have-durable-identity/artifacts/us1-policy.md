# US1 batch policy evidence

- Checked source: `7cfa628139718fe79b13624b1f157d01c166c994`.
- Focused command: `uv run pytest -q tests/test_202_us1_batch_policy.py`
  - Result: `11 passed in 0.14s`.
- Handoff command: `uv run pytest -q`
  - Result: `7275 passed, 58 skipped in 853.79s (0:14:13)`.
- Runtime binding: `factory/supervision/runtime_bindings.py:project_runtime_bindings` supplies the explicit launch-journal path; reads are non-creating.
- Negative controls covered: oversized request, more than 256 selections, unsupported schema, duplicate spec identity, path traversal, stale/conflicting amendment, reused conflicting request, cross-host/project authority, wrong approved revision, untrusted authority prose, expired deadline, and absent/older batch tables.
- Read-only controls: absent stores and missing/older tables return named unavailable results without creating the database or tables.
