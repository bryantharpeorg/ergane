# US1 evidence

## Unchanged base

```console
$ umask
0002
$ stat -c %a operator/wake-current.sh
775
$ git ls-tree HEAD operator/wake-current.sh
100755 blob 03c685ad3fac12b100bdc0f8a28d95e4952a479f	operator/wake-current.sh
$ uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py
Using CPython 3.14.4 interpreter at: /usr/bin/python3
Creating virtual environment at: .venv
   Building ergane-cli @ file:///home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1
      Built ergane-cli @ file:///home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1
warning: Failed to hardlink files; falling back to full copy. This may lead to degraded performance.
         If the cache and target directories are on different filesystems, hardlinking may not be supported.
         If this is intentional, set `export UV_LINK_MODE=copy` or use `--link-mode=copy` to suppress this warning.
Installed 20 packages in 96ms
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 16 items

tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED [  6%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED [ 12%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED [ 18%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED [ 25%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED [ 31%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED [ 37%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED [ 43%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED [ 50%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED [ 56%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED [ 62%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED [ 68%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED [ 75%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED [ 81%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script FAILED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]

=================================== FAILURES ===================================
____________ test_the_launcher_is_an_executable_posix_shell_script _____________

    def test_the_launcher_is_an_executable_posix_shell_script():
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
E        +  where 509 = <built-in function S_IMODE>(33277)
E        +    where <built-in function S_IMODE> = stat.S_IMODE
E        +    and   33277 = os.stat_result(st_mode=33277, st_ino=93979670, st_dev=66306, st_nlink=1, st_uid=1000, st_gid=1000, st_size=1629, st_atime=1796828640, st_mtime=1796828640, st_ctime=1796828640).st_mode
E        +      where os.stat_result(st_mode=33277, st_ino=93979670, st_dev=66306, st_nlink=1, st_uid=1000, st_gid=1000, st_size=1629, st_atime=1796828640, st_mtime=1796828640, st_ctime=1796828640) = stat()
E        +        where stat = PosixPath('/home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1/operator/wake-current.sh').stat

tests/test_280_us3_the_brief_shows_the_wake.py:324: AssertionError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.14s setup    tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events
0.04s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so

(12 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
========================= 1 failed, 15 passed in 0.38s =========================
```

Exit status: 1.

## After the assertion change

The launcher was not chmodded. Its checkout mode and committed mode remain:

```console
$ stat -c %a operator/wake-current.sh
775
$ git ls-tree HEAD operator/wake-current.sh
100755 blob 03c685ad3fac12b100bdc0f8a28d95e4952a479f	operator/wake-current.sh
$ uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/284-the-launcher-test-checks-the-bit-git-records/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 16 items

tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events PASSED [  6%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first PASSED [ 12%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long PASSED [ 18%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named PASSED [ 25%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_database_says_not_installed_and_creates_nothing PASSED [ 31%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so PASSED [ 37%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed PASSED [ 43%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end PASSED [ 50%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_is_after_floor_and_takes_no_path_from_the_file PASSED [ 56%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes PASSED [ 62%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_runs_the_current_versions_deployed_wake_in_dry_run PASSED [ 68%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_defaults_to_the_home_paths PASSED [ 75%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_no_current_version_exits_4_and_names_it_without_running_the_wake PASSED [ 81%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_a_version_with_no_wake_script_exits_4_and_names_it_without_running_the_wake PASSED [ 87%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [ 93%]
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_readme_drops_the_old_limit_and_documents_the_wake_and_its_install PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.08s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_wake_over_ten_minutes_old_is_stale_and_says_for_how_long
0.06s setup    tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events
0.04s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_an_unavailable_outcome_is_named
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_the_section_shows_the_last_wake_and_its_latest_events
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_at_most_five_events_are_listed_newest_first
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_long_section_keeps_its_first_lines_and_drops_events_from_the_end
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_the_database_is_opened_read_only_and_never_changed
0.02s call     tests/test_280_us3_the_brief_shows_the_wake.py::test_a_database_with_no_wake_yet_says_so

(12 durations < 0.005s hidden.  Use -vv to show these durations.)
============================== 16 passed in 0.34s ==============================
```

Exit status: 0.

## Scratch-file mode check and worktree status

```console
$ python3 -c 'import os,stat,tempfile; f=tempfile.NamedTemporaryFile(); print([bool(os.chmod(f.name,m) or os.stat(f.name).st_mode & stat.S_IXUSR) for m in (0o755,0o775,0o644)])'
[True, True, False]
$ git status --short
 M tests/test_280_us3_the_brief_shows_the_wake.py
?? specs/284-the-launcher-test-checks-the-bit-git-records/artifacts/
```

Only the planned assertion, its comment and this evidence changed. The test's
name and exact `#!/bin/sh` first-line assertion are unchanged. Declared gates
and the factory's native output-size check are left to the factory.
