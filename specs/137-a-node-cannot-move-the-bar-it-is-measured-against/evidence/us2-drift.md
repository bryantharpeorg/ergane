# US2 drift recordings

Four calls through `ActivityEnvironment.run(record_verification)` against a real
fixture repository and attached node worktree, read back with SQLite. All use
one operator-side snapshot (`# dispatch snapshot\n`); the pinned base carries
`# base spec\n`. The absent case uses the commit before that file was added.
The unknown-pin case leaves an edited worktree file in place. Output:

```jsonl
{"case": "node edit against base", "returned_criteria_drift": true, "stored_criteria_drift": 1, "criteria_sha256": "91b9d89dc6dac231160c5a2391ad4ee70b09c7844a799bb3a5632ef350e13b0c"}
{"case": "worktree equals base; snapshot differs", "returned_criteria_drift": false, "stored_criteria_drift": 0, "criteria_sha256": "91b9d89dc6dac231160c5a2391ad4ee70b09c7844a799bb3a5632ef350e13b0c"}
{"case": "worktree and base both absent", "returned_criteria_drift": false, "stored_criteria_drift": 0, "criteria_sha256": "91b9d89dc6dac231160c5a2391ad4ee70b09c7844a799bb3a5632ef350e13b0c"}
{"case": "unknown base; worktree edited", "returned_criteria_drift": false, "stored_criteria_drift": 0, "criteria_sha256": "91b9d89dc6dac231160c5a2391ad4ee70b09c7844a799bb3a5632ef350e13b0c"}
```

Before adding the comparison, with the optional input fields present, the
behavior tests failed on false drift flags (full logs kept outside the patch):

```text
FAILED tests/test_verify_activities.py::test_worktree_edit_drifts_but_an_unchanged_base_copy_does_not
FAILED tests/test_verify_activities.py::test_absence_on_both_sides_is_quiet_but_either_deleted_copy_is_drift
FAILED tests/test_verify_activities.py::test_a_spec_created_only_in_the_worktree_is_drift_without_an_operator_path
```

Citations were resolved by symbol where US1 moved their lines. `load_criteria`
and `_run_node` retain snapshot-once behavior without changes.

```text
$ uv run pytest -q -o addopts= tests/test_verify_activities.py tests/test_interpreter.py
195 passed in 87.51s (0:01:27)
```
