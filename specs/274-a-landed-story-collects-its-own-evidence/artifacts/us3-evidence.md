# US3 evidence: landed CI intake

## Initial failing control (T014, retained from the original attempt)

The control seeded a launched subject and a FakeForge with successful runs and
an `attestation-rustfmt` artifact, expecting its JSON attached as `code_quality`.
Before production edits at base `40e11d7`, it failed:

```
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py
tests/test_274_us3_a_landed_story_collects_its_evidence.py:17: in <module>
    from factory.attestation.intake import IntakeResult, IntakeUnfinished, collect_landed_evidence
E   ModuleNotFoundError: No module named 'factory.attestation.intake'
ERROR tests/test_274_us3_a_landed_story_collects_its_evidence.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.07s ===============================
```

## Additional controls before fixes

The new revision test exposed that only the first artifact was searched:

```text
________ test_the_tested_commit_can_be_in_a_later_artifact[tested_sha] _________
>       assert {r.tested_revision for r in attached(journal).values() if r.relationship == "branch"} == {TESTED}
E       AssertionError: assert {'proposal-77...bbbbbbbbbbbb'} == {'ddddddddddd...dddddddddddd'}
E         Extra items in the left set:
E         'proposal-77-merge@bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
E         Extra items in the right set:
E         'dddddddddddddddddddddddddddddddddddddddd'
```

The same red run caught unsafe JSON supplying revisions (links, linked
directories and oversized files), and validation reporting later rules first:

```text
E       AssertionError: Regex pattern did not match.
E         Expected regex: 'packet_intake_value'
E         Actual message: 'ergane.yaml: [packet] packet_packet_intake_rule: each packet intake rule must be a mapping with exactly the keys artifact, files and category'
```

CLI controls, written before their fixes:

```text
FAILED tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_intake_resolves_a_relative_target_repo
FAILED tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_intake_prints_each_story_even_when_a_run_is_unfinished
======================= 2 failed, 50 deselected in 0.29s =======================
```

After fixes, the complete new story suite:

```text
============================== 52 passed in 3.18s ==============================
```

## Development command (T020)

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py tests/test_attestation_policy.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_ci_examples.py tests/test_attestation_cli.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_interpreter.py tests/test_120_rewrite_carries_forward.py tests/test_forge_seam.py tests/test_final_sweep.py
================= 1285 passed, 1 warning in 118.28s (0:01:58) ==================
```

The eleven existing modules in this command are unedited from `40e11d7`.
They cover packet policy positional compatibility, attachments, native packet
lifecycle, documented manifests, existing CLI verbs, worker registration,
payload defaults, epic interpretation, v2 manifest keys, forge seam and source
sweeps. The new module covers all US3 scenarios, using the real journal and
FakeForge; epic tests use the unchanged interpreter's `run_epic` and packet
activity stubs registered by name. No test uses a live forge.

## Prior gate failures

Attempt 3 timed out while a roadmap child could not decode `PacketPolicy`:

```text
TypeError: Failed converting field packet_policy on dataclass <class 'factory.workgraph.workflow.EpicInput'>
NameError: name 'IntakeRule' is not defined
```

The nested annotation is now bound where `IntakeRule` exists, before child
argument decoding in an otherwise empty workflow sandbox. The new sandbox
regression control and this unchanged suite cover that path:

```text
$ uv run pytest -q tests/test_roadmap_failure_notifications.py
============================== 13 passed in 3.12s ==============================
```

Attempt 4's record reports an unexpected warning count in an unchanged test:

```text
_________ test_legacy_only_root_reads_factory_doctor_db_and_warns_once _________
>       assert len(warning_record) == 1
E       assert 3 == 1
E        +  where 3 = len(WarningsChecker(record=True))
```

This attempt's focused reproduction, keeping those suites unedited:

```text
$ uv run pytest -q tests/test_roadmap_scheduler.py tests/test_runtime_root.py tests/test_runtime_root_findings.py
======================== 55 passed, 2 warnings in 6.23s ========================
```

That warning-count failure was not reproduced or claimed fixed. Its record
does not identify the two extra warnings. No unrelated code or test was changed.

The factory runs unchanged declared gates and independent verification after
handoff, per the implementer instruction. Neither the declared complete gate
nor `ergane` was run here. Output size is estimated only with raw `git diff`;
the factory supplies the authoritative size/hygiene measurement (D-081).
