# US1 evidence

- Base/head: `100a04ef04b271b8a3536bb3c97a570b7050b7a4` (checked-out base; changes are uncommitted in this node worktree).
- `uv run pytest -q tests/test_227_hosted_shadow_execution.py tests/test_220_shadow_workflow.py tests/test_220_aggregate_evidence.py tests/test_220_partition_execution.py tests/test_185_required_ci_headroom.py tests/test_229_planning_only_ci.py`: 139 passed (before the final frozen-event controls; those three controls then passed in isolation).
- Exact frozen-event controls for PR718, native merge-group and protected push executed the metadata step and offline assembler; each retained source and checkout identity in its own domain.
- New source-binding mutation controls were red while the archived policy accepted checkout substitution, then passed after exact event-source binding and parsed assembler-token validation were added.
- `actionlint 1.7.12` on the official Linux arm64 archive matched SHA-256 `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`; `.cache/actionlint/actionlint -shellcheck= -pyflakes= .github/workflows/test.yml` exited 0.
- `uv run pytest -q`: 8143 passed, 58 skipped in 1392.98s.
- Full gate after the final test-only additions: `uv run pytest -q` 8146 passed, 58 skipped in 1384.73s.
- Exact output preflight: PASS with 74,000 bytes against the 98,304-byte limit.

## Current file hashes

```text
e06749c81b4c8ed4ae28b1f981b50ea5a1be306b39813cf23d1519771b1099ab  .github/workflows/test.yml
176d1ea7b6abc4bbc6405113cadb46cde71d6d73c8c52f2caa73ba3891ea37a6  scripts/ci_evidence/aggregate.py
972245b538374c4e73222883e20098a5bd448fca951d806c806d6c33a76864a7  scripts/ci_evidence/shadow_manifest.py
ba2ba2a9581904f72b8ab47bc23f67137e637398bbba444e358f073e56575801  tests/test_227_hosted_shadow_execution.py
85b707822d8f57f52c77aa446c7ebd3ecb5c818bbe9c8f6cdbb9132feb3c6e7c  tests/test_220_shadow_workflow.py
7137e3ce15f89711f2e861dc85711098b93ed7e54dc0ab299c32be221cb5920b  docs/ci/hosted-qualification.md
```
