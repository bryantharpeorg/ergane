# Plan: A hung test server start is tried again

## Reviewed source

Reviewed at `1f5aa27e1d9c18286938d771265ad3d0c4826c46` on `ergane-buildout`. The symbol
governs and the line is a hint (constitution Principle X).

- `tests/conftest.py:99` — `_retrying_start` wraps one SDK function and retries it on the SDK's words. `retrying_start_time_skipping` and `retrying_start_local` call it, each with its own words. The end of that block installs both on `WorkflowEnvironment`.
- `tests/conftest.py:1156` — `_phase_limit` ends a stuck test: an alarm calls `pytest.fail`, which raises an exception that is no `Exception` (it derives from `BaseException`).
- `tests/test_time_skipping_start_retries.py:46` — `_Scripted` is a stand-in for the SDK's function that fails with given errors in order.
- `scripts/ci_evidence/parallel_gate.py:239` — `process_table` reads every process from `/proc`: its parent (`ppid`) and its start time (`start`). `scripts/ci_evidence/parallel_gate.py:263` — `signal_owned` signals the processes of such a table, each only if its start time still matches.
- `tests/test_worker_versioning.py:269` turns a `RuntimeError` from `start_local` into a skip. `tests/test_supervision_managed_temporal.py:40` has a retry loop of its own around `start_local`, on a `RuntimeError` with the SDK's words.

What the SDK does (temporalio 1.31.0, read in its source and seen in runs):

- It starts the server as a direct child of the test process, then tries to connect 50 times, 100 ms apart. A connection attempt has no limit of its own.
- It does not stop the child when it gives up or is cancelled. It stops a server itself with `SIGKILL`, and it collects a child that was killed.
- It downloads to `temporal-….downloading` in the download folder and renames that file when it is complete. The download runs in a thread that a cancellation does not reach, so an abandoned one goes on and is never renamed.
- A start that finds such a file waits until the file has not grown for more than 60 seconds. Then it removes the file and downloads again.
- The folder is `download_dest_dir`, or else Rust's `std::env::temp_dir()`: `TMPDIR`, or `/tmp`. It is read at each start.

A throwaway prototype of this design changed about 45 lines of `tests/conftest.py`. With the
port held once, with the first download stalled, and with the first download at a steady
300 KB a second, both starts succeeded after 60 to 62 seconds and left no server. Without the
deletion of the unfinished download, the slow one failed after three tries. The existing tests
passed.

## Design

All of it is in `tests/conftest.py`.

**The limit.** Add `TEST_SERVER_START_LIMIT_S = 60.0` beside `TEST_SERVER_START_ATTEMPTS`,
with a comment that gives both bounds:

- Not much lower: a first start downloads up to 41 MB, and a busy hosted runner is slow.
- Not much higher: three tries have to end inside `ASYNC_PHASE_LIMIT_S`, with room for the
  rest of the test's setup.

**One try.** In `_retrying_start`, run each try inside `asyncio.timeout`. The try was given up
when the timeout object says `expired()` and what came out is a `TimeoutError`. A
`TimeoutError` without `expired()` is the try's own, and is raised at once.

**The tried start's processes.** Take `process_table()` before the try. When the try ends with
any exception, take it again. The try's processes are the rows whose `ppid` is this process and
whose pid was not in the first table with the same `start`. Give them to `signal_owned` with
`SIGKILL`. Do not wait for them to end.

This tells a try's server from every other process because one test runs at a time in a
process, and no test starts two servers at once. Say so in a comment.

**The tried start's downloads.** In the same way, list `temporal-*.downloading` in the download
folder before the try, and when the try ends with any exception, delete the ones whose
names are new (`missing_ok=True`). The folder is `kwargs.get("download_dest_dir")`, or else
`os.environ.get("TMPDIR")`, or else `/tmp`. Do this and the processes first, and only then
decide whether to try again or raise. Say in a comment why: the abandoned download goes on, and
the next try would wait for it.

**The last failure.** `_retrying_start` also takes the start's name. The message is one or two
sentences: the start's name, that it never answered, how many tries were made and how long each
one had, and that the cause is the server and not the test (a held port, or a download that is
slow or stopped).

**The docstrings** of `_retrying_start` and of the test module say what is retried. Bring them
up to date.

## Traps

1. **`tests/conftest.py` is loaded by every test.** A mistake there fails the whole suite. Import `scripts.ci_evidence.parallel_gate` inside the function that uses it, not at the top: it pulls in the gate's code, and nested pytest sessions load this file too.
2. **Never clean up in a `finally`.** The try that succeeds has a new child as well, and it is the server the test is about to use. Clean up only on an exception.
3. **Catch `BaseException` to clean up, and raise it again.** A cancellation and `pytest.fail` are not `Exception`s. When the phase limit goes off during a start, the test's teardown cancels the start, so the cancelled path is the one that runs then.
4. **The last failure is a `TimeoutError`, not a `RuntimeError`.** `tests/test_worker_versioning.py` turns a `RuntimeError` into a skip, so a hang would pass as "no dev server available". Do not put the SDK's words in it either.
5. **Do not match processes by name.** Other gate workers and other gates run the same server on the same machine.
6. **Read the limit when the start is called, not when it is wrapped**, so that a test can shorten `TEST_SERVER_START_LIMIT_S` with `monkeypatch.setattr`. Never let a test wait a minute. **But do not shorten it in a test that cancels a start** (scenarios 5, 7 and 9): there the stand-in sets an `asyncio.Event` when it is running, and the test waits for that event and then cancels. With a short limit the second try can begin first, and the test is flaky.
7. **The new tests must be able to fail on the unchanged code.** Import the module (`from tests import conftest`) and set the limit with `raising=False`. Importing the new name directly fails at collection there, which proves nothing. On the unchanged code a hang ends at the phase limit, so set `ERGANE_TEST_PHASE_LIMIT_S=5` for that run and wait at most 2 seconds for anything else.
8. **No test may need a server that starts quickly, or the internet.** In scenario 4 the test itself holds the port (`socket.create_server`; it need not accept) and passes it as `port`. The server program is a shell script that appends `$$` to a file and then runs `exec sleep 60`, passed as `dev_server_existing_path` or `test_server_existing_path`. Without `exec` the sleep is a process of its own and is left behind. Only that test needs a limit as long as one second.
9. **A stand-in begins its process with `subprocess.Popen` and keeps the object.** In scenario 5 the second try waits for the first try's process (`wait(timeout=2)`) before it returns, and checks that the result is `-SIGKILL`: checked only after the start has ended, it does not show that the process ended before the second try. Where there is no second try, use `wait(timeout=2)` after the start has ended and check for `-SIGKILL`: the start does not wait for the process, so a check made at once is flaky. In scenario 6 wait for the first try's process first, and only then check that the others still run: a process that was just killed can look alive for a moment. In scenario 4 the processes are the SDK's, so poll `/proc` and count a zombie (state `Z`) as ended.
10. **Each test ends its own processes**, also when it fails. On the unchanged code the stand-ins' processes are left running, which is the fault itself.
11. **For the process that another process begins during the try** (scenario 6), start a helper before the start, have it begin a child when the stand-in tells it to, and end both afterwards. A child whose parent has ended can be given to a new parent, so keep the helper alive.
12. **The existing tests stay as they are.** `_Scripted` may learn to hang, and `retrying_start_local(start)` and `retrying_start_time_skipping(start)` keep taking one argument.
13. **Run the development command, not the whole suite.** The factory runs the declared gates after you stop. Do not run `ergane`, `temporal`, `claude` or `codex` at any point.
14. **The judge sees only the diff and the gate results.** Each scenario is proved by a test in the diff. Name each test after its scenario, for example `test_us1_s2_...`.

15. **Do not use `tempfile.gettempdir()` for the download folder.** It remembers its first answer, and the SDK reads `TMPDIR` each time.

The story is about 60 lines in `tests/conftest.py` and 250 lines of tests: 15 to 25 KB with
evidence. If it passes 40 KB, stop and ask rather than trimming.

## Refinement Record

```yaml
version: 1
reviewed_revision: 1f5aa27e1d9c18286938d771265ad3d0c4826c46
stories:
  US1:
    tests:
    - path: tests/test_time_skipping_start_retries.py
      status: existing
      disposition: preserve
      assertion: The suite installs the retry on both SDK functions; a try that fails with the SDK's words is retried with a fresh start, the last such failure is the test's own, and any other failure is raised at once; a real test server still starts and stops. The story adds its nine scenarios to this file.
      decision: spec.md FR-007
    - path: tests/test_a_hung_test_fails_by_name.py
      status: existing
      disposition: preserve
      assertion: A test phase that never ends fails by name at the phase limit, and the session goes on.
      decision: spec.md FR-007
    - path: tests/test_supervision_managed_temporal.py
      status: existing
      disposition: preserve
      assertion: A managed server's start retries a port that was taken, and its state survives a restart.
      decision: spec.md FR-004
    preserved_behavior:
    - A start that succeeds at its first try returns the same environment and leaves its server running.
    - A try that fails with the SDK's words is retried up to three tries in all.
    checks:
      development:
      - uv run pytest -q -p no:cacheprovider tests/test_time_skipping_start_retries.py tests/test_a_hung_test_fails_by_name.py tests/test_supervision_managed_temporal.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After landing, run the three reproductions (a held port, a stalled download and a slow one) on a checkout of the landed code. No worker deploy is needed: each story''s gate runs the tests of its own tree.'
    writes:
    - tests/conftest.py
    - tests/test_time_skipping_start_retries.py
    - specs/321-a-hung-test-server-start-is-tried-again/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
