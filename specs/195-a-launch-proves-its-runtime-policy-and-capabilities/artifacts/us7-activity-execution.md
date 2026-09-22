# US7 activity execution evidence

## Source and commands

- Source revision: `6f6ce13150e91f921eff953bc37226275b829e0e`.
- SDK: `temporalio 1.31.0`.
- Command: `uv run pytest tests/test_195_us7_activity_execution.py -q`.
- Initial result: `6 failed, 1 passed in 0.54s`; production read the absent
  `Info.run_id` alias and refused every concrete activity shape before the
  adapter.
- Corrected focused result: `8 passed in 0.26s`.
- Command: `uv run pytest tests/test_195_us7_activity_execution.py
  tests/test_195_us4_builder_boundary.py -q`.
- Combined US4/US7 result: `17 passed in 0.68s`.
- Command: `uv run pytest -q`.
- Handoff result: `7408 passed, 58 skipped in 839.38s`.

## Concrete SDK shape

The fixture derives `activity.Info` from
`temporalio.testing.ActivityEnvironment.default_info`, then replaces only
`attempt`, `activity_id`, `workflow_id` and `workflow_run_id`. It asserts that
the instance is the concrete SDK `Info`, that `workflow_run_id` is a declared
field, and that `run_id` is absent from that contract.

Outside Temporal, the explicit unit-test fallback is retained: the readiness
receipt records `workflow_id="activity"`, the deterministic session id, and
node delivery `1`, then the selected adapter runs.

## Exact receipt identity

The satisfied activity fixture observed the selected adapter once and captured
an execution receipt with:

- `invocation_id`: `invocation`
- `workflow_id`: `workflow-1`
- `run_id`: `run-123`
- `node_id`: `activity-1`
- `activity_delivery_id`: `1`

The redelivery control captured `run-first`/delivery `1` and
`run-second`/delivery `2`, with distinct receipt identities.

## Candidate size

`git diff | wc -c` after intent-to-add was `16343` bytes, including the code,
regression test, and this artifact; it is below the 65,536-byte refusal bound.

## Negative controls

- A concrete `Info` with `workflow_run_id=None` refuses with
  `builder readiness refused before adapter launch: activity workflow run id is
  unavailable`; the adapter count remains zero, the missing receipt is never
  recorded, and the agent session id is not substituted.
- A concrete `Info` without workflow-run provenance fails the SDK-contract
  regression because the fixture also proves `run_id` is absent; the same test
  fails the nonexistent production alias.
- A configuration mismatch on delivery `2` persists the mismatch receipt, then
  raises `BUILDER_READINESS_REFUSAL` without starting the adapter.
- A cancelled delivery raises Temporal `CancelledError` carrying the killed
  adapter result; the satisfied receipt already recorded the exact workflow run
  identity before cancellation.
- The landed US4 workflow mismatch regression continues to prove salvage,
  teardown, no verification record, no retry, and no escalation.
