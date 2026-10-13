# US1 storage and lifecycle evidence

Frozen assignment base: `a0dd9bcd0a784f07f4a1a1200c4c77658b1c0d38`.
Reviewed plan source: `45fb9089beb4a9e239853a9c84685538295c28c6`.
Symbols resolved in the assignment tree: `BwrapBackend`,
`SharedAttemptPolicy.run_attempt`, `SharedAttemptPolicy._finalize_current`,
`BwrapGateExecutor`, `build_confinement_profile`, `resolve_state_home`.

Original contracts retained: environment allowlists, PID namespace and
parent-death flags, read-only parents, writable worktree/Git plumbing,
toolchain/interpreter/resolver/cache mounts, credential-owner negative overlay,
gate HOME negative overlay, deadline/process-group reaping, stdout/stderr/raw
transcript retention, exact confinement comparison, gate outcomes and diagnostic
artifacts. All existing test IDs and meaningful assertions remain required.
`tests/conftest.py`, manifests, routing, gate selection and deadlines are unchanged.
Independent judge, protected source/merge-group/push checks and factual
attestation remain external requirements. This work grants no activation.
