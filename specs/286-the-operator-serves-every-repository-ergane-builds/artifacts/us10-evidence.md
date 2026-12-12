# US10 evidence — the operator's session scripts ship in the package

## T058 failing control (unchanged base, before T059–T061)

Command, run in the worktree on the unchanged base:

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us10_the_operator_scripts_ship_in_the_package.py::test_operator_run_rows_passes_source_args_stdin_and_environment
```

Result (tail; the control's point is the exit status, not a missing module):

```
>       assert code == 0
E       assert 2 == 0

tests/test_286_us10_the_operator_scripts_ship_in_the_package.py:209: AssertionError
----------------------------- Captured stderr call -----------------------------
usage: ergane [-h] [--debug] [--version] NOUN ...
ergane: error: argument NOUN: invalid choice: 'operator' (choose from install, skills, worker, engine, uninstall, init, spec, status, check, build, escalations, answer, doctor, findings, usage, repo, attestation, roadmap, env, completion)
============================== 1 failed in 0.29s ===============================
```

The recording runner was patched into `subprocess.run`; the noun did not exist,
so argparse exited 2 before any script could start.

## T062 development command (after T059–T061)

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us10_the_operator_scripts_ship_in_the_package.py tests/test_ergane_cli.py tests/test_installed_layout.py
```

Result: `250 passed in 1.45s`. The 16 US10 tests, by name:

```
test_pyproject_declares_the_three_scripts_and_no_bounds
test_one_built_wheel_holds_the_three_scripts_and_no_bounds
test_operator_scripts_root_finds_the_installed_folder
test_operator_scripts_root_falls_back_to_the_source_operator
test_operator_scripts_root_names_both_folders_when_neither_exists
test_running_executable_is_the_absolute_sys_argv_zero
test_stdin_passes_a_real_descriptor_and_falls_back_when_there_is_none
test_operator_run_uses_the_worktrees_editable_scripts
test_operator_run_rows_passes_source_args_stdin_and_environment
test_operator_run_exits_with_the_scripts_status
test_capture_is_off_unless_asked_for_and_returns_the_process
test_an_unknown_script_exits_one_and_starts_nothing
test_a_package_with_no_scripts_exits_one_naming_both_paths
test_session_hook_gets_the_packaged_rows_file_only_when_none_is_given
test_docs_document_operator_run_and_the_plan_sentence
test_the_bare_cli_lists_the_operator_noun
```

## Retry fix: `--rows-file=<path>` counts as a given rows file

The first attempt's judge found `run_script` appended the packaged
`--rows-file <scripts>/rows.py` after a caller's equals-form
`--rows-file=<path>`, because the check was the exact-token test
`"--rows-file" not in args`. The appended option came last, so the hook's
argparse would have used the packaged file instead of the caller's.

`run_script` now treats either form as given:

```
if name == "session-hook" and not any(
    arg == "--rows-file" or arg.startswith("--rows-file=") for arg in args
):
    argv.extend(["--rows-file", str(root / "rows.py")])
```

`test_session_hook_gets_the_packaged_rows_file_only_when_none_is_given` gained
the equals-form case: it passes
`--rows-file=<tmp>/equals-rows.py`, asserts the child's argv holds exactly one
`--rows-file` option in either form, and asserts the packaged
`<scripts>/rows.py` is not in argv. The separate-token and no-option cases are
unchanged.

`tests/test_release_path.py` (preserved, includes the release wheel/sdist path)
also passed: `19 passed in 10.54s`.

Real-CLI smoke in the editable worktree:

```
$ uv run ergane operator run rows --help      # exit 0; rows.py's own help
$ uv run ergane operator run session-hook --help  # exit 0
$ uv run ergane operator run bounds           # exit 1
ergane operator run: 'bounds' is not one of rows, session-brief, session-hook
```

## Wheel and sdist contents

One wheel built the way `tests/test_release_path.py` builds it
(`git checkout-index -a -f --prefix <tmp>/`, edited `pyproject.toml` copied in,
`uv build --wheel`), listed with `zipfile`:

```
ergane_cli-0.9.0-py3-none-any.whl
factory/operator-scripts/rows.py
factory/operator-scripts/session-brief.py
factory/operator-scripts/session-hook.py
bounds members: []
```

A separate `uv build --sdist` lists exactly the same three files under the
sdist's `operator/` (`rows.py`, `session-brief.py`, `session-hook.py`) and no
`bounds.yaml`.

## Diff

`git diff --stat` (new files are intent-to-add so they appear):

```
 docs/cli/README.md                                 |   1 +
 docs/cli/operator.md                               |  48 +++
 factory/cli/nouns/operator.py                      |  41 +++
 factory/cli/operator_run.py                        | 134 +++++++
 pyproject.toml                                     |  10 +
 specs/286-the-operator-serves-every-repository-ergane-builds/artifacts/
 us10-evidence.md                                   | 124 ++++++
 tests/test_286_us10_the_operator_scripts_ship_in_the_package.py | 399 ++++++++++++++++++++++++++++++++++++++++++++++++++
 7 files changed, 757 insertions(+)
```

Estimate from `git diff bd774bc40e114a976856beab70e7c99fddd6936e | wc -c`:
31,195 bytes, comfortably below the 96 KiB refusal. The factory's native
output/hygiene check is the measurement (D-081); it is not run here.
