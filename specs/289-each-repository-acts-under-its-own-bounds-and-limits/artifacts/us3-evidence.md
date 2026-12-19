# US3 evidence

Base `cb4e980238937a453ebf001d6875878448c14686`. Commands are the plan's development command, with `TMPDIR`
under the worktree (trap 4). Output is pasted, cut to 20 lines at most. The plan's citations were resolved by
symbol (`floor_action`, `check_target`, `defer`, `main`, `run_row`, `recorded_identity`, `gh_env`); each was found.

## T021: Ergane's bounds, pasted byte for byte

`LANDED_ERGANE_V1` in the new module is `operator/bounds.yaml` at the base, a raw triple-quoted string. Compared
as bytes, parsed back out of the module with `ast`: the constant is 4,517 bytes and the file is 4,517 bytes,
equal. The module asserts the constant's length, never the file's, so a later change to the file by Bryan fails
nothing; a separate test reads the worktree's own file and asserts only that `landed_bounds` accepts it.

## T022: the failing control, on the unchanged base

`test_a_plate_solver_turn_cannot_press_a_kill_its_bounds_do_not_grant` records `plate-solver` with `rows.py repo
--github o/plate-solver`, enters turn 7 for it through `inside_turn`, serves a version-1 file granting only
`escalation_retry`, and presses KILL on an escalation offering only KILL. On the unchanged base 286's refusal came
before any read, so the missing entry was never looked at:

```
>       assert "escalation_buttons" in capsys.readouterr().err
E       AssertionError: assert 'escalation_buttons' in 'act: refused: turns for plate-solver observe and ask\n'
tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py:221: AssertionError
FAILED tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py::test_a_plate_solver_turn_cannot_press_a_kill_its_bounds_do_not_grant
============================== 1 failed in 0.45s ===============================
```

## T027: the development command, passing

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
    --basetemp="$PWD/.factory-tmp/pytest/base" \
    tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py \
    tests/test_282_us1_a_turn_acts_through_one_script.py \
    tests/test_286_us5_turns_run_in_their_repository.py \
    tests/test_289_us2_a_turn_cannot_choose_its_repository.py \
    tests/test_289_us1_each_repository_has_its_own_ordinary_turn.py \
    tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py \
    tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
======================== 487 passed in 91.46s (0:01:31) ========================
```

This builder's sandbox has no password-database entry for its uid, so the run also shows that no test reaches the
real `login_home`. A wider run of the other modules that load `act.py`, the brief or the prompt sentences (282 US2,
US3 and US4; 286 US1, US2, US6 and US11; 287 US2; `test_operator_instructions.py`) passed 434 tests unedited.


Each rule was also mutated once in `operator/act.py`, and the new module failed for every one, 25 of 25, with
`act.py` restored byte for byte afterwards: `{owner}/{repo}` for the recorded repository; the entry check
dropped; a comment line ending the block; a prefix match on the entry line; any indentation granting; the version
unchecked; two versions allowed; the target compared with `ergane` for every repository; `unknown` recovered for
every repository; an answer compared with `ergane`; KILL granted by `escalation_retry`; RETRY refused to
`escalation_retry`; the read without `fixed_env`; the placeholder fill dropped; `defer` never reading, never
tolerating a failed read, or reading for a resolved escalation; the read before the choice check; 286's
`observe and ask` kept for press and answer; `ergane-buildout` for every repository; Ergane's record read for
every repository; a missing record falling through; invalid UTF-8 ignored; the strict base64 decode made lenient (8 failures); and only `version: ` lines counted
as version lines (10 failures).

## Second attempt: what the judge found, and the fix

- **The version count skipped a bare `version:` line.** `bounds_version` matched `version: (.*)`, so `version: 1`
  followed by `version:` or `version:<tab>2` held one counted line and was accepted. It now counts every column-0
  line that starts with `version:`, refuses unless there is exactly one, and requires that line to be exactly
  `version: 1`. `version:`, `version:<tab>1` and `version:1` alone refuse too. `test_any_version_but_exactly_one_…`
  gains `second-bare`, `second-tab`, `only-bare`, `only-tab` and `no-space`, each for `ergane` and `plate-solver`.
- **The decode was lenient.** `base64.b64decode` without `validate=True` drops characters outside the alphabet, so
  text that is not base64 could still decode to a file that grants a press. `landed_bounds` now removes only the
  newlines GitHub puts in `.content` (`read_command` already strips the ends) and decodes with `validate=True`.
  `test_content_that_is_not_strictly_base64_…` serves a granting file with a `!`, a space, a `\r\n` or a trailing
  `-_` added, asserts in the test that a lenient decode of each still yields the granting file, and asserts
  refusal with no resolve. `test_content_that_github_breaks_into_lines_is_still_decoded` serves 60-column lines
  and asserts the press runs.

## Choices the plan left open

- `granted` and `bounds_version` split the text on `"\n"` only, not `str.splitlines`, so a stray `\x0c`, `\x85` or
  ` ` in a prose line cannot start a new line that grants. A file with CRLF endings therefore refuses on its
  version, and the refusal prints the value with `repr`, so `'1\r'` and `'"1"'` are not mistaken for `1`.
- `defer` parses an unresolved escalation's choices for every repository, as spec 282 does for `ergane`. 286's
  other repositories skipped the parse; an unresolved escalation of one whose choices cannot be read is now
  refused as `ergane`'s is, and a resolved one is still deferred unparsed.

## Diff size

`git diff cb4e980238937a453ebf001d6875878448c14686 | wc -c` was 58,647 bytes with this file, so the change is
under the preferred 65,536 and far under the 98,304 refusal. It is an estimate; the factory's own check is the
measurement.

```
 operator/act.py                                    | 126 +++-
 .../test_282_us1_a_turn_acts_through_one_script.py |  30 +-
 .../test_286_us5_turns_run_in_their_repository.py  |  34 +-
 ...presses_and_answers_only_as_its_bounds_allow.py | 639 +++++++++++++++++++++
 4 files changed, 797 insertions(+), 24 deletions(-)
```
