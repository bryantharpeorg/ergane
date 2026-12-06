# US2 evidence: scaffolds end a story at their development command

Base: `8d7885a1a01ee2db7750f51fa044e7964e35df65`. The output-size and hygiene
check is the factory's own (D-081); it was not run here.

## Current handoff: attempt 6

The current operator answer requires the diff to stay within US2's declared
files and leaves the release repair to separate work. Restored
`tests/test_doctor_scaffold.py` byte for byte to base and placed all sixteen
US2 cases at the plan's declared new-module path,
`tests/test_276_us2_scaffolds_end_at_the_development_command.py`.
The inherited test-placement approval and its timing-coverage diagnosis are
retained below as history; the final placement follows this attempt's
explicit declared-file instruction.

The demonstration test now compares literal UTF-8 bytes, independently
recovered from the frozen base; those bytes have the same previously recorded
SHA-256, `2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822`.
Boundary tests check the complete refusal list, with positive controls for
both `declared_gates` and `declared_pipeline`.

The exact development command from the plan passed on this final test and
implementation state:

```text
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 927 passed, 1 warning in 15.58s ========================
```

The warning is the existing `factory.yaml` deprecation from
`test_slice_coverage`. All seven existing modules in that command,
`factory/spec/refinement.py`, `.github/workflows/release.yml` and
`tests/test_release_path.py` match base byte for byte. The skill differs only
by the prescribed handoff bullet. No release retry, skip or expected failure
was added. The operator confirms the inherited release exit 141 is an
intermittent SIGPIPE that predates US2 and is assigned to separate work.
Earlier evidence also records a hosted-timing coverage failure with a new
module; no timing policy, history or gate was changed or run in this attempt.

The factory CLI and declared gates were not run. Verification is left to the
factory after stopping.

## Original T006 failure at the declared new-module path

Recovered verbatim from the first implementation checkpoint, `25f6006`:


US2's development command, with every source file still unedited:

```
$ uv run pytest -q tests/test_276_us2_scaffolds_end_at_the_development_command.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
  E       assert False
  E        +  where False = <built-in method endswith of str object at 0x41998130>('## Verification\n\n- [ ] Dev…
  E        +    where <built-in method endswith of str object at 0x41998130> = "# Tasks: 276-demo\n\n## Phase 1:…
  E        +  where False = <built-in method endswith of str object at 0x41b4d6d0>('## Verification\n\n- [ ] Dev…
  E        +    where <built-in method endswith of str object at 0x41b4d6d0> = "# Tasks: 276-demo\n\n## Phase 1:…
  E       AssertionError: assert '- [ ] T001 Implement the fix for `interpreter/fire-and-forget-node-tasks` and …
  E       assert "- `checks.handoff` is the literal `declared_gates`: the gates the factory runs on the worktree…
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_without_findings_ends_at_the_development_command[fixes0]
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_without_findings_ends_at_the_development_command[fixes1]
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_scaffold_from_findings_ends_at_the_development_command
  FAILED tests/test_276_us2_scaffolds_end_at_the_development_command.py::test_refine_spec_skill_leaves_the_declared_gates_to_the_factory
  ================== 4 failed, 918 passed, 1 warning in 16.23s ===================
```

The four failures are the intended ones: both slot scaffolds still wrote
`Final gate command passes green`, the findings scaffold still said
`run the gate command`, and the skill still carried the old `checks.handoff`
bullet. The demonstration tests and the five `check_refinement_record` tests
passed at base: they pin behaviour this story preserves, not behaviour it
changes.


## Historical test placement and attempt 3–5 evidence

The sections below describe their respective earlier attempts, rather than
the current placement above.

### Where the tests lived in attempts 3–5

By operator ruling (Bryan, 2026-12-06, "Yes, move the tests"), US2's new
tests are at the end of `tests/test_doctor_scaffold.py`, and
`tests/test_276_us2_scaffolds_end_at_the_development_command.py` is not
created. That ruling replaces the new-file path the plan and T006/T009 name.
Reason given: one new module put `test_251`'s hosted-timing coverage under
its floor at this base, and `tests/test_doctor_scaffold.py` is already in
the hosted timings. `test_251`, `scripts/ci_evidence` and the timing history
are unedited. The two `test_251` tests attempt 1's `test` gate reported failed
pass on this tree:

```
$ uv run pytest -q "tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only" "tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check"
=================== 2 passed, 4 warnings in 62.85s (0:01:02) ==================
```

Every test there covers a scenario of US2-S1 to US2-S5:

| Test | Scenario |
| --- | --- |
| `test_scaffold_without_findings_ends_at_the_development_command` | US2-S1 |
| `test_scaffold_from_findings_ends_at_the_development_command` | US2-S2 |
| `test_demonstration_scaffold_is_byte_for_byte_unchanged` | US2-S3 |
| `test_refine_spec_skill_leaves_the_declared_gates_to_the_factory` | US2-S4 |
| `test_refinement_record_still_refuses_a_boundary_other_than_its_literal`, `test_refinement_record_still_accepts_the_declared_boundary_literals` | US2-S5: both `handoff` and `independent` |

## The demonstration scaffold's bytes, recorded before any edit

From `factory/doctor/scaffold.py` and the skill at base, with no edit:

```
$ uv run python -c "scaffold_spec(slug='276-demo', title='Demo title', anchor='factory/doctor/scaffold.py:33 — scaffold_spec', fixes=<fixes>, demonstration=True); print sha256 of each of spec, plan, tasks"
fixes=[]                      ['48b2a7f6285db387014de057665b1b25498ba4b0b279b229724aac8b3ce028cb', 'a58725586aa0412b19088f6f201a3fed73ecfb92ccf34acd1598bdef0fc83c76', '2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822']
fixes=['a declared fix']      ['dc3dbf26b2084b4c11ae83fc79ae9948f7e18192d13a4b36d2a2ba977801d66b', 'a58725586aa0412b19088f6f201a3fed73ecfb92ccf34acd1598bdef0fc83c76', '2429127963bba7e162b1b276f8bf09c4f6a2313680545e60629bb181337b4822']
```

The order in each list is `spec.md`, `plan.md`, `tasks.md`. The test pins
the `tasks.md` digest as its expected value, for both `fixes` values.

## The failing run, before any edit

The plan's development command minus the new-module path the ruling removes.
`factory/doctor/scaffold.py` and `.agents/skills/refine-spec/SKILL.md` were
at base (`git diff 8d7885a1 -- factory .agents` was empty):

```
$ uv run pytest -q --tb=line tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
FAILED tests/test_doctor_scaffold.py::test_scaffold_without_findings_ends_at_the_development_command[fixes0]
FAILED tests/test_doctor_scaffold.py::test_scaffold_without_findings_ends_at_the_development_command[fixes1]
FAILED tests/test_doctor_scaffold.py::test_scaffold_from_findings_ends_at_the_development_command
FAILED tests/test_doctor_scaffold.py::test_refine_spec_skill_leaves_the_declared_gates_to_the_factory
================== 4 failed, 918 passed, 1 warning in 18.44s ==================
```

The four failures are the intended ones: both slot scaffolds still wrote
`Final gate command passes green`, the findings scaffold still said
`run the gate command`, and the skill still carried the old `checks.handoff`
bullet. The demonstration tests and the `check_refinement_record` tests
passed at base: they pin behaviour this story preserves.

## The passing run, after the edits

The same command, unedited:

```
$ uv run pytest -q tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 922 passed, 1 warning in 24.87s ==================
```

`tests/test_doctor_scaffold.py` differs from base only by four imports and
the tests appended after its last existing test. Every existing test in it is
unchanged.

Neighbouring consumers of `scaffold_spec` outside the declared command were
run once as a sanity check, not as a gate:

```
$ uv run pytest -q tests/test_ergane_spec.py tests/test_ergane_install_closing_step.py tests/test_089_promote_declares_fixes.py tests/test_198_us2_refinement_record.py tests/test_derive_specs_root_default.py
======================== 91 passed, 1 warning in 6.05s ==================
```

## Attempt 4: preserve both literals and commit the test relocation

The inherited attempt-3 gate log at
`.cache/parallel-513005aee9bf415fbcde8f8bedc4f236/worker-5/record/artifacts/child-output.txt`
shows that its remaining failure was the scratch-copy test reading a removed
file still tracked by the gate clone's HEAD:

```text
>           shutil.copy2(source, target, follow_symlinks=False)
E           FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/276-a-builder-leaves-the-full-suite-to-the-factory/us2/.cache/parallel-513005aee9bf415fbcde8f8bedc4f236/worker-5/checkout/tests/test_276_us2_scaffolds_end_at_the_development_command.py'
FAILED tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check
1 failed, 1132 passed, 11 skipped, 5 warnings in 368.32s (0:06:08)
```

Committed the already authorized relocation before handoff so the gate clone's
index also records the deletion. No change to the scratch-copy test or gate
runner was needed. Added acceptance and refusal cases for `checks.independent`
alongside the existing `checks.handoff` cases; `factory/spec/refinement.py`
remains unedited. Current development run:

```text
$ uv run pytest -q tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 927 passed, 1 warning in 15.93s ========================
```

The unedited module containing attempt 3's failure, after that checkpoint:

```text
$ uv run pytest -q tests/test_251_balanced_shards.py
======================= 10 passed, 4 warnings in 30.12s ========================
```

The warnings flag the existing hosted time estimate. The test module, timing
history and gate runner are unchanged. A source comparison also confirmed
that all nine original fixture/test definitions in `test_doctor_scaffold.py`
are unchanged, and the committed HEAD no longer tracks the relocated module.
Declared gates remain for the factory to run after stopping.

## Attempt 5: current development checks and release-path diagnosis

The inherited implementation and the operator-approved test placement are
unchanged. The current development run, using that approved placement:

```text
$ uv run pytest -q tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_ergane_spec_new.py tests/test_089_spec_new_fixes.py tests/test_slice_coverage.py tests/test_198_us3_refinement_delivery.py tests/test_final_sweep.py
======================= 927 passed, 1 warning in 17.30s ========================
```

The latest factory gate's worker-4 output records successful wheel creation
followed by exit 141 in `test_release_path_builds_validates_and_stops_without_pypi_credentials`.
The other failure has no `listing-eof` file: execution stopped before the
controlled archive-listing producer ran. The two unedited tests pass alone:

```text
$ uv run pytest -q tests/test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop tests/test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials
============================== 2 passed in 2.74s ===============================
```

The release workflow and its test mirror both extract the wheel's metadata
name using `unzip -p ... | grep -m1 '^Name:' | sed 's/^Name: //'` with
`pipefail`. `grep -m1` can exit before `unzip` finishes, making the upstream
process receive SIGPIPE. The current wheel's metadata is 10,307 bytes. A
controlled small-pipe probe reproduces this independently of the archive
listing, with no edit to the workflow or test helper:

```python
import collections
import fcntl
import os
import subprocess
from pathlib import Path

wheel = next(Path('.cache/us2-attempt5-release-probe').glob('*.whl')).resolve()
for pattern in (['grep', '-m1', '^Name:'], ['grep', '^Name:']):
    counts = collections.Counter()
    for _ in range(20):
        read_end, write_end = os.pipe()
        fcntl.fcntl(write_end, fcntl.F_SETPIPE_SZ, 4096)
        consumer = subprocess.Popen(pattern, stdin=read_end,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        producer = subprocess.Popen(
            ['unzip', '-p', str(wheel), '*.dist-info/METADATA'],
            stdout=write_end, stderr=subprocess.PIPE)
        os.close(read_end)
        os.close(write_end)
        out, err = consumer.communicate()
        _, producer_err = producer.communicate()
        counts[(producer.returncode, consumer.returncode)] += 1
        assert out.strip() == b'Name: ergane-cli', (out, err, producer_err)
    print(f'4096-byte pipe, {pattern!r}, 20 runs, (unzip, grep) exits: {dict(counts)}')
```

The wheel was produced by `uv build --wheel --out-dir .cache/us2-attempt5-release-probe`.
Actual probe output:

```text
4096-byte pipe, ['grep', '-m1', '^Name:'], 20 runs, (unzip, grep) exits: {(-13, 0): 20}
4096-byte pipe, ['grep', '^Name:'], 20 runs, (unzip, grep) exits: {(0, 0): 20}
```

Python's `-13` denotes SIGPIPE; the shell reports it as 128 + 13 = 141.
Reading the complete input retains the same name and lets both processes
finish. The metadata pipeline, release tests, workflow, `pyproject.toml`,
`README.md`, and `factory/spec/refinement.py` are unchanged from base. The
release-path repair is outside US2's declared writes; a scope question was
sent through `$ATTEMPT_ARCHIVE/question` before editing either file. No
factory CLI or declared gate was run by this attempt.

A comparison with base also checks the original test/fixture ASTs and the
skill's complete text; `git diff --check` passed:

```text
All 9 original test/fixture definitions are unchanged.
Skill change is exactly the prescribed handoff bullet replacement.
```
