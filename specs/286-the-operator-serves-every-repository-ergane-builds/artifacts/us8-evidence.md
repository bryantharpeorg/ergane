# US8 evidence — `ergane uninstall` removes the operator hooks install wrote

Base: `857ea6d370a007c1e28425c0d0a7ba2025b3da5c`.

## T048: the failing control on the unchanged base

Only the new module was present, with the scenario-1 control. It was run on the
unchanged base with:

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us8_uninstall_removes_operator_hooks.py
```

The failure:

```
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_the_step_table_holds_eight_steps_with_operator_hook_teardown_before_skills FAILED [100%]
E       AssertionError: assert 7 == 8
E        +  where 7 = len(['pause dispatch', 'forget repositories', 'stop the engine container', 'stop and remove units', 'skill teardown', 'clear state', ...])
1 failed in 0.19s
```

## T053: the passing development run

The plan's development command, run with `-v` added so the new tests are named
(the exact `-q` command also passes, `59 passed in 2.61s`):

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -v -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us8_uninstall_removes_operator_hooks.py tests/test_teardown_owns_the_ordering.py tests/test_087_us4_skills_teardown.py tests/test_teardown_container_step.py tests/test_teardown_names_what_it_kept.py tests/test_286_us7_operator_uninstall_and_status.py
```

New tests, from that run:

```
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_the_step_table_holds_eight_steps_with_operator_hook_teardown_before_skills PASSED [  1%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_teardown_removes_unchanged_entries_keeps_the_edit_and_names_operator_db PASSED [  3%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_check_lists_the_entries_it_would_remove_and_changes_nothing PASSED [  5%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_an_unreadable_manifest_or_settings_refuses_and_no_later_step_acts[manifest] PASSED [  6%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_an_unreadable_manifest_or_settings_refuses_and_no_later_step_acts[symlink] PASSED [  8%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_an_unreadable_manifest_or_settings_refuses_and_no_later_step_acts[not-object] PASSED [ 10%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_no_manifest_says_nothing_to_do PASSED [ 11%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_purge_keeps_the_operator_manifest_that_records_the_kept_entry PASSED [ 13%]
tests/test_286_us8_uninstall_removes_operator_hooks.py::test_docs_list_eight_steps_in_order_and_the_kept_manifest PASSED [ 15%]
59 passed in 2.58s
```

The wider focused set, the same modules plus `tests/test_operator_instructions.py`
and `tests/test_distribution_rename.py`, passes `115 passed in 3.41s`.

## `git diff --stat`

```
 docs/cli/uninstall.md                    |  22 +++-+
 factory/cli/operator_hooks.py            | 158 ++++++++++++++++++++++++++++++
 factory/cli/uninstall.py                 | 147 ++++++++++++++++++++++++------
 tests/test_087_us4_skills_teardown.py    |   4 +-
 tests/test_teardown_container_step.py    |   6 +-
 tests/test_teardown_owns_the_ordering.py |  36 ++++---
 6 files changed, 315 insertions(+), 58 deletions(-)
```

The new test module is untracked and so absent from that `git diff --stat`:
`tests/test_286_us8_uninstall_removes_operator_hooks.py`, 11,118 bytes. The
tracked-diff estimate is `git diff 857ea6d370a007c1e28425c0d0a7ba2025b3da5c | wc -c` =
31,508 bytes; with the new module and this evidence the change is about 46 KB,
comfortably below the 96 KiB refusal. The factory's native output/hygiene check
is the measurement; no `ergane check output` was run.