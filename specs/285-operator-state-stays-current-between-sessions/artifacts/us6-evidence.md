# US6 evidence

## Failing control on unchanged implementation

Before editing `operator/session-brief.py`, at base
`b6ba2ae08e1122a070d46b5c44dda2eb06359e6d`:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us6_unreconciled_sessions_are_listed.py
```

Output excerpts (the assertion's whole-brief repr is omitted):

```text
collecting ... collected 1 item
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_every_unreconciled_session_has_its_process_state_and_reopen_command FAILED [100%]
>       assert "## Unreconciled prompts\n" in text
tests/test_285_us6_unreconciled_sessions_are_listed.py:113: AssertionError
FAILED tests/test_285_us6_unreconciled_sessions_are_listed.py::test_every_unreconciled_session_has_its_process_state_and_reopen_command
============================== 1 failed in 0.27s ===============================
```

Prompts were written through the real `rows.py` session verbs in a test-owned
database. The brief's live sources, clock, process checks and parent-process
lookup were replaced. Its checkout and both temporary brief folders were
test-owned. No live ops directory or factory CLI was used.
