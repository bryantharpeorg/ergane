---
state: landed
depends_on_landed:
- 253-the-local-gate-uses-the-host-it-runs-on
fixes:
- verify/a-queued-gate-can-expire-before-emitting-its-first-heartbeat
---

# A gate waiting for a slot stays alive

## Scope and authority

This is R7 of the 2026-09-15 stability plan: "A gate waiting for capacity stays
observable." The Operator scoped it on 2026-10-13 as one story. A gate keeps
its activity alive while it waits for the host's gate slot. A cancelled waiter
stops and never runs later. A gate never starts unless its whole deadline still
fits inside its activity's own window. A wait that runs out is retried by the
activity's existing policy and then ends the node with an honest reason. It is
not charged to the builder, and it is never recorded as a gate that ran and
failed.

The sibling finding
`verify/a-declared-gate-deadline-is-cut-short-by-the-workflow-watchdog` is not
in scope. Spec 163, landed 2026-09-11, carries the manifest's gate deadline to
the activity's heartbeat timeout.

This spec builds on 253's gate code (`parallel_gate` with per-host profiles),
and on D-071's 3,600-second gate deadline, which the Operator reverts
separately. Nothing here changes the gate command, its deadline, the host's
gate concurrency of one, or the activity's 2-hour start-to-close.

## What happened

**2026-09-10, worker `45f7cf9`.** Four no-agent Codex nodes entered
`run_gates` together on a host whose gate concurrency is one. Both 147
activities were retried for heartbeat timeout, at 02:50 and 03:06: they had
sent no heartbeat while queued. The gate subprocess's deadline excludes queue
time, but the activity's liveness does not.

**Reproduced on 2026-10-13 against `b148a3f9`.** The real `run_gates` activity
ran against a fixture worktree with three passing gates while the test held
the module's only limiter slot:

- **Waiting sends nothing.** While the slot was held, the activity sent **0
  heartbeats in 3 seconds**. After the slot was released it sent 3, one per
  gate, and all three passed. `_HeartbeatingExecutor` beats only when a gate
  starts, and the wait happens before that, in `GateConcurrencyLimiter.acquire`.
- **A cancelled waiter runs anyway.** Cancelling the activity while it waited
  raised `CancelledError` to the caller, but the worker thread kept waiting.
  When the slot was released it **ran all three gates for a caller that no
  longer existed**. In production that thread is joined by Temporal's retry of
  the same activity, queued behind it: a duplicate subprocess, the host's
  only slot spent twice, and a wait that grows with each retry.

## User Scenarios & Testing

### User Story 1 - A gate waiting for a slot stays alive and honest (Priority: P1)

As an Operator, when several nodes reach verification together on one host,
each gate waits its turn without its activity being declared dead. A waiter
that is cancelled goes away without running. A gate never starts unless it
can finish inside its activity's window. If the wait runs out, the node's
status says the gate never ran and why, instead of a gate failure that never
happened.

**Independent Test**: Run the real `run_gates` activity in
`ActivityEnvironment` against fixture worktrees, holding and releasing a real
`GateConcurrencyLimiter`. Record heartbeats, cancel a waiting invocation, and
run the activity with a window too short for the gate's deadline. Then run a
scripted epic whose `run_gates` raises the wait-exhausted error, and read its
status.

**Acceptance Scenarios**:

1. **Given** the host's only gate slot held by another gate, **When** `run_gates` waits for it for longer than the queue heartbeat interval, **Then** the activity heartbeats at that interval while it waits, every beat delivered from the event-loop thread and naming the gate it waits for. After the slot is released the gates run and report exactly as before.
2. **Given** an uncontended slot, **When** `run_gates` runs the passing fixture, **Then** its heartbeats are exactly one per gate, `lint`, `test`, `typecheck`, as `test_a_long_gate_suite_heartbeats_as_it_goes` asserts today.
3. **Given** an invocation waiting for the slot, **When** its activity is cancelled and the slot is later released, **Then** none of its gates runs, its executor is never called, it takes no slot, and the next waiter gets the slot.
4. **Given** an activity whose remaining start-to-close window cannot fit a gate's deadline plus the 60-second grace, **When** that gate's turn comes, or its wait reaches that point, **Then** the gate is not started. The activity fails with a retryable `GATE_SLOT_UNAVAILABLE` error naming the gate, how long it waited and how many gates were ahead of it. No `GateResult` is returned for it, so nothing reads it as a FAIL or a TIMEOUT.
5. **Given** a scripted epic whose `run_gates` raises that error on every attempt, **When** the activity's retry policy is spent, **Then** the node ends KILLED with a reason that says the gate never ran and quotes the wait, no attempt is added to its ladder history, and the activity was attempted exactly `_RETRIES.maximum_attempts` times.
6. **Given** a gate that genuinely hangs past its own deadline under contention, and two gates sharing a limiter that admits both, **When** each runs, **Then** the hang still ends as TIMEOUT promptly and the contention marker still records the peer, exactly as before.

## Functional Requirements

- **FR-001**: While a gate invocation waits for a gate slot, its activity MUST heartbeat at a fixed interval well inside the shortest heartbeat timeout `run_gates` is scheduled with. The beats MUST be delivered from the activity's event-loop thread. An invocation that does not wait MUST send no additional beat.
- **FR-002**: A gate invocation whose activity is cancelled while it waits MUST stop waiting, MUST NOT run its gate, MUST NOT hold a slot afterwards, and MUST leave the slot to the next waiter.
- **FR-003**: A gate MUST NOT be started unless its own deadline plus the existing 60-second grace fits inside the time left in its activity's start-to-close window. The wait MUST be bounded by that rule.
- **FR-004**: An exhausted wait MUST fail the activity with a retryable, typed `GATE_SLOT_UNAVAILABLE` error that names the gate, the time it waited and the gates ahead of it. It MUST NOT be returned as a `GateResult`, and MUST NOT be charged to the node's ladder. When the activity's existing retry policy is spent, the node MUST end KILLED with that reason.
- **FR-005**: The gate command, gate deadlines, the host's gate concurrency, the activity's start-to-close and retry policy, gate verdicts, contention markers and timeout detection of a running gate MUST NOT change. Both limiter sites, gate execution and the candidate parser, MUST follow FR-001 to FR-003.

## Out of scope

- **Cancelling a gate that is already running.** Its subprocess still runs to
  its own deadline; this spec covers the wait.
- **Two worker processes on one host each holding their own limiter** (a
  rolling deploy's overlap). The limiter is per process, and stays so.
- **Raising the host's gate concurrency, or reverting D-071.** Both are Operator
  decisions.
- **Paging the Operator on an exhausted wait.** Deliberately not done: the
  Operator chose retry-then-kill on 2026-10-13.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```
