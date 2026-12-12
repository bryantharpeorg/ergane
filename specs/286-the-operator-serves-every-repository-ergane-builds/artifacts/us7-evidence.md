# US7 evidence — `ergane operator uninstall` and `ergane operator status`

Assignment base: `13521bf6620e8827e73ca96210ccdf77ce5fcbd8`.

## Failing control (test first)

Written before the implementation, run with the temp-folder recipe:

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q \
  -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" \
  tests/test_286_us7_operator_uninstall_and_status.py -x
```

The first control fails because the noun has no `uninstall` verb at the base:

```
E       AssertionError: usage: ergane operator [-h] {run,install} ...
E         ergane operator: error: argument verb: invalid choice: 'uninstall' (choose from run, install)
E
E       assert 2 == 0

tests/test_286_us7_operator_uninstall_and_status.py:98: AssertionError
=========================== short test summary info ============================
FAILED tests/test_286_us7_operator_uninstall_and_status.py::test_uninstall_closes_removes_current_and_keeps_one_edited_entry
!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!!
============================== 1 failed in 0.40s ===============================
```

That is the expected red: no uninstall verb, `remove_entries`, status verb or
operator-row read exists at the assignment base.

## Passing development command

After the source, test and documentation edits:

```
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q \
  -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" \
  tests/test_286_us7_operator_uninstall_and_status.py \
  tests/test_286_us6_ergane_operator_installs_a_repository.py \
  tests/test_ergane_cli.py
```

Result:

```
============================== 283 passed in 4.02s ==============================
```

The new module holds 10 tests (11 with the `closed`/`unknown` parametrization):

- `test_uninstall_closes_removes_current_and_keeps_one_edited_entry` — US7-S1:
  close-repo first, current groups removed, the hand-edited Stop entry kept and
  named, only that entry left in the manifest, other keys and mode `0640` kept,
  `ergane` still active.
- `test_uninstall_removes_a_created_empty_settings_file_and_second_has_nothing` —
  US7-S1: a settings file install created is removed when it is left empty,
  the repository leaves the manifest, and a second uninstall prints
  `nothing to remove for <path>` and changes nothing.
- `test_a_deleted_session_start_part_is_missing_not_changed` — US7-S2: the
  hand-deleted middle SessionStart part is dropped as missing, not kept as
  changed, and the manifest record goes.
- `test_uninstalling_ergane_removes_entries_and_keeps_it_active` — US7-S3:
  the home repository's entries go and its row stays active.
- `test_a_rows_refusal_other_than_closed_or_unknown_stops_before_writes` —
  US7-S1: a `rows.py` database refusal stops the verb with settings and
  manifest bytes unchanged.
- `test_an_already_closed_or_unknown_repository_is_not_a_failure[closed]` and
  `[unknown]` — US7-S1: close-repo's two non-fatal reports leave the removal
  to proceed.
- `test_status_reports_each_repository_and_writes_nothing` — US7-S4: exact
  lines for an active Ergane checkout and a closed repository whose recorded
  executable is gone, with state, ops, settings, manifest and database bytes
  unchanged.
- `test_status_reports_an_absent_row_and_no_manifest` — US7-S4: a manifest
  record with no row reads `row: absent`, and no manifest prints the install
  hint.
- `test_docs_document_uninstall_and_status_with_the_plans_sentence` — US7-S5:
  the exact plan sentence and the uninstall/status line grammar.

The US6 module passes unedited, as `test_ergane_cli.py` does. A further
adjacent run of `tests/test_operator_instructions.py`,
`tests/test_distribution_rename.py` and
`tests/test_286_us10_the_operator_scripts_ship_in_the_package.py` gave:

```
============================== 72 passed in 1.44s ==============================
```

## Diff size (estimate, not the factory's measurement)

`git diff --stat` for tracked files:

```
 docs/cli/operator.md          |  41 +++++++++++++++++++++++++++++++++-
 factory/cli/nouns/operator.py |  24 ++++++++++++++++++
 factory/cli/operator_hooks.py | 174 ++++++++++++++++++++++++++++++++++++++
 3 files changed, 237 insertions(+), 2 deletions(-)
```

The untracked new test module is 10,888 bytes, and this evidence file is about
4.7 KB. `git diff 13521bf6620e8827e73ca96210ccdf77ce5fcbd8 | wc -c` is 12,308
bytes, so the assembled-source estimate is about 27 KB, comfortably below the
preferred 65,536-byte bound and the 98,304-byte refusal ceiling. The factory's
native output check remains the binding measurement.