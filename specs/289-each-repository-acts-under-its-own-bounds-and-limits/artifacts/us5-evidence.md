# US5 evidence

Base `5896d711bbb6c7fc399e065cca51ea26c226ac0f`. Commands are the plan's development command, with
`TMPDIR` under the worktree (trap 4). Output is pasted, cut to 20 lines at most.

## T009: the failing control, on the unchanged base

`test_an_epic_at_a_repositorys_checkout_stays_its_own_whatever_its_origin` records `plate-solver`
active at its checkout P with `rows.py repo`, runs two wakes over an epic at P whose origin the
recorded sources answer with the operator checkout's own, and merges one node. On the unchanged
base the origin rule makes the epic the operator checkout's:

```
>       assert s.merged(**{"epic-plate": str(plate)}) == [("epic-plate", "plate-solver")]
E       AssertionError: assert [('epic-plate', 'ergane')] == [('epic-plate...late-solver')]
E
E         At index 0 diff: ('epic-plate', 'ergane') != ('epic-plate', 'plate-solver')
FAILED tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py::test_an_epic_at_a_repositorys_checkout_stays_its_own_whatever_its_origin
============================== 1 failed in 0.32s ===============================
```

## T014: the development command, passing

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
    --basetemp="$PWD/.factory-tmp/pytest/base" \
    tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py \
    tests/test_282_us1_a_turn_acts_through_one_script.py \
    tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py \
    tests/test_286_us4_the_wake_records_each_repository.py tests/test_286_us1_every_row_belongs_to_one_repository.py \
    tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
============================= 392 passed in 47.79s =============================
```

The two 280 modules and `test_286_us1_...` ran unedited and green. The 291 module pins `act.py`'s
and `wake.py`'s `SAFE_GIT_ENV` and standard-library imports, and ran unedited and green. A wider
serial run of the 23 test modules that load an operator script, plus `test_operator_instructions.py`,
passed 1,108 tests.

Each rule was also mutated once and the new module caught it: never raising the identity gap (5
tests failed), dropping the recorded-path clash check (5), comparing `target_repo` without
`normpath` (3), and treating a path two repositories record as one repository's (2).

## Diff size

`git diff 5896d711bbb6c7fc399e065cca51ea26c226ac0f | wc -c` was 51,728 bytes before this paragraph, so the
change is under the preferred 65,536 and far under the 98,304 refusal. It is an estimate; the factory's
own check is the measurement.

```
 operator/act.py                                    |  26 +-
 operator/rows.py                                   |  63 ++-
 operator/wake.py                                   | 118 +++--
 .../artifacts/us5-evidence.md                      |  20 +
 .../test_282_us1_a_turn_acts_through_one_script.py |  36 +-
 ...est_286_us4_the_wake_records_each_repository.py |  65 +--
 ...89_us5_a_node_cannot_change_whose_epic_it_is.py | 474 +++++++++++++++++++++
 7 files changed, 704 insertions(+), 98 deletions(-)
```
(The evidence file's own line count in that stat is from before this section was written.)

## Notes for the reviewer

- `ROWS_SCHEMA` and `ROWS_SCHEMA_VERSION` are untouched; the new module pins the schema's SHA-256, taken
  from this story's base, and the version 3.
- `act.py` no longer imports `importlib`; the 282 test that pins its imports as standard library only
  passes unedited.
- A test of `rows.py repo`'s away-log summary reads the summary where `rows.py` hands it to its log,
  because the log cuts a line at 400 characters and a long temporary path reaches that.
