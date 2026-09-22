# US9 deployment identity evidence

## Source and commands

- Source revision: `aba1aad2a348eb02e51381fc00b0db6b764506f2`.
- Command: `uv run pytest tests/test_195_us9_deployment_identity.py -q`.
- Test-first result before the worker seam changed: `5 failed, 1 passed in
  1.07s`; the one passing test was the raw typed-object control that must
  already refuse at receipt validation.
- Command:
  `uv run pytest tests/test_195_us9_deployment_identity.py
  tests/test_worker_versioning.py
  tests/test_195_us4_builder_boundary.py
  tests/test_195_us7_activity_execution.py
  tests/test_195_us8_executable_identity.py -q`.
- Focused result: `47 passed in 3.79s`.
- Command:
  `env -i HOME=/tmp/us9-empty-home PATH=/usr/bin:/bin
  "$PWD/.venv/bin/python" -m pytest
  tests/test_195_us9_deployment_identity.py -q`.
- Isolated-HOME result: `6 passed in 0.56s`.
- Command: `uv run pytest -q`.
- Full gate result: `7422 passed, 58 skipped, 22 warnings in 849.88s
  (0:14:09)`. The logged Temporal client retries after the suite are teardown
  noise from test-owned servers; no deterministic test failed.

## Boot projection

`resolve_deployment_version` still produces the concrete
`temporalio.common.WorkerDeploymentVersion` used by registration. Worker boot
now resolves that object once into `_WORKER_DEPLOYMENT_VERSION`; registration
keeps the typed object, while `_worker_deployment_identity` projects it to the
exact canonical scalar returned by `to_canonical_string()`. For the accepted
worker identity in the regression, the canonical value is
`ergane-worker.275c3fd1`; for the source revision used in the focused versioned
boot subprocess, it is `ergane-worker.aba1aad`.

`None` remains explicitly unavailable. A malformed concrete version with an
empty deployment or build name refuses as malformed; a non-SDK object with a
matching-looking canonical string refuses as unsupported. The projection has
no string coercion, generic JSON fallback, or receipt-schema relaxation.

## Activity boundary

The satisfied regression exercises the actual `run_agent_attempt` with
non-null frozen requirements, concrete SDK activity identity, and a real
temporary filesystem observation for both required tools. It uses the actual
receipt validator through delivery and persistence, then decodes the persisted
payload with `deserialize_receipt`. The receipt has one `deployment_identity`
source/value pair, all checks satisfied, and run id `run-123`; the fake adapter
is reached exactly once. Its usage-client seam is wired to refuse, proving the
path makes no provider or model call.

The negative mutation places the raw typed `WorkerDeploymentVersion` object
where the boot projection would place its scalar identity. Through the actual
activity boundary it fails with `builder readiness receipt is invalid`, leaves
the adapter count at zero, and writes no receipt.

## Preserved boundaries

The focused controls retain US4 mismatch and owner admission, US7 execution
provenance and cancellation/redelivery, US8 executable projection, unversioned
worker behavior, typed SDK registration, and no-retry handling. This story does
not activate scoring policy, add readback, or change the 205 forward-only
boundary. US5 must still be freshly derived only after this corrected worker is
accepted; US6 remains gated on US5.

## Candidate size

`git diff aba1aad --no-ext-diff | wc -c` reported `14393` bytes,
including implementation, tests, and this artifact. It is below the
65,536-byte refusal bound.
