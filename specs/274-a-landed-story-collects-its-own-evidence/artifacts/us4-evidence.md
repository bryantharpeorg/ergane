# US4 evidence: a landed spec gets its rollup

Output pasted from the runs, not described. `ergane` was not run at any
point (D-081); its output-size check was not run either, and the factory's
native check is the only measurement.

## 1. The control, failing on the unchanged base (T021)

`tests/test_274_us4_a_landed_spec_gets_its_rollup.py` was written first and
run at base `b7035f3`, before any production file was edited. All eight
scenarios failed, each for a missing piece of the story:

```
============================== 8 failed in 0.61s ===============================
E   ModuleNotFoundError: No module named 'factory.attestation.spec_rollup'   (US4-S1, S2, S3, S4, S5)
E   AssertionError: assert [] == [('001-alpha', '/srv/factory/targets/library')]   (US4-S6: the roadmap never ran the rollup)
E   ImportError: cannot import name 'SpecRollupInput' from 'factory.activities.roadmap_activities'   (US4-S7)
E   argparse.ArgumentError: ambiguous option: --spec could match --spec-name, --spec-revision, --spec-fingerprint   (US4-S8)
```

The last line is the base's refusal of `rollup --spec` itself: the option did
not exist. `SpecRollupInput` is the activity's input, which the activity test
imports at module scope so that Temporal can resolve the stub's type hints.

## 2. The development command, passing (T026)

The command from `plan.md`, run unedited with every listed existing suite
unedited:

```
$ uv run pytest -q tests/test_274_us4_a_landed_spec_gets_its_rollup.py tests/test_attestation_rollup.py tests/test_attestation_cli.py tests/test_roadmap_scheduler.py tests/test_attestation_policy.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
============================ 1128 passed in 20.53s =============================
```

| Module | Covers |
| --- | --- |
| `test_274_us4_a_landed_spec_gets_its_rollup.py` (new, 10 tests) | US4-S1 to US4-S8 |
| `test_attestation_rollup.py` | rollup resolution, exclusion and verification unchanged (FR-021) |
| `test_attestation_cli.py` | `rollup --input` and the other attestation verbs as before (FR-024) |
| `test_roadmap_scheduler.py` | scheduling, reaping and landed status unchanged with packets off (FR-023) |
| `test_attestation_policy.py` | a roadmap dispatched with packets on still completes and freezes the policy |
| `test_worker.py` | every invoked and declared activity is registered once (FR-022) |
| `test_temporal_payload_shape.py` | every new payload field has a default (FR-022) |
| `test_final_sweep.py` | no enforcement word is spelled under `factory/` |

No existing test module is edited; the new module is the only test change.

## 3. Two things worth knowing

**The rollup's failure changes nothing.** In the roadmap test the activity is
stubbed by name, once to write and once to refuse. A spec that depends on the
landed one is dispatched in the same order whether the rollup was written,
refused or off, so the landing survived continue-as-new in every case. The
rollup runs once for each landed spec. A child that finished without landing
is not rolled up, though its dispatch had packets on. `test_attestation_policy`
exercises this without the stub: on a worker that does not register the
activity, the roadmap records
`roll_up_landed_spec(001-alpha) failed: Activity function roll_up_landed_spec
... is not registered on this worker` through its existing failure channel,
and still reports the spec landed.

**`roll_up_spec` returns both the resolved rollup and its export.** The plan
names `SpecExportResult` as its return. `rollup --spec` prints the same
summary as `--input`, which is built from the resolved rollup, and that
cannot be read back out of an export result. Returning both from one reading
keeps the printed summary describing exactly the archive beside it.
