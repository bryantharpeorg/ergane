# Plan: A gate waiting for a slot stays alive

## Reviewed source

> **Re-review 2026-10-14** at `ad21d33bcee006bbd8e9597cc8962f26e8b90e42` (259 landed). 259 added four lines to the gate
> env allowlist, so every `factory/verify/gates.py` anchor below line 141 moved by
> four. They are remapped here and validate with 0 findings. The `workflow.py` anchors
> were remapped in #855 after 255 landed and have not moved since. `_reap_finished` still ends a raised node
> KILLED with `_failure_detail`, and `ScriptedWorld` and `_RETRIES` are where this
> plan says. On this host the gate now really runs `local-12`; until 259 it
> silently ran `local-4`.

> **Prior attempt, 2026-10-14.** The first dispatch, epic base `f7ae983d`,
> implemented this story completely: 162 focused tests passed, and the output was
> 37,037 bytes. Its handoff was then blocked by two checks outside Writes: the 237
> reader byte pin and the 251 hosted shard bound. The Operator retired the pin and
> refreshed the timing hints in #865, then re-dispatched. That attempt's commits
> are on `origin` at `b863d1a8`, branch
> `factory/257-a-gate-waiting-for-a-slot-stays-alive/us1`, or its `archive/` copy:
>
> - `1e41bbd`: the failing controls
> - `8a480e1`: the waiting acquire, threaded through both acquire sites and the
>   activity
> - `409700b`: direct calls without Temporal metadata
>
> You may start from them. Skip `f94830f` and `b863d1a`: they record the blocked
> handoff, not this story. Treat that code as a draft, not as reviewed. Your
> evidence must be produced fresh on your own base: the failing controls first,
> then the passing run, as trap 10 asks.

Reviewed at `b148a3f93f8d82758e0d077a5fdf7ca8bfd92341` on `ergane-buildout`
(253 landed). Recheck every anchor by symbol at the assignment base. The line
numbers are hints.

- `factory/verify/gates.py:316` — `GateConcurrencyLimiter` (the wait lives in its blocking `acquire`)
- `factory/verify/gates.py:1601` — `_run_watched` (acquire site 1: every declared gate)
- `factory/verify/gates.py:1158` — `SubprocessCandidateRunner` (acquire site 2: the candidate parser, also inside `run_gates`)
- `factory/verify/gates.py:1271` — `run_gates` (the library entry the activity calls on a worker thread)
- `factory/verify/gates.py:1473` — `_run_gate_list` (the view path that calls `_run_watched`)
- `factory/verify/gates.py:1543` — `_run_gate_list_from_config` (the config path that calls `_run_watched`)
- `factory/activities/verify_activities.py:269` — `_HeartbeatingExecutor` (beats once per gate, from the loop thread)
- `factory/activities/verify_activities.py:300` — `run_gates` (the activity: `asyncio.to_thread`)
- `factory/workgraph/workflow.py:3595` — `_verify` (schedules `run_gates` with `heartbeat_timeout = gate_timeout_s + _GATE_HEARTBEAT_GRACE_S`)
- `factory/workgraph/workflow.py:2342` — `_reap_finished` (where a raised verification ends the node KILLED with `_failure_detail`)
- `tests/conftest.py:647` — `node_worktree`

The host's bound is `DEFAULT_GATE_CONCURRENCY` (`factory/verify/gates.py:123`),
shared through `_default_limiter` (`factory/verify/gates.py:364`) and
`_default_candidate_runner` (`factory/verify/gates.py:1265`). The activity's
window is `_GATES` (`factory/workgraph/workflow.py:476`), its retries are
`_RETRIES` (`factory/workgraph/workflow.py:406`), and the grace is
`_GATE_HEARTBEAT_GRACE_S` (`factory/workgraph/workflow.py:499`). None of these
values changes.

## US1 design

**A waiting acquire.** Give `GateConcurrencyLimiter.acquire` an optional
waiting policy, for example a small frozen `SlotWait` with three fields:

- `on_wait(gate, waited_s, ahead)`, called every `poll_s` while blocked;
- `cancelled`, a `threading.Event`;
- `start_by`, a wall-clock deadline after which the gate may not start.

Implement it as a loop over `self._slots.acquire(timeout=poll_s)`.

- **No policy:** today's blocking acquire, byte for byte in behaviour.
- **Cancelled:** raise a `GateWaitCancelled`.
- **Past `start_by`:** raise `GateSlotUnavailable(gate, waited_s, ahead)`.

If the event is set or the deadline passes in the same instant the slot is
won, release it before raising (trap 4).

Thread the policy from `run_gates`, through both list runners and
`_run_watched`, and into `SubprocessCandidateRunner.run`, so both acquire
sites wait the same way (trap 2). `start_by` is per gate:
`activity_deadline - (invocation.timeout_s + grace)`. The activity passes
`activity_deadline` and the grace. The candidate parser uses its own
`timeout_s`.

**The activity.** In `verify_activities.run_gates`:

- Build the policy before calling `asyncio.to_thread`.
  - `on_wait` marshals `activity.heartbeat(("queued", gate, round(waited_s), ahead))`
    onto the loop with `call_soon_threadsafe`, exactly as
    `_HeartbeatingExecutor` does.
  - `cancelled` is a fresh `threading.Event`.
  - `activity_deadline` is `activity.info().started_time +
    start_to_close_timeout` when both are known. Leave it unbounded when they
    are not, as in a test environment without them.
- Wrap the `await asyncio.to_thread(...)` so an `asyncio.CancelledError` sets
  `cancelled` before re-raising.
- Turn `GateSlotUnavailable` into
  `ApplicationError(<sentence>, type=GATE_SLOT_UNAVAILABLE)`. It is
  retryable, so `_RETRIES` re-queues it with a fresh window. The sentence names
  the gate, the minutes waited, the gates ahead, and that the gate never ran.
- Define `GATE_SLOT_UNAVAILABLE` beside the module's other error-type
  constants.

Pick a `poll_s` of 30 seconds or less. The shortest heartbeat timeout
`run_gates` gets is a gate deadline plus 60 seconds, so 30 is safe for any
deadline.

**The workflow.** No change is expected. When the retry budget is spent,
`_verify` raises, and `_reap_finished` records `_failure_detail(exc)`, which
walks to the sentence above, and ends the node KILLED. No `AttemptRecord` is
appended, because `_verify` never returned. Scenario 5 proves this through a
scripted epic. If it does not hold, stop and ask rather than widening Writes.

**Tests** in `tests/test_257_gate_waits_alive.py`:

- **S1 to S4.** Drive the real `run_gates` activity with
  `ActivityEnvironment`, the `node_worktree("passing")` fixture and a real
  limiter held from the test thread. Use a short `poll_s` injected through a
  module constant or a parameter, never by sleeping 30 seconds.
  - S4: for the window, construct the activity info or inject
    `activity_deadline` through the same seam the activity uses, so a 1-second
    window refuses a 2-second gate. A gate deadline lowered through
    `RunGatesInput.timeout_overrides` and an injected deadline are enough.
- **S5.** Reuse `tests.test_interpreter`'s `ScriptedWorld`, replacing only
  `run_gates` by activity name with one that raises the typed error. Assert
  the node's state, the reason, the history length and the attempt count.
- **S6.** `test_a_genuinely_hanging_gate_is_still_detected_under_contention`
  and `test_a_contended_gate_records_its_contention` in `tests/test_gates.py`
  must pass unedited.
- **S2.** `test_a_long_gate_suite_heartbeats_as_it_goes` in
  `tests/test_verify_activities.py` must pass unedited.

**Evidence** in `specs/257-a-gate-waiting-for-a-slot-stays-alive/artifacts/us1-evidence.md`:
the two failing controls on your unchanged base (0 beats while queued; a
cancelled waiter's gates run after release), then the passing run.

**Writes**:
- `factory/verify/gates.py`
- `factory/activities/verify_activities.py`
- `tests/test_257_gate_waits_alive.py`
- `specs/257-a-gate-waiting-for-a-slot-stays-alive/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_257_gate_waits_alive.py tests/test_gates.py tests/test_verify_activities.py tests/test_a_gate_that_writes_does_not_pass.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One mechanism, the wait, in two modules. Expect about 25 to 35 KB with the
test and evidence. If it passes 60 KB, stop and ask rather than trimming
docstrings to fit.

## Named traps

1. **No beat unless something waited.** `test_a_long_gate_suite_heartbeats_as_it_goes`
   asserts the beats are exactly `["lint", "test", "typecheck"]` on an
   uncontended run. A poll loop that beats once on entry, or on a zero-length
   wait, breaks it. Beat only after a timed-out poll.
2. **There are two acquire sites, not one.** `_run_watched` takes a slot for
   every gate. `SubprocessCandidateRunner.run` takes one for the candidate
   parser, which runs inside the same `run_gates` call before any gate, and
   whose cold `uv run` can build a venv. Fixing only the gate site leaves the
   candidate parse waiting silently.
3. **A cancelled activity's thread keeps running.** `asyncio.to_thread` cannot
   stop its thread. The `CancelledError` the caller sees says nothing about
   the gate, so the event is the only way to stop it. The reproduction ran
   all three gates after cancellation. Assert, through a spy executor, that
   no gate runs after a cancellation, not merely that the activity raised.
4. **Never leak a slot.** The cancel or deadline check and a successful
   `acquire(timeout=…)` can coincide. Whatever wins, a slot acquired by an
   invocation that will not run is released before the raise. Prove the next
   waiter gets the slot, or prove `_in_flight` returns to zero.
5. **Exhaustion is an error, not a result.** Returning a `GateResult` (TIMEOUT,
   FAIL or a new status) would flow through `gates_passed` and the verdict
   truth table and be charged as an attempt. That is the "timeout mislabeled
   as an executed gate failure" this story exists to prevent. Raise the typed
   error, retryable, so the existing `_RETRIES` gives three fresh windows.
6. **The deadline is the gate's, the window is the activity's.** The
   subprocess deadline still starts at execution (`_run_watched` holds the
   slot around `backend.run` only). Do not move it, and do not count queue
   time into it. The new check only refuses to *start* a gate that cannot
   finish before Temporal's start-to-close would kill the activity under it.
7. **Wall clock in the activity, never in the workflow.** `start_by` is
   computed inside the activity from `activity.info()`. Nothing in
   `factory/workgraph/workflow.py` changes. A workflow-side clock read would
   be a determinism defect.
8. **Heartbeat from the loop thread.** An async activity's heartbeat called
   from the worker thread dies in `asyncio.create_task` under a real worker
   (found live 2026-08-05), and `ActivityEnvironment` cannot see the
   difference. Marshal it with `call_soon_threadsafe`, and assert the beat
   thread as the existing test does.
9. **253 lands first and is the gate you are protecting.** The factory's own
   gate is one `parallel_gate` command that can use up to 12 CPUs
   (`ERGANE_LOCAL_PROFILE=local-12`). That is why gate concurrency stays at
   one. Do not raise `DEFAULT_GATE_CONCURRENCY` to make the queue shorter.
10. **The judge sees only the diff.** Paste both failing controls from your
    base, then the passing run, into the evidence file. The test must not
    sleep for real minutes: inject the poll interval and the window.
11. **S5 must not read the host's persona registry.** `ScriptedWorld` epics
    resolve personas through `resolve_default_registry_path`, which prefers
    `~/.config/ergane/personas.yaml`. While an Operator has a launch allowance
    pinned there, a scripted epic schedules `resolve_allowance_owner`, which
    `ScriptedWorld` does not register, and fails for a reason unrelated to
    this story. Your own environment resolves the packaged registry, so you
    will not see this, but an Operator re-running your test will. Pin the
    S5 epic to a fixture registry through the `DEFAULT_REGISTRY_PATH` seam or
    `ERGANE_PERSONAS_PATH` in the test (finding
    `tests/scripted-epic-tests-read-the-hosts-live-persona-registry-so-an-armed-launch-allowance-fails-them`).

## Refinement Record

```yaml
version: 1
reviewed_revision: ad21d33bcee006bbd8e9597cc8962f26e8b90e42
stories:
  US1:
    tests:
    - path: tests/test_257_gate_waits_alive.py
      status: new
      disposition: add
      assertion: A queued gate heartbeats while it waits, a cancelled waiter never runs or holds a slot, a gate that cannot fit its activity window is not started and fails the activity with GATE_SLOT_UNAVAILABLE, and the node ends KILLED with that reason after the retry budget with no ladder attempt charged.
      decision: spec.md FR-001 to FR-004
    - path: tests/test_verify_activities.py
      status: existing
      disposition: preserve
      assertion: An uncontended suite beats exactly once per gate, from the event-loop thread.
      decision: spec.md FR-001
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Gate concurrency defaults to one; a hanging gate still times out under contention; contention is recorded.
      decision: spec.md FR-005
    - path: tests/test_a_gate_that_writes_does_not_pass.py
      status: existing
      disposition: preserve
      assertion: A gate that dirties the worktree is still refused through the same watched run.
      decision: spec.md FR-005
    preserved_behavior:
    - Gate commands, deadlines, concurrency, verdicts and contention markers are unchanged.
    - The activity's start-to-close and retry policy are unchanged.
    - No workflow code changes.
    checks:
      development:
      - uv run pytest -q tests/test_257_gate_waits_alive.py tests/test_gates.py tests/test_verify_activities.py tests/test_a_gate_that_writes_does_not_pass.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the waiting acquire to reach the floor'
    writes:
    - factory/verify/gates.py
    - factory/activities/verify_activities.py
    - tests/test_257_gate_waits_alive.py
    - specs/257-a-gate-waiting-for-a-slot-stays-alive/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
