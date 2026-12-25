---
state: landed
fixes:
  - tests/a-temporal-test-server-start-that-never-answers-is-never-retried-and-fails-the-gate
---

# A hung test server start is tried again

## Scope and authority

Bryan asked for this spec and for its build on 2026-12-25. It has one story, and it changes
test code only.

Words used here:

- A **start** is one call of `WorkflowEnvironment.start_local` or
  `WorkflowEnvironment.start_time_skipping`, the Temporal SDK's two ways to run a test
  server.
- A **try** is one run of the SDK's own function. `tests/conftest.py` wraps both, so one
  start can take up to three tries (`TEST_SERVER_START_ATTEMPTS`).
- The **SDK's words** are `TEST_SERVER_START_FAILED` and `DEV_SERVER_START_FAILED` in
  `tests/conftest.py`: what the SDK says when a server does not come up within five seconds.
- An **unfinished download** is a file named `temporal-*.downloading`, which the SDK writes
  while it downloads a server. Its **download folder** is the start's `download_dest_dir`, or
  else the folder that the environment variable `TMPDIR` names, or else `/tmp`.
- The **phase limit** is `ASYNC_PHASE_LIMIT_S`, 300 seconds. A test whose setup, call or
  teardown takes longer fails.

## What happens today

A try that fails with the SDK's words is tried again. A try that never returns is not: it
waits until the phase limit fails the test, and one failed test fails the story's whole gate.
On 2026-12-25 that cost epic 320 its first attempt, on one test of 15,311. The next attempt
passed the same code.

The SDK waits without a limit in two places, and both were reproduced:

- **Something else holds the port.** The SDK asks its new server for an answer. When another
  program holds the port, accepts the connection and says nothing, the SDK waits for it.
- **The download is slow or stops.** Every gate worker downloads the servers its tests need
  into an empty temp folder of its own. Of 40 fresh downloads on 2026-12-25, 37 took less than
  7 seconds, and the other three took 64, 228 and 233. A new download beside a slow one was
  fast again.

Which of the two stopped epic 320 was not recorded. The download is the more likely one: the
test that hung is the first, in file order, that needs that version of the server.

An abandoned try also leaves two things behind:

- **Its server keeps running**, because the SDK does not stop it. That happens on a hang, and
  also when the SDK gives up after five seconds, which is retried today.
- **Its download keeps going.** Nothing uses the file when it is complete, but the next try
  waits for it for as long as it grows and for a minute after. So with a time limit alone,
  one slow download can use up all three tries, and fail a start that succeeds today.

## User Scenarios & Testing

### User Story 1 - A server start that hangs is stopped and tried again (Priority: P1)

As the owner, I want a test server start that never answers to be tried again, so that one
stuck start does not fail a story's gate.

**Why this priority**: every gate starts these servers many times, and one hang costs an
attempt.

**Independent Test**: in-process, with stand-ins for the SDK's functions and a short limit.
One test runs the real SDK against a held port, with a small script as the server.

**Acceptance Scenarios**:

1. **Given** a try that never returns, then one that fails with the SDK's words, then one that returns an environment, **When** either start is called with a shortened limit, **Then** it returns that environment after exactly three tries.
2. **Given** three tries that never return, **When** either start is called with a shortened limit, **Then** it raises a `TimeoutError` after exactly three tries, and the message holds the start's own name (`WorkflowEnvironment.start_local` or `WorkflowEnvironment.start_time_skipping`), the words `never answered`, the number of tries and the limit.
3. **Given** two tries that never return and a third that fails with the SDK's words, **When** either start is called, **Then** it raises that third failure, the same object.
4. **Given** the real SDK, a port held by a listening socket that never answers, and a script that records its process id and sleeps as the server program, **When** either start is called for that port with a shortened limit, **Then** it raises the `TimeoutError` of scenario 2, at least one process id was recorded, and none of the recorded processes still runs.
5. **Given** a first try that begins a process and then never returns, fails with the SDK's words, fails in another way, or is cancelled from outside, **When** the second try begins, or the start ends without one, **Then** that process has already been sent `SIGKILL`.
6. **Given** a start whose first try begins a process and never returns, and whose second try begins a process and returns an environment, **When** the start has returned and the first process has ended, **Then** the second try's process still runs. **And** so do a process that the test began before the start, and one that another process began during the first try.
7. **Given** a try that fails with other words, with a `TimeoutError` of its own, or with the exception that `pytest.fail` raises, **When** either start is called, **Then** that same object is raised after one try. **And** a start that is cancelled from outside during its first try ends cancelled after one try.
8. **Given** the suite's own values, **When** they are read, **Then** the limit for one try is 60 seconds, and all tries together take less than `ASYNC_PHASE_LIMIT_S`.
9. **Given** a download folder that holds one unfinished download, and a first try that adds another and then never returns, **When** the second try begins, **Then** the added file is gone and the older one is still there. **And** this holds for a folder given as `download_dest_dir`, and for the folder that `TMPDIR` names when none is given. **And** an unfinished download that is added by a try that is cancelled from outside is gone when the start ends.

## Functional Requirements

- **FR-001**: A try of either start that has not returned after `TEST_SERVER_START_LIMIT_S` MUST be given up. It counts as one of the `TEST_SERVER_START_ATTEMPTS` tries, like a try that fails with the SDK's words.
- **FR-002**: `TEST_SERVER_START_LIMIT_S` MUST be 60 seconds.
- **FR-003**: When a try ends without an environment, for any reason, the processes it began MUST be sent `SIGKILL` before the next try and before the start ends. A process is the try's when it is a child of the test process and was not there before the try.
- **FR-004**: The start MUST NOT signal any other process: not one that was there before, not a child of another process, and not the server of a try that returned an environment.
- **FR-005**: When the last try is given up, the start MUST raise a `TimeoutError` that names the start and says that it never answered. It MUST NOT be a `RuntimeError`.
- **FR-006**: When a try ends without an environment, for any reason, every unfinished download whose name was not in its download folder before the try MUST be deleted before the next try and before the start ends. One whose name was there before MUST be left.
- **FR-007**: Every other failure, and the last try's own, MUST be raised at once and unchanged, as today. That includes a `TimeoutError` of the try's own, a cancellation, and the failure that the phase limit raises.

## Success Criteria

- **SC-001**: A held port, or a download that is slow or stops, costs a test about a minute and does not fail it, unless it happens three times in a row.
- **SC-002**: No server outlives the start that gave it up.

## Out of scope

- **Fewer downloads.** Every gate worker still downloads the servers it needs once. Keeping a copy between gates would remove most stalls, and is a change of its own.
- **A connection that is always slow.** The largest download is 41 MB. Where it always takes more than 60 seconds, a first start now fails, unless the server is already in the download folder.
- **A start that names its port.** Every try uses that port, so if it stays held the start still fails, after three minutes. Two test modules do this.
- **Another program that downloads into the same folder in the same minute.** Its unfinished download is deleted too. Its start then fails with the SDK's words, which the suite tries again. A gate worker has a folder of its own.
- **Hosts without `/proc`.** There a start is tried again, and its server is not stopped. The tests that look at processes may skip there.
- **The phase limits.** They stay as they are.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
  consumes: {}
```
