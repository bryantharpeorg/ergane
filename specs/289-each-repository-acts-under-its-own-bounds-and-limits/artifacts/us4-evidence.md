# US4 evidence

Base `91bebcf93362f9ccb8696aaa877494e61b0d6db7`. Commands are the plan's development command, with `TMPDIR` under
the worktree (trap 4). Output is pasted, cut to 20 lines at most. The plan's citations were resolved by symbol
(`run_row`, `landed_bounds`, `require_bound`, `command_repo`, `existing_repo`,
`test_other_repository_cannot_act_or_read_the_store`, `DEADLINE_SENTENCE`); each was found, and none of the plan's line
numbers held, as the plan's trap 1 says they would not. The factory's CLI was not run.

## T028: the failing control, on the unchanged base

`test_a_plate_solver_turn_runs_its_row_as_282_runs_it_with_the_tip_of_its_own_repository` records `plate-solver` with
`rows.py repo --github o/plate-solver`, enters turn 9 for it through `inside_turn`, claims a `plate-solver` queued row
inserted with SQL (its grant has a `repo_scope` row), serves a version-1 file granting `run_granted_queued_row`, and
runs `run-row`. On the unchanged base spec 286's refusal came before any read:

```
>       assert code == 0, err
E       AssertionError: act: refused: turns for plate-solver observe and ask
E
E       assert 1 == 0

tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py:90: AssertionError
FAILED tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py::test_a_plate_solver_turn_runs_its_row_as_282_runs_it_with_the_tip_of_its_own_repository
============================== 1 failed in 0.46s ===============================
```

## T033: the development command, passing

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
    --basetemp="$PWD/.factory-tmp/pytest/base" \
    tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py \
    tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us4_a_queued_action_runs_once.py \
    tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_286_us5_turns_run_in_their_repository.py \
    tests/test_286_us6_ergane_operator_installs_a_repository.py tests/test_282_us2_a_turns_tools_are_closed.py \
    tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py \
    tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py \
    tests/test_289_us2_a_turn_cannot_choose_its_repository.py \
    tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py \
    tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py \
    tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
======================= 725 passed in 122.23s (0:02:02) ========================
```

The new module is 24 tests. A wider run of every other module of specs 280 to 291 and the operator modules
(`tests/test_28[0-9]*`, `tests/test_29*`, `tests/test_operator*`, `tests/test_158*`, less those above) passed 1,409
tests unedited, so no test outside the plan's list pins a sentence or refusal this story changed.

## The rendered `turn.md`

```
template 4316 trees 12 tree path 128
rendered with a 128-character tree path 5780
```

`turn.md` was 4,115 characters at the base and is 4,316 now, as the plan predicts; 5,780 rendered is 220 under 6000.
The module renders a started turn's `turn.md` as spec 287's tests do and calls 287's own checks on it: 12 full
commands each matching one allow rule and no deny rule, no `act.py` or `rows.py` verb named in another form, and the
length bound.

## The diff's size

`git diff 91bebcf93362f9ccb8696aaa877494e61b0d6db7 | wc -c` gave 40,999 bytes before this file and 47,685 with it,
under the preferred 65,536 and far under the 98,304 refusal. This is an estimate; the factory's own check is the
measurement.

```
 operator/README.md                                 |  38 ++-
 operator/act.py                                    |  67 ++---
 operator/rows.py                                   |   6 +-
 operator/turn.md                                   |  19 +-
 ..._286_us1_every_row_belongs_to_one_repository.py |  10 +-
 .../test_286_us5_turns_run_in_their_repository.py  |  35 ++-
 ...86_us6_ergane_operator_installs_a_repository.py |   7 +-
 ...4_a_queued_row_runs_only_as_its_bounds_allow.py | 329 +++++++++++++++++++++
 8 files changed, 438 insertions(+), 73 deletions(-)
```

## Negative controls

Each rule was mutated once, in `operator/act.py` or `operator/rows.py`, and the new module failed for every one, 10 of
10, with both files restored byte for byte afterwards (`sha256sum -c` printed OK for each): the grant's repository not
compared with the acting one; `run-row` reading no bounds; the entry checked being `escalation_buttons`; the tip read
from `{owner}/{repo}` and `ergane-buildout`; the tip read from `ergane`'s record for every repository; the tip read
without `fixed_env`; `run-row` for another repository refused again; a plate-solver `landing_tip_moved` row accepted;
another repository's grant refused again; and `landing_tip_moved` refused for `ergane`'s grants too.

## Choices the plan left open

- The grant-ownership refusal stays where 286 put it, inside `run_row`'s database read before the expiry and grant
  checks, so every refusal that came before the bounds read still does and still calls no runner. A grant with no
  `repo_scope` row is `ergane`'s, so a plate-solver turn's `run-row` of an `ergane` row is refused too.
- `landed_bounds` and the `@landing_tip` read share one new function, `landing`, which returns the recorded GitHub
  repository and the landing branch with `landed_bounds`'s own refusals and order; `landed_bounds` keeps its
  signature. The tip read runs only after the bounds read has succeeded, so it cannot meet a missing record first.
- `rows.py queue` refuses a `--when` that holds the key `landing_tip_moved` whatever its value, as the plan words it
  ("holding `landing_tip_moved`"), and only for a grant whose repository is not `ergane`; the check follows the
  `existing_repo` check, so a named repository other than the grant's keeps its `grant <id> belongs to <repo>` refusal.
- `test_other_repository_cannot_act_or_read_the_store`'s `run-row` case no longer unlinks the store. `run-row` reads no
  store, so the case monkeypatches `stored` to fail and leaves the store as it is.
