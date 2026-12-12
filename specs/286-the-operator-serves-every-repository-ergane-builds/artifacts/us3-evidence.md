# US3 evidence

Assignment base: `7a29b06958cc67c88a02d01196f8bb521e75ca0c`.
Resolved source anchors by symbol; US2 has moved the brief's line numbers.
Only the four US3 paths are changed. All state used below is temporary.

Before implementation, the new control ran against the unchanged brief and
hook, with rows written through rows.py, a fixed clock and stubbed live reads:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us3_each_repository_sees_its_own_rows.py
```

```text
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_open_asks_are_scoped_before_the_brief_counts_them[in-process] FAILED [ 50%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_open_asks_are_scoped_before_the_brief_counts_them[isolated-source] FAILED [100%]
>       assert body.splitlines()[0] == "1 open, oldest first."
E       AssertionError: assert '3 open, oldest first.' == '1 open, oldest first.'
============================== 2 failed in 0.22s ===============================
```

The prescribed development command (full output kept in the ignored
`.factory-tmp/us3-development.log`):

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us3_each_repository_sees_its_own_rows.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py > .factory-tmp/us3-development.log 2>&1
```

All 32 new parameter cells ran in that command: both in-process and isolated
`python3 -I -c` source, with explicit temporary environments and a fixed clock.
One passing cell per new test is excerpted below. US2 and the preserved modules
were unedited.

```text
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_open_asks_are_scoped_before_the_brief_counts_them[in-process] PASSED [  0%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_other_repository_counts_exclude_closed_repositories_and_own_rows[in-process] PASSED [  0%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_other_repository_counts_include_fifteen_unscoped_home_asks[in-process] PASSED [  0%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_other_repository_counts_are_in_slug_order_and_disappear_when_empty[in-process] PASSED [  1%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_repository_hook_records_every_event_and_session_lends_its_scope[in-process] PASSED [  1%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_every_row_and_session_section_uses_its_own_scope_and_counts[in-process] PASSED [  2%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_legacy_schemas_belong_only_to_ergane_without_migration[in-process-1] PASSED [  2%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_rejected_membership_never_loads_rows_or_records_any_event[in-process-ergane-cwd] PASSED [  3%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_unregistered_repository_with_no_database_is_silent[in-process] PASSED [  4%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_named_project_hook_uses_the_repository_checkout[in-process] PASSED [  4%]
tests/test_286_us3_each_repository_sees_its_own_rows.py::test_home_hook_keeps_285_membership_and_stop_reason[in-process-None] PASSED [  5%]
============================= 542 passed in 47.02s =============================
```

Actual `other_repos_line()` output from temporary fixtures using this test's
writer and setup (7 active plate-solver asks, 2 closed old-repo asks; then
16 Ergane asks, 15 with no scope row):

```text
Other repositories' open asks: plate-solver 7. Each repository's brief lists its own; --sizes --repo <slug> prints one.
Other repositories' open asks: ergane 16. Each repository's brief lists its own; --sizes --repo <slug> prints one.
```

`git diff 7a29b06958cc67c88a02d01196f8bb521e75ca0c --stat`:

```text
 operator/session-brief.py                          |  64 +++-
 operator/session-hook.py                           |  24 +-
 .../artifacts/us3-evidence.md                      | 100 +++++
 ...st_286_us3_each_repository_sees_its_own_rows.py | 423 +++++++++++++++++++++
 4 files changed, 601 insertions(+), 10 deletions(-)
```

The implementation checkpoint's raw diff estimate was 33,174 bytes; this is
only an estimate. The factory's native output/hygiene check and declared gates
remain the handoff authority. No factory CLI or complete declared gate was run.

## Retry after the factory gate failure

The supplied factory record failed only
`test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work`.
Its saved worker output shows two escalation requests where `assert_one_page`
expected one (`ValueError: too many values to unpack (expected 1, got 2)`).
No forge, workflow or existing test code was changed by US3.

Focused diagnostic, with output in `.factory-tmp/us3-retry-forge-outage.log`:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work
```

```text
tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work PASSED [100%]
============================== 1 passed in 0.98s ===============================
```

The failure did not reproduce in isolation. The prescribed development command
above then ran again unchanged; output is in
`.factory-tmp/us3-development-retry.log`:

```text
============================= 542 passed in 44.47s =============================
```

This retry changes only this evidence. The full declared gate remains for the
factory to rerun; the isolated pass does not replace its verdict.
