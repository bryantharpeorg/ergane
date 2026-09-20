# US1 runtime-binding handoff evidence

- Source revision: `a56e14ee6c7ac072a1f64cb74c304df8c5fd6000` (before this evidence-only commit).
- Factored selector: `factory/workgraph/worktree.py` `resolve_runtime_root`; the creating wrapper retains the existing return triple, directory warnings and default creation.
- Projection: `factory/supervision/runtime_bindings.py`; the distinct root, ledger, verification, packet and launch-journal fields use the actual default constants and modern-over-legacy selectors.
- Active CLI duplicate control: `factory/cli/nouns/build.py` `_verification_store_path` was compared with the projection after setting the modern verification override.
- Expected-binding control: a declared ledger path that differed from the observed ledger produced one named `ledger` mismatch.

## Commands and exact terminal summaries

```text
$ uv run pytest -q tests/test_201_us1_runtime_bindings.py tests/test_runtime_root.py tests/test_env_rename.py
28 passed, 4 warnings in 0.25s

$ uv run pytest -q
7046 passed, 58 skipped, 24 warnings in 852.65s (0:14:12)
```

## Filesystem controls

- Absent-root control: `_tree_identity(tmp_path)` was captured before projection and asserted equal afterward; the absent `.ergane/` and `.factory/` directories remained absent.
- Competing-root control: `.factory/ledger.db`, `.ergane/verification.db`, and their directory metadata were captured before projection and asserted equal afterward; `.ergane/` won and `.factory/` was left in place.
- Store control: four independently selected ledger, verification, packet and launch-journal paths remained distinct, and projection left the temporary tree identity unchanged.
- Negative control: after projection observed the absent root, `resolve_factory_root()` still created `.ergane/` and returned `RuntimeRootChoice.NEW`.
