# US1 development evidence

Unchanged production base: `bd774bc40e114a976856beab70e7c99fddd6936e`.
The development command listed in the US1 Refinement Record ran before any
production edit, with only the two new migration controls added. Both old
schemas refuse the absent `repo` verb. Selected raw output:

```text
E       assert 2 == 0

=========================== short test summary info ============================
FAILED tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[1]
FAILED tests/test_286_us1_every_row_belongs_to_one_repository.py::test_first_repo_write_migrates_each_old_schema_without_changing_a_row[2]
=================== 2 failed, 787 passed in 76.34s (0:01:16) ===================
```

The factory owns the native output check and handoff gates; neither was run here.
