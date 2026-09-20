# US1 runtime-binding handoff evidence

- Source revision: `ced0c3fb5ce92302eb5827f44ee0d048c1eb4566`.
- Factored selector: `factory/workgraph/worktree.py` `resolve_runtime_root`; the creating wrapper retains the existing return triple, directory warnings and default creation.
- Projection: `factory/supervision/runtime_bindings.py`; the distinct root, ledger, verification, packet and launch-journal fields use the actual default constants and modern-over-legacy selectors. Relative runtime, store and packet overrides resolve against the declared host cwd.
- Active CLI duplicate control: `factory/cli/nouns/build.py` `_verification_store_path` was compared with the projection after setting the modern verification override.
- Packet caller control: `FinalizeAttemptPacketInput.root` and the existing `journal_path()` derivation were compared with the projection for relative host values.
- Expected-binding control: a declared ledger path that differed from the observed ledger produced one named `ledger` mismatch.

## Commands and exact terminal summaries

```text
$ uv run pytest -q tests/test_201_us1_runtime_bindings.py tests/test_runtime_root.py tests/test_env_rename.py
30 passed, 5 warnings in 0.27s

$ uv run pytest -q
7048 passed, 58 skipped, 24 warnings in 840.94s (0:14:00)
```

## Filesystem controls

- Absent-root control: `_tree_identity(tmp_path)` was captured before projection and asserted equal afterward; the absent `.ergane/` and `.factory/` directories remained absent.
- Competing-root control: `.factory/ledger.db`, `.ergane/verification.db`, and their directory metadata were captured before projection and asserted equal afterward; `.ergane/` won and `.factory/` was left in place.
- Store control: four independently selected ledger, verification, packet and launch-journal paths remained distinct, and projection left the temporary tree identity unchanged.
- Relative-override control: the CLI process cwd was distinct from the observed host cwd; projection reported `worker-host/runtime`, `worker-host/ledger.db`, `worker-host/verification.db`, `worker-host/packet-evidence/attestation/packets` and `worker-host/attestation.db`, and left the CLI packet directory absent.
- Negative control: after projection observed the absent root, `resolve_factory_root()` still created `.ergane/` and returned `RuntimeRootChoice.NEW`.
- Story diff size from `4b12dd1`: 25,327 bytes before this evidence update.
