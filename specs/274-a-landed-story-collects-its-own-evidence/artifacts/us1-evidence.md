# US1 evidence: a packet is right when it is made again

Output pasted from the runs, not described. `ergane` was not run at any
point (plan trap 14); its own output-size check was not run either, and the
factory's native check is the only measurement.

## 1. The control, failing on the unchanged base (T001)

`tests/test_274_us1_a_packet_is_right_when_made_again.py` was written first
and run against a clean export of base `e090819`, outside this worktree.

As the base stands, the module does not import: `latest_launch` and
`packet_chain_head` do not exist.

```
$ python -m pytest -q tests/test_274_us1_a_packet_is_right_when_made_again.py
E   ImportError: cannot import name 'packet_chain_head' from 'factory.attestation.archive'
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.09s ===============================
```

A collection error hides which scenarios fail for their own reason, so the
same module was run once more with only those two names stubbed to the base's
own behaviour (`latest_launch`: the first launch by `launch_ordinal`;
`packet_chain_head`: the greatest revision). Nothing else was stubbed. The
stub script lived outside the worktree and is not part of the change.

```
FAILED ...::test_usage_is_read_from_the_ledger_in_the_root
E       assert (0 == 1)
E        +  where 0 = len([])
FAILED ...::test_a_usage_db_in_the_root_is_not_read
E       AssertionError: assert ['- {&#x27;ke...#x27;: 0.01}'] == []
FAILED ...::test_usage_without_a_root_ledger_comes_from_the_named_one[ERGANE_LEDGER_PATH]
E       assert (0 == 1)
FAILED ...::test_usage_without_a_root_ledger_comes_from_the_named_one[FACTORY_LEDGER_PATH]
E       assert (0 == 1)
FAILED ...::test_latest_launch_is_the_one_recorded_last_across_epic_runs[a-1-b-1]
E       AssertionError: assert ('a-1', 'rev-a', 'run-1') == ('b-1', 'rev-b', 'run-2')
FAILED ...::test_an_attachment_accepts_every_revision_a_launch_recorded
E               ValueError: subject revision mismatch: rev-b
FAILED ...::test_a_repeated_delivery_is_a_no_op_or_a_metadata_conflict[changes0]
E       Failed: DID NOT RAISE ValueError
FAILED ...::test_a_repeated_delivery_is_a_no_op_or_a_metadata_conflict[changes1]
E       Failed: DID NOT RAISE ValueError
FAILED ...::test_a_repeated_delivery_is_a_no_op_or_a_metadata_conflict[changes2]
E       Failed: DID NOT RAISE ValueError
FAILED ...::test_a_repeated_delivery_is_a_no_op_or_a_metadata_conflict[changes3]
E       Failed: DID NOT RAISE ValueError
FAILED ...::test_a_packet_exported_after_a_relaunch_carries_the_latest_spec_identity
E       AssertionError: assert 'rev-a' == 'rev-b'
FAILED ...::test_the_predecessor_is_the_chain_end_not_the_greatest_revision
E       AssertionError: assert 'cccccccccccc...ccccccccccccc' == 'bbbbbbbbbbbb...bbbbbbbbbbbbb'
FAILED ...::test_a_forked_chain_names_the_longer_end_then_the_greater_revision[longer-chain]
========================= 13 failed, 3 passed in 1.39s =========================
```

The three that pass on the base are behaviours the story preserves, not
defects: the ordering where the later launch also sorts last, a fork broken
by the greater revision, and an export that matches an existing packet.

## 2. The development command, passing (T007)

The command from `plan.md`, unedited, against the finished change:

```
$ uv run pytest -q tests/test_274_us1_a_packet_is_right_when_made_again.py tests/test_attestation_archive.py tests/test_181_us4_selected_launch.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_judge_history.py tests/test_attestation_usage.py tests/test_attestation_rollup.py tests/test_attestation_identity.py tests/test_attestation_report.py tests/test_attestation_cli.py tests/test_239_recorded_persona_snapshot.py tests/test_subscription_judge_workflow.py tests/test_final_sweep.py
================= 1036 passed, 20 warnings in 69.70s (0:01:09) =================
```

What the run covers:

| Module | What it proves here |
| --- | --- |
| `test_274_us1_a_packet_is_right_when_made_again.py` | Scenarios 1 to 9 (16 tests). |
| `test_attestation_archive.py`, `test_181_us4_selected_launch.py` | The two renamed fixtures: usage is found in `ledger.db`, every assertion unchanged. |
| `test_attestation_attachments.py` | An exact repeat is still a no-op, and byte conflicts, subject refusals and concurrent submissions behave as before. |
| `test_attestation_lifecycle.py` | Native packet collection and finalization around a node's end are unchanged. |
| `test_attestation_judge_history.py`, `test_239_recorded_persona_snapshot.py`, `test_subscription_judge_workflow.py` | Usage still reaches a packet through `ERGANE_LEDGER_PATH`, including when it names `usage.db`. |
| `test_attestation_usage.py` | `read_usage_evidence` reads any named ledger as before. |
| `test_attestation_rollup.py` | Rollup resolution and nested-packet verification are unchanged. |
| `test_attestation_identity.py`, `test_attestation_report.py`, `test_attestation_cli.py` | Subject identity, the report and the attestation verbs are unchanged. |
| `test_final_sweep.py` | No enforcement word is spelled under `factory/`. |

The 16 other test modules that import `factory.attestation.archive`,
`attachments` or `journal` and are not in that list were also run, and
passed: `234 passed, 2 warnings in 24.80s`.

## 3. Citations

Each anchor this story uses was resolved by the symbol it names, in
`archive.py`, `attachments.py`, `journal.py`, `models.py`, `usage.py` and
`env.py`, and each was found. Line numbers were treated as hints only.
