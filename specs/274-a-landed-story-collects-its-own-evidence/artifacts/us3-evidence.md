# US3 evidence: a landed story collects its CI evidence

Output pasted from the runs, not described. `ergane` was not run at any point
(D-081); the intake verb is driven through `_intake_command` with an
`argparse.Namespace` (trap 14). The size figures below are raw `git diff`
estimates, never the factory's measurement.

## 1. The control, failing on the unchanged base (T014)

`tests/test_274_us3_a_landed_story_collects_its_evidence.py` was written first
and run at base `b7035f3`, before any production file was edited:

```
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py
tests/test_274_us3_a_landed_story_collects_its_evidence.py:22: in <module>
    from factory.attestation.intake import IntakeRule, IntakeUnfinished, collect_landed_evidence
E   ModuleNotFoundError: No module named 'factory.attestation.intake'
ERROR tests/test_274_us3_a_landed_story_collects_its_evidence.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.08s ===============================
```

The same base, asked directly for each symbol the story adds:

```
ModuleNotFoundError: No module named 'factory.attestation.intake'
AttributeError: module 'factory.verify.models' has no attribute 'IntakeRule'
AttributeError: module 'factory.activities.attestation_activities' has no attribute 'collect_landed_evidence'. Did you mean: 'collect_packet_evidence'?
```

And the base's manifest reader on a `packet:` that declares `intake:`:

```
factory.verify.factory_yaml.FactoryConfigError: ergane.yaml: [packet] PacketPolicy.__init__() got an unexpected keyword argument 'intake'
```

## 2. The development command, passing (T020)

The command from `plan.md`, run unedited before the fix in
section 5. It passed, and said nothing about the defect: the module that hung
the gate is not among the twelve it lists. After the fix the same twelve
modules pass; section 5 gives those runs.

```
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py tests/test_attestation_policy.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_ci_examples.py tests/test_attestation_cli.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_interpreter.py tests/test_120_rewrite_carries_forward.py tests/test_forge_seam.py tests/test_final_sweep.py
================= 1287 passed, 1 warning in 121.64s (0:02:01) ==================
```

Per module, from the same run:

| Module | Result | Covers |
| --- | --- | --- |
| `test_274_us3_a_landed_story_collects_its_evidence.py` | 60 passed (61 after section 5's control was added) | US3-S1 to US3-S11 (new) |
| `test_attestation_policy.py` | 5 passed | the packet policy's positional shape and dispatch freezing |
| `test_attestation_attachments.py` | 5 passed | manifest policies still round-trip into attach |
| `test_attestation_lifecycle.py` | 14 passed | native packets at each node's end, with no intake rules |
| `test_attestation_ci_examples.py` | 2 passed | the documented packet manifest still parses |
| `test_attestation_cli.py` | 4 passed | the existing attestation verbs |
| `test_worker.py` | 9 passed | every invoked and declared activity is registered once |
| `test_temporal_payload_shape.py` | 176 passed | every new payload field has a default |
| `test_interpreter.py` | 101 passed | epic completion without intake rules |
| `test_120_rewrite_carries_forward.py` | 21 passed | the v2 key list; `intake` is nested inside `packet` |
| `test_forge_seam.py` | 13 passed | the seam's operations are those US2 declared |
| `test_final_sweep.py` | 877 passed | no enforcement word under `factory/` |

The eleven existing modules are byte-identical to base `b7035f3`.

## 3. Where this story departs from the plan, and what it does not prove

- **A killed epic runs no intake.** The plan places the call where a killed
  epic also reaches it; the spec's edge case says intake does not run there.
  The spec is followed: `_collect_landed_evidence` returns for a killed epic.
- **Not proved through the interpreter:** a killed epic that already holds a
  `MERGED` story running no intake. That scenario did not complete in the
  scripted world with packets off, so none of this story's code is in its way.
  The kill test kills before any story merges.
- **A forge that cannot report the landed change is a refusal for that story**
  (`ForgeError` from `landed_change_runs`), so a back-fill reports it and goes
  on to the next story. The plan names only the three refusals of FR-012.
- **A file is named for a job, and claims that job's conclusion, when the file's
  stem is the job's name.** The plan says "the job's conclusion, else the run's"
  and does not say how a file maps to a job.
- **A skipped file is reported as `<side>: <artifact>/<member> <cause>`.** The
  walk never enters a linked folder, and reports it as a link. The "resolves
  outside" guard is tested on the function that applies it, not through a
  walk.
- **A `tested_sha` is read only under the key `tested_sha` or `commit_sha`, at
  any depth.** A 40-hex value under another key is not a revision.
- **If a re-export fails, deliveries already attached stay in the journal with
  no packet recorded for them.** The story's native packet is unchanged, and a
  later back-fill records the packet.
- **The back-fill resolves the forge after reading the landed stories**, so a
  spec with none makes no call to the forge.

## 4. Size

`git diff b7035f3 | wc -c` gives about 93,000 bytes: an estimate, never the
factory's measurement, against a 98,304-byte ceiling. That is close to the
ceiling. The test module is the largest file. No test or control was removed
or shortened to make room; section 5 adds one control, a five-line fix and
this account.

## 5. The first attempt's gate hung, and what fixed it

The first attempt's `test` gate was cancelled after its full hour
(`{"status": "FAIL", "errors": ["supervisor cancelled or cancellation
evidence absent"]}`). That was not a cancelled run. Its worker 2 stopped at 88%
on `tests/test_roadmap_failure_notifications.py::test_clean_run_under_sandbox_with_prior_failure_reaches_completed`
and recorded nothing for the remaining 53 minutes. Its event log shows every
one of this story's 60 tests passed and no test failed.

The hang is this story's. A sandboxed roadmap hands a child its `packet_policy`,
and the SDK resolves `PacketPolicy`'s annotations to decode it. `intake` is the
policy's first annotation naming a class from its own module, and the workflow
module takes `PacketPolicy` from outside the workflow sandbox, so the module is
not in the sandbox's module table:

```
Failed converting field packet_policy on dataclass <class 'factory.workgraph.workflow.EpicInput'>
NameError: name 'IntakeRule' is not defined
```

The child never starts, and the roadmap waits for it.

- **Control first.** `test_a_policy_with_intake_rules_decodes_where_its_module_is_not_registered`
  encodes a policy with rules, removes the module from the module table and
  decodes it with the SDK's own converter. On the unchanged module:
  `1 failed in 0.17s`, with `NameError: name 'IntakeRule' is not defined`.
- **Fix.** `factory/verify/models.py` stores the `intake` annotation as the
  resolved type, `tuple[IntakeRule, ...]`, which needs no lookup. The field
  stays last and its default stays empty.
- **Proof.** The control passes, and the test that hung passes:

```
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_a_policy_with_intake_rules_decodes_where_its_module_is_not_registered
============================== 1 passed in 0.09s ===============================
$ uv run pytest -q tests/test_roadmap_failure_notifications.py::test_clean_run_under_sandbox_with_prior_failure_reaches_completed
============================== 1 passed in 0.39s ===============================
$ uv run pytest -q tests/test_roadmap_failure_notifications.py
============================== 13 passed in 3.13s ===============================
```

The plan's development command, run unedited as one command on the commit
that carries the fix:

```
================= 1288 passed, 1 warning in 122.10s (0:02:02) ==================
```

That is the twelve listed modules: 1287 before the fix, plus the control above.
Two roadmap modules the plan does not list were also run, unedited, in groups
that together cover those twelve and the two. The last line of each group:

```
============================ 1133 passed in 20.43s =============================
======================== 141 passed in 87.04s (0:01:27) =========================
============================== 13 passed in 3.13s ===============================
======================== 54 passed, 1 warning in 19.51s =========================
```

| Line | Modules run | Tests |
| --- | --- | --- |
| 1 | `test_274_us3_a_landed_story_collects_its_evidence`, `test_attestation_policy`, `test_attestation_attachments`, `test_temporal_payload_shape`, `test_worker`, `test_final_sweep` | 61 + 5 + 5 + 176 + 9 + 877 = 1133 |
| 2 | `test_roadmap_scheduler`, `test_interpreter` | 40 + 101 = 141 |
| 3 | `test_roadmap_failure_notifications` | 13 |
| 4 | `test_attestation_lifecycle`, `test_attestation_ci_examples`, `test_attestation_cli`, `test_120_rewrite_carries_forward`, `test_forge_seam` | 14 + 2 + 4 + 21 + 13 = 54 |

That is 1341 passing tests, the number the fourteen modules collect, with
the story's module at 61 tests. The
per-module counts come from `pytest --collect-only` on the tree that carries
the control.
`test_roadmap_scheduler` and `test_roadmap_failure_notifications` are outside
this story's write scope and were not edited.

**Not proved:** the full `test` gate. It is the factory's to run after this
attempt stops.
