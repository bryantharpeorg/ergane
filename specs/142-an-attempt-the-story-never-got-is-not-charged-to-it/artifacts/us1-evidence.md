# 142 US1 — evidence: a refused boundary is a status; a command that exited 127 stays FAIL

Produced in the worktree with `uv run python -c` (T011). Each case calls the real
executor, then `_to_result` on the outcome it returned. The first line of the
output is the module path, which shows the worktree's own `factory/verify/gates.py`
ran.

- **A. sandbox backend binary absent:** `BwrapGateExecutor.run` with
  `BWRAP_BACKEND_BINARY` pointed at a path that does not exist.
- **B. binary present, `uv` does not resolve:** a planted `git` is the backend
  binary, `PATH` holds only the planted directory, `_SYSTEM_FALLBACK_DIRS` is empty.
  This is the arm a production worker reaches.
- **C. command ran and exited 127:** `SubprocessGateExecutor.run` on `exit 127`.

The temporary directory in the tails (`/tmp/us1-evidence-…`) is the one
`tempfile.mkdtemp` created for that run.

```text
module: /home/tharpeboxadmin/code/ergane/.factory/worktrees/142-an-attempt-the-story-never-got-is-not-charged-to-it/us1/factory/verify/gates.py
A. sandbox backend binary absent
  outcome: exit_code=127 never_started=True timed_out=False
  result:  status=NEVER_STARTED exit_code=127
  tail:    "sandbox backend 'bwrap' not available: /tmp/us1-evidence-1ntpxzd4/no-such-bwrap missing on this host"
B. binary present, uv does not resolve
  outcome: exit_code=127 never_started=True timed_out=False
  result:  status=NEVER_STARTED exit_code=127
  tail:    "toolchain discovery failed: 'uv' was not found on this host, and the gate boundary cannot be built without it. Searched: /tmp/us1-evidence-1ntpxzd4/bin:/tmp/us1-evidence-1ntpxzd4/home/.local/bin:/tmp/us1-evidence-1ntpxzd4/empty. Install it or put it on the worker's PATH — the sandbox binds what discovery returns, never a hardcoded path."
C. command ran and exited 127 of its own accord
  outcome: exit_code=127 never_started=False timed_out=False
  result:  status=FAIL exit_code=127
  tail:    ''
```

Side by side, the exit code is identical (127) in all three cases. Only the
never-started field and the status differ:

| case | `outcome.never_started` | `result.status` | `result.exit_code` |
| --- | --- | --- | --- |
| A. sandbox binary absent | True | `NEVER_STARTED` | 127 |
| B. toolchain does not resolve | True | `NEVER_STARTED` | 127 |
| C. command ran, exited 127 | False | `FAIL` | 127 |
