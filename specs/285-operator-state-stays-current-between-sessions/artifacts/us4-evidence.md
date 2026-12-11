# US4 development evidence

Failing control on unchanged implementation at 311d7b87db6b929200c834a7acc76de2c4b8ed7c (live sources stubbed; fixed clock):

```text
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file FAILED [100%]
>       assert len(text) <= 9500
E       AssertionError: assert 12060 <= 9500
0.13s setup    tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file
0.07s call     tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file
FAILED tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file
============================== 1 failed in 0.24s ===============================
```

The factory owns the native output check and declared gates; neither is run here.

Development command (all seven modules; one passing tool-output line per new test name (parameter cases remain in the full ignored log) and the final result):

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_operator_bounds.py
```

```text
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fifteen_hundred_asks_fit_rows_with_every_full_line_in_a_private_file PASSED [  0%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_parts_cover_every_section_once_and_whole_keeps_the_order PASSED [  0%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_a_part_builds_only_the_sources_it_needs[rows] PASSED [  1%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_row_tiers_keep_every_row_before_any_file[60-full] PASSED [  2%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_whole_moves_summaries_in_order_after_ids_and_keeps_bounds PASSED [  3%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fallback_is_exact_and_ignores_tmpdir[unset] PASSED [  4%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_both_unusable_folders_are_unchanged_and_report_reasons[symlink] PASSED [  5%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_private_folder_refuses_a_different_owner_without_chown PASSED [  8%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_failed_atomic_write_names_error_and_counts_and_preserves_other_entries[open] PASSED [  8%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_unwritten_whole_sections_are_explicit_and_include_counts[turn] PASSED [ 10%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_warning_measures_full_brief_and_never_changes_what_follows_it[1000-1] PASSED [ 11%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_over_one_string_but_under_percent_does_not_warn PASSED [ 12%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_invalid_knobs_are_notices_only[ERGANE_BRIEF_WINDOW_TOKENS-999-500000] PASSED [ 13%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_unavoidably_long_bounds_are_kept_and_explained PASSED [ 16%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_cleanup_only_removes_expired_regular_brief_names_in_both_folders[head] PASSED [ 16%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_cleanup_never_creates_a_missing_folder[head-None] PASSED [ 18%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_read_only_modes_do_not_open_create_write_or_remove_brief_folders[None---text] PASSED [ 19%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_nonmember_injects_nothing_and_never_opens_folders[None] PASSED [ 21%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_deadline_names_binding_timeout_and_other_sections_still_print[False] PASSED [ 22%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_source_timeout_before_deadline_remains_a_source_timeout PASSED [ 23%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_wake_keeps_status_lines_and_counts_all_events_with_computed_cuts[False] PASSED [ 24%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_wake_counts_every_unlisted_event_and_keeps_newest_first PASSED [ 25%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_wake_never_cuts_the_count_line_even_when_it_alone_is_too_long PASSED [ 25%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_public_runtime_equal_to_fallback_root_still_requires_private_runtime_parent PASSED [ 25%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_fallback_parent_without_sticky_bit_is_not_used PASSED [ 26%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_files_never_include_the_hook_session[None] PASSED [ 26%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_a_written_folder_is_opened_once_and_all_file_io_uses_its_descriptor PASSED [ 27%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_rows_leave_from_the_last_section_first_with_accurate_counts PASSED [ 27%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_whole_and_head_reserve_warning_space_even_when_warning_is_absent[None] PASSED [ 28%]
tests/test_285_us4_the_brief_fits_the_hook_and_warns.py::test_warning_trigger_is_strict_and_lists_five_largest_sections_and_all_row_sizes PASSED [ 29%]
============================= 236 passed in 15.95s =============================
```

Fixture output from the landed-source loader, 1,500 fresh asks, fixed clock and all live sources stubbed. The runtime and fallback folders are isolated under `.factory-tmp/us4-sample`; no real brief folder is accessed. Sizes include every injected character. Only the first 20 lines of each part are recorded:

```text
head: 1319 characters; first 20 lines follow:
# Ergane operator brief, 12:00 PM CST Dec 15 (SessionStart: startup)
!! BRIEF SIZE WARNING: the full brief is 182,328 characters, about 52,094 tokens: 10.42% of the 500,000-token window, over the 1% warning line (ERGANE_BRIEF_WARN_PERCENT).
!! Largest sections: Open asks 181,538 characters (~51,868 tokens), Operators 170 characters (~49 tokens), Peer drops from plate-solver, last 14 days 61 characters (~18 tokens), Bounds (operator/bounds.yaml) 48 characters (~14 tokens), Work in progress 42 characters (~12 tokens).
!! By kind of row: 1500 asks 181,499 characters (~51,857 tokens), 0 grants 0 characters (~0 tokens), 0 queued 0 characters (~0 tokens), 0 work 0 characters (~0 tokens).
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.
This is part 1 of 3; part 2 (open rows) and part 3 (live summaries) arrive as separate strings, and a missing one means its hook failed.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
fixture source

## Wake daemon (dry-run)
fixture source

## Bounds (operator/bounds.yaml)
fixture source

rows: 9492 characters; first 20 lines follow:
# Ergane operator brief, part 2 of 3: open rows
Shortened to fit Claude Code's 10,000-character hook limit: row lines to ids. 733 rows are listed only in /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us4/.factory-tmp/us4-sample/run/ergane-brief/brief-rows.md (181,648 characters), which holds every line in full. What is only in that file is not in this context until the file is read. --sizes prints it: cd /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us4/.factory-tmp/us4-sample/checkout && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null

## Open asks
1500 open, oldest first.
- ask-0000
- ask-0001
- ask-0002
- ask-0003
- ask-0004
- ask-0005
- ask-0006
- ask-0007
- ask-0008
- ask-0009
- ask-0010
- ask-0011
- ask-0012
- ask-0013
- ask-0014

summaries: 196 characters; first 20 lines follow:
# Ergane operator brief, part 3 of 3: live summaries

## Peer drops from plate-solver, last 14 days
fixture source

## Open PRs
fixture source

## Findings
fixture source

## Specs
fixture source

```

Assembled diff at latest handoff:

```text
 operator/session-brief.py                          | 464 ++++++++++++-
 .../artifacts/us4-evidence.md                      | 209 ++++++
 tests/test_280_us3_the_brief_shows_the_wake.py     |  40 +-
 tests/test_281_us3_the_brief_reads_rows.py         |   4 +-
 tests/test_282_us2_a_turns_tools_are_closed.py     |   3 +-
 ...st_285_us4_the_brief_fits_the_hook_and_warns.py | 731 +++++++++++++++++++++
 6 files changed, 1406 insertions(+), 45 deletions(-)
```

## Attempt 2: gate failure diagnosis and development recheck

The saved gate traceback in
`.cache/parallel-fb300bb444f04d56937996644e2f1c75/worker-3/record/artifacts/child-output.txt`
shows the spec-274 test's SQLite WAL checkpoint changing its file snapshot:

```text
>       assert _tree(world.root) == before
E       AssertionError: assert {'attestation...58, 950), ...} == {'attestation...58, 950), ...}
E         Differing items:
E         {'attestation.db-wal': (1796962048311437438, 0)} != {'attestation.db-wal': (1796962048258437236, 309032)}
E         {'attestation.db': (1796962048301437400, 135168)} != {'attestation.db': (1796962048104436648, 4096)}
```

Those files belong to the rollup fixture; neither the rollup implementation nor
its test imports the brief or is in US4's write scope. No rollup code, test or
gate was changed. A focused recheck of that exact test, using the required
temporary-folder recipe:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_274_us4_a_landed_spec_gets_its_rollup.py::test_roll_up_spec_writes_a_verified_archive_by_digest_once_and_never_under_the_cwd
```

```text
tests/test_274_us4_a_landed_spec_gets_its_rollup.py::test_roll_up_spec_writes_a_verified_archive_by_digest_once_and_never_under_the_cwd PASSED [100%]
============================== 1 passed in 0.22s ===============================
```

The seven-module development command above was rerun against the preserved US4
implementation; raw output is in `.factory-tmp/us4-retry-development.log`:

```text
============================= 236 passed in 15.91s =============================
```

The isolated PASS does not replace the failed gate result. The factory still
owns the fresh declared-gate run and native output measurement. No factory CLI
or complete gate was run during this attempt. The implementation and fixture
outputs recorded above are unchanged.

## Attempt 3: recurring baseline blocker

The second gate failed the same spec-274 assertion, with the same database/WAL
changes. The seven-module development command above passed again, with raw
output in `.factory-tmp/us4-attempt3-development.log`:

```text
============================= 236 passed in 15.85s =============================
```

The exact spec-274 test also passed alone again (1 passed in 0.22s). That does
not resolve the twice-failed independent gate. A focused diagnostic reproduced
its snapshot changes without loading the brief or any changed test. It used the
existing `_target`, `_seed`, `_tree` and `roll_up_spec`, disabled automatic garbage
collection while seeding, then called `gc.collect()` between the snapshot after
the first rollup and the second rollup. Its disposable fixture was under
`.factory-tmp/diagnosis`; it changed no source or gate. Tool output:

```text
Same archive: True
attestation.db before: (1796963965223683925, 4096) after: (1796963965322684373, 135168)
attestation.db-wal before: (1796963965292684237, 309032) after: (1796963965324684381, 0)
```

`journal.py`'s write functions use `with connect(path)`, SQLite's transaction
context manager, without closing the returned connection. Deferred collection
can therefore checkpoint their WAL between the rollup test's snapshots. The
diagnostic deliberately exposes that cleanup; it supplies neither a gate PASS
nor a waiver. The journal, rollup implementation and failing test are all
byte-identical to frozen base `311d7b8` (`git diff` for those three paths is
empty), and none is in US4's allowed writes. No attempt was made to change them,
weaken the snapshot assertion, alter collection, or change the gate.

The implementation remains preserved. An Operator decision is required between
a separate baseline connection-lifetime repair followed by re-dispatch, and
refining this slice to authorize that repair here; the former keeps the story
bounded. The in-flight ferry could not be used: writing
`$ATTEMPT_ARCHIVE/question` raised `FileNotFoundError` because the attempt archive
directory does not exist. The final handoff uses `## OPERATOR QUESTION`.

## Operator-authorized journal repair

The Operator answered the previous attempt's question by widening US4 to
`factory/attestation/journal.py`: replace every `with connect(path) as
connection:` with `with closing(connect(path)) as connection, connection:`
and rerun both gates. All eight write contexts now use that form. The inner
connection context still commits or rolls back before the outer `closing`
closes it; using `closing` alone would lose implicit commits. No spec-274 test,
tree-snapshot assertion, gate or other factory source was changed.

SQLite's connection context manages a transaction but does not close the
connection. The leaked write connections kept the WAL alive until garbage
collection, allowing a checkpoint to change the database and truncate its WAL
between two read-only rollup snapshots. Closing on exit performs that cleanup
before returning from each write, rather than during a later read.

Before editing, the same diagnostic was reproduced using spec 274's existing
`_target`, `_seed`, `_tree` and `roll_up_spec` helpers. Automatic garbage
collection was disabled while seeding, the first rollup's snapshot was taken,
then explicit `gc.collect()` ran before the second rollup and snapshot. Only a
disposable fixture under `.factory-tmp/` was used. Raw tool output:

```text
Same archive: True
Snapshot changes: {'attestation.db': ((1796992458719439344, 4096), (1796992458820439491, 135168)), 'attestation.db-wal': ((1796992458788439445, 309032), (1796992458823439496, 0))}
    assert after == before
AssertionError
```

After the eight context replacements, the unchanged diagnostic passed:

```text
Same archive: True
Snapshot changes: {}
Snapshot unchanged across explicit collection: PASS
```

The diagnostic script and full logs remain outside the judged patch, in
`.factory-tmp/us4-wal-control.py`, `us4-wal-before.log` and `us4-wal-after.log`.
This retry follows the Operator's explicit complete-gate instruction; the
earlier attempts' statements above about not running gates are historical.
The native output measurement remains the factory's responsibility, and no
factory CLI is run here.

The development command above, with
`tests/test_274_us4_a_landed_spec_gets_its_rollup.py` appended, passed with the
repair (`.factory-tmp/us4-repair-development.log`):

```text
tests/test_274_us4_a_landed_spec_gets_its_rollup.py::test_roll_up_spec_writes_a_verified_archive_by_digest_once_and_never_under_the_cwd PASSED [ 97%]
============================= 246 passed in 18.19s =============================
```

Both complete checks requested by the Operator are the current parallel gate
(`ergane.yaml`) and the legacy serial command (`factory.yaml`), unchanged:

```bash
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base"
```

The first complete parallel run after the repair finished with one unrelated
environment failure (`.factory-tmp/us4-repair-parallel-gate.log`):

```text
parallel gate records: .cache/parallel-a529bda5104345fd8a7ebd0d9a11497c
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only']"]}
```

Its traceback shows the tool shell's inherited terminal variable, which the
Antigravity test fixture does not clear:

```text
E         Left contains 1 more item:
E         {'TERM': 'dumb'}
tests/test_config.py:638: AssertionError
```

The raw call event for the formerly failing rollup test in that complete run
was `passed`. No test or adapter source was changed for the terminal failure.
Both complete commands are rerun with `env -u TERM` before `uv`, using a
noninteractive environment and keeping all tests, assertions and gate logic.
