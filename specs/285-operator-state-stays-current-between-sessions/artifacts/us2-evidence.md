# US2 evidence

The failing control ran before any production edit, against base
`311d7b87db6b929200c834a7acc76de2c4b8ed7c`, with only the new test present.
All databases and hook environments name temporary ops folders.

Command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
```

Pasted output (failure excerpt):

```text
tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_each_prompt_is_recorded_without_its_text FAILED [100%]
>       assert result.returncode == 0, result.stderr
E       AssertionError: /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us2/.venv/bin/python: can't open file '/home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us2/operator/session-hook.py': [Errno 2] No such file or directory
E       assert 2 == 0
FAILED tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py::test_each_prompt_is_recorded_without_its_text
============================== 1 failed in 0.17s ===============================
```

The factory's output/hygiene check and complete gates are left to the factory;
no factory CLI is invoked by this implementer.
