# US3 evidence: the brief shows the wake, and the timer is ready to install

All runs use fakes (plan trap 9). No test calls `temporal`, `gh` or `ergane`,
and no test runs the real `operator/wake.py`. The database is a temporary file
built with the wake's own `SCHEMA`.

## The failing control, on the unchanged base (T014)

`tests/test_280_us3_the_brief_shows_the_wake.py` was written first and run at
`c56817d`, before any file under `operator/` was changed:

```
uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py

FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install
============================= 16 failed in 0.49s ==============================
```

The first failure, with `-x`, is the brief without its section:

```
>       assert lines[0] == "Last wake 6:59 PM CST Dec 7 (3 min ago): ok."
E       assert "unavailable:...'wake_daemon'" == 'Last wake 6:...min ago): ok.'
E         - Last wake 6:59 PM CST Dec 7 (3 min ago): ok.
E         + unavailable: AttributeError: module 'brief_280_us3' has no attribute 'wake_daemon'
```

## The passing run (T020)

The plan's development command, with `tests/test_operator_bounds.py` unedited:

```
uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py

tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED
tests/test_operator_bounds.py::test_the_bounds_parse_with_every_section PASSED
tests/test_operator_bounds.py::test_the_brief_injects_nothing_outside_the_operator_checkout PASSED
tests/test_operator_bounds.py::test_the_landed_copy_run_without_a_file_needs_the_checkout_named PASSED
tests/test_operator_bounds.py::test_the_landed_copy_honours_the_named_checkout PASSED
============================== 20 passed in 0.34s ==============================
```

## What holds each scenario

| Scenario | Test |
| --- | --- |
| US3-S1 | `test_the_section_shows_the_last_wake_and_its_latest_events`: the last wake's Central time and age, the count of each class whose wake is within 24 hours, the latest five `deadline` and `needs_judgment` events newest first, and a body of at most 700 characters. `test_at_most_five_events_are_listed_newest_first` |
| US3-S2 | `test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long`: 10 minutes is not stale, 10 minutes 30 seconds is. `test_an_unavailable_outcome_is_named` |
| US3-S3 | `test_no_database_says_not_installed_and_creates_nothing`: the directory is not created either. `test_a_database_with_no_wake_yet_says_so` |
| US3-S4 | `test_the_database_is_opened_read_only_and_never_changed`: every open is `mode=ro`; a read-only file keeps its bytes and modification time, and no side file appears |
| US3-S5 | `test_the_section_is_after_floor_and_takes_no_path_from_the_file`: `MAX_CHARS == 12000`, `WAKE_DB` comes from `OPS`, the source's section order, and no `__file__` in `wake_daemon` |
| US3-S6 | `test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes`: both units parsed with `ConfigParser(interpolation=None)` |
| US3-S7 | `test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run`, `test_the_launcher_defaults_to_the_home_paths`, `test_no_current_version_exits_4_and_names_it_without_running_the_wake`, `test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake` |
| US3-S8 | `test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install` |

The launcher tests run `operator/wake-current.sh` by its own path, so its mode
0755 and its `#!/bin/sh` are exercised. The fake `temporal` prints
`CurrentVersionBuildID` only when asked to, and records its arguments and the
variable the fake `scripts/ergane-env.sh` exports. The fake `python3` records
its arguments instead of running anything.

## Controls: the tests fail when the implementation is weakened

Each line below changed one file on disk, ran the story's tests, and restored
the file from a copy. Nothing here is a committed test.

The brief, with its section's tests run (11):

```
as written                               11 passed, 5 deselected
stale flag removed                       1 failed, 10 passed, 5 deselected
ro open replaced by read-write           1 failed, 10 passed, 5 deselected
missing file falls through to open       1 failed, 10 passed, 5 deselected
event cap raised (5 -> 9)                2 failed, 9 passed, 5 deselected
700 limit raised (700 -> 7000)           1 failed, 10 passed, 5 deselected
24 h counts ignore the window            6 failed, 5 passed, 5 deselected
outcome cut removed                      1 failed, 10 passed, 5 deselected
MAX_CHARS back to 9000                   1 failed, 10 passed, 5 deselected
section line removed from main              1 failed, 10 passed, 5 deselected
```

The launcher, with the two tests that assert status 4 (2):

```
as written                               2 passed, 14 deselected
no-version branch, exit 4 -> 0           1 failed, 1 passed, 14 deselected
no-wake-file branch, exit 4 -> 0         1 failed, 1 passed, 14 deselected
missing-file check removed               1 failed, 1 passed, 14 deselected
```

The launcher again, with the two tests that record its arguments (2), and the
service unit with its test (1):

```
-I dropped                               2 failed, 14 deselected
--dry-run dropped                        2 failed, 14 deselected
flock removed from ExecStart             1 failed, 15 deselected
RuntimeMaxSec=900                        1 failed, 15 deselected
```

An earlier run of these controls printed "passed" for the three weakened
launchers. That was the control's own mistake: its `-k launcher` filter
selected only the two tests that record arguments, and the tests that assert
status 4 are named `..._exits_4_...`. The filter above is the corrected one.

## The landed copy, run the way the hook runs it

`tests/test_operator_bounds.py` runs the landed copy with `-c` and a named
checkout, but only for a session outside the checkout, where it prints nothing.
The brief was also run by hand with `--text`, with `python3 -I -c` and so no
`__file__`, against a temporary ops directory. The `Floor` section is
unavailable here because the sandbox has no systemd user bus. Only the three
sections around the new one are shown:

```
## Floor
unavailable: RuntimeError: Failed to connect to user scope bus via local transport: ...

## Wake daemon (dry-run)
STALE: no wake for 909 min; the timer may be stopped.
Last wake 4:00 PM CST Dec 7 (909 min ago): unavailable: epic_status: connection refused.
Last 24 h: milestone 0, deadline 0, needs_judgment 2.
- needs_judgment node_failed epic-280-x/run-1/us3: would start an ordinary turn
- needs_judgment epic_killed epic-280-x/run-1/us3: would start an ordinary turn

## Bounds (operator/bounds.yaml)
```

After that run the database's directory held `operator.db` and nothing else.
With an empty ops directory the section was:

```
## Wake daemon (dry-run)
Not installed: no <ops>/operator/operator.db. Nothing watches the floor while no operator session is open.
```

With a database present the whole brief was 4,323 characters, against
`MAX_CHARS` at 12000.

## What was not verified

- **The units were not run under systemd.** `systemd-analyze verify` needs a
  user manager, and this sandbox has none (`Failed to initialize manager: No
  such device or address`). The two unit files are checked by parsing only.
- **The launcher was not run against a real Temporal.** The plan's measured
  fact is that `temporal worker deployment describe --namespace factory --name
  ergane-worker` prints a `CurrentVersionBuildID` line; the tests supply that
  line from a fake.
- **The output-size check is the factory's.** A raw `git diff` against the base
  is about 27 KB before this file was added. That is an estimate; the factory's
  own measurement is the one that counts.
