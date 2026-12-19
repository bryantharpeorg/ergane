# US2 evidence

Base `654265a805ce87d96e51c3f481d3601f051479e8`. Commands are the plan's development command, with
`TMPDIR` under the worktree (trap 4). Output is pasted, cut to 20 lines at most.

## T015: the failing control, on the unchanged base

`test_a_turn_for_plate_solver_is_refused_when_its_environment_names_ergane` records `plate-solver` with
`rows.py repo`, enters turn 7 for one of its events through `inside_turn` (a cgroup file naming
`ergane-operator-turn-7-0123abcd.service`, the turn's row `running`, `ERGANE_TURN_DIR` `<ops>/turns/7`), leaves
`ERGANE_OPERATOR_REPO` unset and runs `status`. On the unchanged base the repository is the environment's, so a
turn for plate-solver acts as `ergane` and `status` runs:

```
>       assert rig.act.main(["status", acts_base.EPIC], now=NOW, runner=rig.runner) == 1
E       AssertionError: assert 0 == 1
tests/test_289_us2_a_turn_cannot_choose_its_repository.py:55: AssertionError
FAILED tests/test_289_us2_a_turn_cannot_choose_its_repository.py::test_a_turn_for_plate_solver_is_refused_when_its_environment_names_ergane
============================== 1 failed in 0.45s ===============================
```

## T020: the development command, passing

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
    --basetemp="$PWD/.factory-tmp/pytest/base" \
    tests/test_289_us2_a_turn_cannot_choose_its_repository.py \
    tests/test_282_us1_a_turn_acts_through_one_script.py \
    tests/test_286_us5_turns_run_in_their_repository.py \
    tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py \
    tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py \
    tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
======================== 368 passed in 70.13s (0:01:10) ========================
```

This builder's sandbox, like the gate's, has no password-database entry for its uid (`pwd.getpwuid(1000)`
raises `KeyError`), so the run also shows that no test reaches the real `login_home`. Before the rig replaced
it, 37 run-row cases failed here for exactly that reason, as the plan measured. A wider run of the other
modules that load `act.py` or read its sentences (287 US2, 282 US2 and US4, `test_operator_instructions.py`,
286 US1 and US6) passed 263 tests unedited.

Each rule was also mutated once in `operator/act.py` and the new module caught every one, 15 of 15: never
reading the cgroup in a turn, reading it outside one, `login_home` falling back to `HOME`, `fixed_env` keeping
`os.environ`, `--by` unchecked, `TURN_UNIT.search` for `fullmatch`, a finished turn accepted, `unknown` not read
as `ergane`, the bounds read or the tip read without `fixed_env`, `HOME` unchecked, the environment's repository
unchecked, either path variable allowed, the turn folder unchecked, and a missing unit falling through.

## Diff size

`git diff 654265a805ce87d96e51c3f481d3601f051479e8 | wc -c` was 48,054 bytes before this section, so the
change is under the preferred 65,536 and far under the 98,304 refusal. It is an estimate; the factory's own
check is the measurement.

```
 operator/act.py                                    | 136 ++++++-
 .../artifacts/us2-evidence.md                      |  20 +
 .../test_282_us1_a_turn_acts_through_one_script.py |  69 +++-
 .../test_286_us5_turns_run_in_their_repository.py  |  20 +-
 ..._289_us2_a_turn_cannot_choose_its_repository.py | 451 +++++++++++++++++++++
 5 files changed, 655 insertions(+), 41 deletions(-)
```
