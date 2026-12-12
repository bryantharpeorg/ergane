# US1 development evidence

Production base: `bd774bc40e114a976856beab70e7c99fddd6936e`. Only US1's declared six paths changed.
The frozen schema-2 DDL was copied before editing `rows.py`; schema 1 comes
from 285's module by path. Every new test isolates the five declared state
and home variables beneath its temporary folder, including subprocesses.

The exact development command, run before production edits and again after
implementation:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us1_every_row_belongs_to_one_repository.py tests/test_281_us1_asks_grants_and_work_are_rows.py tests/test_285_us1_rows_keep_their_time_session_and_review.py tests/test_281_us2_a_queued_action_is_claimed_once.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
```

Unchanged-base negative controls (only the new migration tests added).
Both return 2 because the base has no `repo` verb. Selected raw output:

```text
FAILED tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[1]
FAILED tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[2]
=================== 2 failed, 787 passed in 76.34s (0:01:16) ===================
```

Final development run, selected new test names and the complete run's total:

```text
tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[1] PASSED [  0%]
tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[2] PASSED [  0%]
tests/test_286_us1_every_row_belongs_to_one_repository.py::test_queue_uses_its_grant_without_scope_and_only_ergane_may_queue PASSED [  4%]
tests/test_286_us1_every_row_belongs_to_one_repository.py::test_turn_owner_applies_to_new_rows_and_existing_work_in_both_directions[plate-solver] PASSED [  4%]
tests/test_286_us1_every_row_belongs_to_one_repository.py::test_file_and_isolated_source_migrate_schema_one_identically[1] PASSED [  8%]
======================== 869 passed in 80.37s (0:01:20) ========================
```

Raw `git diff bd774bc40e114a976856beab70e7c99fddd6936e --stat`:

```text
 operator/README.md                                 |  19 +-
 operator/rows.py                                   | 200 +++++-
 .../artifacts/us1-evidence.md                      |  50 ++
 .../test_281_us1_asks_grants_and_work_are_rows.py  |  10 +-
 ..._us1_rows_keep_their_time_session_and_review.py |  18 +-
 ..._286_us1_every_row_belongs_to_one_repository.py | 681 +++++++++++++++++++++
 6 files changed, 951 insertions(+), 27 deletions(-)
```

Raw diff estimate (`git diff bd774bc40e114a976856beab70e7c99fddd6936e | wc -c`): 65078 bytes.
This is an estimate; the factory owns the native output measurement.
The declared handoff gates and independent pipeline were left to the factory.
No live operator database, checkout, hooks or floor was used or changed.
