# US6 evidence

Base `654265a805ce87d96e51c3f481d3601f051479e8`. Commands are the plan's development command, with
`TMPDIR` under the worktree (trap 4). Output is pasted, cut to 20 lines at most.

## T034: the failing control, on the unchanged base

`test_the_bounds_come_from_the_recorded_github_repository_in_the_ergane_checkout` records `plate-solver`
active at P on `main` with `rows.py repo --github o/plate-solver`, answers the bounds read with base64 of a
version-1 text and builds plate-solver's Bounds section. On the unchanged base the one call the section
makes is a `git show` of the remote-tracking ref in P's checkout:

```
E       AssertionError: assert ['git', 'show', 'origin/main:operator/bounds.yaml'] == ['gh', 'api', 'repos/o/plate-solver/contents/operator/bounds.yaml?ref=main', '--jq', '.content']
E
E         At index 0 diff: 'git' != 'gh'
E         Right contains 2 more items, first extra item: '--jq'
E
E         Full diff:
E           [
E         -     'gh',
E         ?       ^
E         +     'git',
E         ?       ^^
E         +     'show',
E         +     'origin/main:operator/bounds.yaml',
tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py:151: AssertionError
```

The module ran 39 tests on the base: 37 failed, 2 passed (`test_ergane_builds_its_bounds_as_spec_286_left_them`
and `test_bounds_keeps_its_zero_argument_signature`, which pin what must not change).

## T038: the development command, passing

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider \
    --basetemp="$PWD/.factory-tmp/pytest/base" \
    tests/test_289_us6_the_brief_reads_another_repositorys_bounds_from_github.py \
    tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py \
    tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py \
    tests/test_286_us4_the_wake_records_each_repository.py tests/test_280_us3_the_brief_shows_the_wake.py \
    tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_281_us3_the_brief_reads_rows.py \
    tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py \
    tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py \
    tests/test_289_us5_a_node_cannot_change_whose_epic_it_is.py \
    tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
============================= 465 passed in 37.43s =============================
```

The new module is 45 tests. Every other module ran unedited and green but the two 286 modules, which changed
only the assertions and fixtures the plan names, keeping each test's name. The 291 module pins the brief's
`SAFE_GIT_ENV` literal, its `run` environment without `fixed_env` and its standard-library imports, and ran
unedited and green with `import pwd` and `import base64` added. A wider run adding the eight other modules that
load `session-brief.py` (285 US3, US5 and US6, 286 US3 and US10, 282 US2 and US4, `test_operator_bounds.py`)
passed 694 tests.

Each rule was also mutated once and the new module caught it: no `Skipped` step in `fit_wake` (2 tests failed,
the fitting test of each repository), the bounds read run in the repository's checkout, `login_home` falling
back to `HOME`, `run` keeping `os.environ` under `fixed_env`, the `skipped_other` read with no column check,
`gh_env()` built before the GitHub repository is read, older wakes counted in the sum, and Ergane's section read
through GitHub (8 of 8 caught).

## Strict decoding (after the judge's first verdict)

`github_bounds` first called `base64.b64decode(encoded)`, whose default `validate=False` drops every character
outside the base64 alphabet, so a valid encoding with a stray `!` or `@` inserted showed its bounds. It now drops
only whitespace, which GitHub's 60-column wrapping needs, and decodes with `validate=True`. Six cases were added
to `test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line` (`!` and `@` mid-string, and `!` in
wrapped content, each with and without an Ergane checkout); `test_content_wrapped_as_github_serves_it_decodes`
stays green. With the old decoder restored they failed and the rest passed:

```
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[True-stray-bang]
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[True-stray-at]
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[True-stray-in-wrapped]
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[False-stray-bang]
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[False-stray-at]
FAILED ...::test_an_unavailable_section_names_the_cause_and_shows_no_bounds_line[False-stray-in-wrapped]
6 failed, 19 passed, 20 deselected
```

## Attempt 3: the gate failure's focused recheck

The saved attempt-2 gate log at `.cache/parallel-756393ddccc449a5a96aff8753f3f4a8/worker-2/record/artifacts/child-output.txt`
shows `test_the_booted_worker_registers_and_can_be_read_back` timing out in `_boot`'s `subprocess.run` after
300 seconds. Its captured child stdout already contained a `REPORT` with the expected deployment and
`versions` containing `ergane-worker.654265a8`; the failure was waiting for the child process to exit.
That test and worker code are outside US6's writes and remain unchanged. Its isolated rerun passed:

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_worker_versioning.py::TestEngagedTheWorkerRegistersItsRevision::test_the_booted_worker_registers_and_can_be_read_back
============================== 1 passed in 2.11s ===============================
```

The plan's complete development command above then passed all 465 tests again, including the strict-decoding
negative controls. The previous full-gate timeout was not reproduced by the focused check; this is not a
full-gate verdict. The factory runs the unchanged declared gates after handoff. No factory CLI was run.

## Diff size

`git diff 654265a805ce87d96e51c3f481d3601f051479e8 | wc -c` was about 46,000 bytes with the new files added to the
index as intent-to-add, so the change is under the preferred 65,536 and far under the 98,304 refusal. It is an
estimate; the factory's own check is the measurement.

```
 operator/session-brief.py                          |  78 +++-
 .../artifacts/us6-evidence.md                      | 112 ++++++
 ...11_the_brief_and_hook_run_without_a_checkout.py |  26 +-
 ...s2_a_repository_brief_reads_its_own_checkout.py |  37 +-
 ...reads_another_repositorys_bounds_from_github.py | 402 +++++++++++++++++++++
 5 files changed, 641 insertions(+), 14 deletions(-)
```
