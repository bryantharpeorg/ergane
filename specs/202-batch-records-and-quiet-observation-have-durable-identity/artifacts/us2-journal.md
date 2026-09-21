# US2 action journal evidence

Source revision at verification: `7fbb9507d9d90f1c8f9d6a498e29f9ff5c6d9a1f`.

## Focused checks

Command: `uv run pytest tests/test_202_us2_action_journal.py tests/test_201_us2_receipt_provenance.py tests/test_attestation_identity.py -q`

Result: `22 passed, 1 warning in 8.63s` (13 US2 tests, 5 201-US2 receipt tests, 4 attestation identity tests).

Exact durable outcome ordering:

- First effect: `recorded`, `authorized`, `started`, `completed`; fake consumer execute calls: 1; reconcile calls: 0.
- Lost acknowledgement: `recorded`, `authorized`, `started`, `outcome_unknown`; recovery appends `outcome_unknown`; execute calls remain 1; reconcile calls: 1.
- Crash after the physical effect: the completed outcome write fails; recovery appends `outcome_unknown`; execute calls remain 1; reconcile calls: 1.
- Confirmed-not-started recovery: `recorded`, `authorized`, `started`, `outcome_unknown`, `confirmed_not_started`, `completed`; first fake execute calls: 1; recovery fake execute calls: 1; reconcile calls: 1.

Negative controls:

- A stale mandate generation refuses before intent persistence; no physical effect.
- Wrong target, denied authority, wrong action kind, changed consumer identity, and unknown future action kind all refuse without a physical effect.
- Reusing `effect_id` with a different exact identity refuses immutably.
- Reusing the exact request identity with a new `effect_id` refuses.
- A 70,000-byte parameter record exceeds the 64 KiB bound and writes no journal.
- Read-only access after dropping a journal table reports the absent table, preserves the other table's rows, and creates nothing.

## Handoff gate

Command: `uv run pytest -q`

Result: `7277 passed, 58 skipped, 21 warnings in 846.00s (0:14:05)`.

The warnings were the suite's existing Temporal workflow-import and environment warnings; all deterministic gates passed. Live tiers did not run because their declared environment was absent.
