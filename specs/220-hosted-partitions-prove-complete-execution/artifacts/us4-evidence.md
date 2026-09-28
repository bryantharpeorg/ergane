# US4 evidence

- Frozen base: `f300b2fe1bd479bbddb7cbd1ab1b6bc4d0f56969`.
- Source SHA256s: workflow `1aafa6a26f94766e08d7c7ae6fb27725e7c8892dd0fe2e4f865efa63d8f5a27c`; policy test `9645f868b9bfcd0e7841f73eab6475282c2a9404245bf315619ee964388b5465`; shadow test `e21593feba1c56e3f0840c5f05c812bfd1cf541b8ee788329f305e2227ed1edb`; decisions `e292464fe3c1e5eec8e8eba4f1d2501cb72133a4c81b950ed6eafcebf50e1928`; handoff `2df2348efae84ea7bb9ac5bc3536bc11bb6682df769e76edc20f4ac12696399e`.
- Command: `uv run pytest -q tests/test_220_shadow_workflow.py tests/test_185_required_ci_headroom.py`; output `20 passed`; exit `0`.
- Command: `uv run pytest -q`; output `8063 passed, 58 skipped in 1325.86s (0:22:05)`; exit `0`.
- Command: `ergane check output . --base-ref f300b2fe1bd479bbddb7cbd1ab1b6bc4d0f56969 --write-scope worktree --diff-size-limit 98304`; output `PASS`, `patch_bytes: 35435`; exit `0`.
- Hosted qualification remains post-return. The shadow aggregate and its timing are qualification evidence only.
