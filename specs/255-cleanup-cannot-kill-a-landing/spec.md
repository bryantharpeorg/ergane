---
state: landed
depends_on_landed:
- 247-terminal-required-checks
fixes:
- mergequeue/a-single-misread-poll-kills-a-verified-node-irreversibly
---

# Cleanup cannot kill a landing

## Scope and authority

This is R4 of the 2026-09-15 stability plan: "Cleanup failure cannot turn a
landed story into a killed one." The Operator scoped it on 2026-10-13 as two
stories. US1 makes a confirmed merge survive its cleanup. US2 makes a
dependent that can never run say why, instead of sitting PENDING. There is no
new escalation type, and the epic still completes.

It waits for 247 to land because both edit `_poll_landing`, in different
branches of the same function.

It fixes the finding as its summary now reads: a node whose pull request has
merged is recorded KILLED, and its merge-gated dependent is silently never
run. One case is not covered here: a poll that raises *before* any MERGED
observation, such as a forge outage while GitHub merges. That is R5's case,
under `landing/transient-github-api-outage-kills-the-epic`, and nothing here
changes how a failed read is handled.

## What happened

**155/us2, 2026-09-08.** PR #456 merged as `1b84e3d` at 04:30:16Z, and the
landing history recorded MERGED at 04:44:43Z. The node nonetheless ended
KILLED, with this reason:
`landing poll stopped for PR #456: WorktreeError: git worktree remove --force
…/155-codex-runs-as-a-second-runner/us2 failed in
/home/admin/code/ergane-roadmap-target: fatal: … is not a working tree`.
155/us3 had `depends_on_merged: [us2]`. It was never dispatched (attempt 0),
nothing escalated, and the epic reported COMPLETED at 3 of 4.

Two mechanisms caused this, both in `factory/workgraph/workflow.py`:

1. **Cleanup runs inside the landing's exception scope.** On a MERGED
   observation, `_poll_landing` removes the worktree first and records MERGED
   second. The order is deliberate: the scheduler wakes when every landing is
   terminal, and it must not complete the epic while a removal is still
   running. But when `remove_worktree` fails past its retry budget, the
   exception leaves `_poll_landing` before MERGED is recorded. `_ride_landing`
   then hands it to `_stop_landing`, which writes KILLED over a landing whose
   own history already says MERGED.
2. **Nothing tells a dependent that its dependency's landing died.**
   `_lock_out_dependents` runs only from `_reap_finished`, which only sees
   nodes in the scheduler's in-flight set. A landing rides on its own
   background task. So when a landing ends KILLED, whether through this
   defect, an operator dequeue, a stall or a stopped poller, the lock-out
   never runs. The merge-gated dependent stays PENDING at attempt 0 with no
   reason. The scheduler exits because nothing is ready and every landing is
   terminal, and the epic reports COMPLETED.

**Reproduced on 2026-10-13 against `21314947`**, with the interpreter's
scripted world and a two-node graph (us2 `depends_on_merged: [us1]`):

- **Queue answers MERGED, `remove_worktree` raises on every attempt.** us1
  ends `KILLED` with landing history `[MERGED]`, three removal attempts and
  reason `landing poll stopped for PR #486: WORKTREE_FAILED: … is not a
  working tree`. us2 is `PENDING attempt 0`, and the epic is `COMPLETED`.
- **Queue answers DEQUEUED_BY_HUMAN, no cleanup failure.** us1 ends `KILLED`.
  us2 is `PENDING attempt 0` with no reason, and the epic is `COMPLETED`.

## User Scenarios & Testing

### User Story 1 - A confirmed merge stays merged when its cleanup fails (Priority: P1)

As an Operator, once the queue has merged a story's pull request, the factory
records the story MERGED and releases the stories waiting on that merge, even
if removing the worktree afterwards fails. The cleanup failure appears on the
status line as housekeeping, never as the reason the story ended.

**Independent Test**: Run a two-node epic (us2 `depends_on_merged: [us1]`) in
the interpreter's scripted world with a `remove_worktree` that fails for us1,
then read the final status and its rendered lines.

**Acceptance Scenarios**:

1. **Given** a landing whose poll answers MERGED and a `remove_worktree` that fails on every attempt, **When** the epic runs to its end, **Then** the node and its landing are both MERGED with the merge commit recorded, its `terminal_reason` is empty, the removal was attempted exactly as many times as the retry budget allows, and its rendered status line carries the failure as `housekeeping:` text that includes git's refusal.
2. **Given** the same epic with us2 merge-gated on that node, **When** the epic runs to its end, **Then** us2 is dispatched exactly once and ends MERGED, us1 opened exactly one pull request and was enqueued exactly once, and the epic ends COMPLETED.
3. **Given** a `remove_worktree` that fails once and then succeeds, **When** the epic runs, **Then** the node ends MERGED with no housekeeping report, exactly as an ordinary landing does.
4. **Given** the history of the scenario-1 run, and the history of the same run made with this story's patch forced off (the pre-fix shape, us1 KILLED), **When** each is replayed by `Replayer` against the changed workflow, **Then** both replay with no nondeterminism error.
5. **Given** a landing still being polled when the epic is killed, and a poll that raises before any MERGED observation, **When** each epic runs, **Then** both behave exactly as before this story: the cancelled poller records no reason, and the stopped poller still ends KILLED with `landing poll stopped`.

### User Story 2 - A dependent that can never run says why (Priority: P2)

As an Operator, when a story's dependency died or its landing ended without
merging, the epic does not end with that story silently PENDING. It ends
KILLED and never dispatched, with a reason that names the dependency. A
dependent that is only waiting stays PENDING, as it does today.

**Independent Test**: In the interpreter's scripted world, run a two-node
epic whose us1 landing is dequeued by a human, and a three-node merge-gated
chain whose first landing stalls. Read the final status and its rendered
lines.

**Acceptance Scenarios**:

1. **Given** us2 merge-gated on us1, and a us1 landing that ends DEQUEUED_BY_HUMAN, **When** the epic ends, **Then** us2 is KILLED at attempt 0 with nothing dispatched for it, its reason reads `not dispatched: us1 did not merge`, its rendered status line shows that reason, and the epic is COMPLETED.
2. **Given** a chain us1 → us2 → us3 joined by `depends_on_merged` edges, and a us1 landing that stalls, **When** the epic ends, **Then** us2's reason names us1, us3's reason names us2, and neither was dispatched.
3. **Given** a dependent locked out by the existing reap-time path, because its `depends_on` dependency crashed or failed its ladder, **When** the lock-out runs, **Then** the dependent carries the same form of reason, `not dispatched: us1 did not verify`, instead of none.
4. **Given** a merge-gated dependent of a node parked by PAUSE_EPIC, a merge-gated dependent of a node that PASSED in halt-after-pass mode, and an epic in which every node merges, **When** each epic ends, **Then** both waiting dependents stay PENDING at attempt 0 with no reason, and no node in the all-merged epic has a reason, exactly as before.
5. **Given** the history of the scenario-1 run, **When** it is replayed by `Replayer`, **Then** it replays with no nondeterminism error.

## Functional Requirements

- **FR-001**: Once a landing's poll has recorded a MERGED observation, the node and its landing MUST end MERGED. No failure later in that landing's ride, cleanup included, may record either as anything else.
- **FR-002**: If removing a merged node's worktree still fails after the removal activity's retry budget is spent, the failure MUST be recorded in the node's `housekeeping_report`, naming the failure, and MUST NOT be written to `terminal_reason`. The node MUST NOT be recorded MERGED until the removal attempt has returned or failed, so the epic cannot complete while a removal is running.
- **FR-003**: A merged node's merge-gated dependents MUST become dispatchable once it is recorded MERGED, whatever its cleanup did, and each MUST be dispatched exactly once.
- **FR-004**: Workflow histories recorded before this change MUST still replay. Any command emitted only on the cleanup-failure path MUST be gated on a new `workflow.patched` id.
- **FR-005**: When the scheduler finishes, with no node in flight and every landing terminal, every PENDING node whose edge is dead MUST be locked out, as the reap path already does. Lock-out MUST NOT run anywhere it could pre-empt a dispatch the scheduler would otherwise make.
- **FR-006**: Every node the lock-out ends MUST carry a `terminal_reason` of the form `not dispatched: <dependency> did not merge` or `not dispatched: <dependency> did not verify`, naming each dependency whose edge is dead, in declaration order. The phrases MUST match the ones the epic packet already writes for a node that never launched.
- **FR-007**: A dependent whose edge is locked but not dead, behind a parked node (079-US4) or behind a node that PASSED in halt-after-pass mode (109-US3), MUST stay PENDING with no reason. The epic's end state, queue classification, the handling of a failed poll, the kill path and the roadmap's landed reading MUST NOT change.

## Out of scope

- **A poll that raises before any MERGED observation.** That is R5's,
  under `landing/transient-github-api-outage-kills-the-epic`. Its current
  behaviour is preserved by US1-S5.
- **Why `git worktree remove` found a directory not registered to the target
  repository.** This spec fixes containment, not the trigger. The leftover
  directory is reported, never force-deleted.
- **Cleanup failures on the other terminal paths.** These are the kill after
  DEQUEUED_BY_HUMAN or STALLED, and halt-after-pass's removal at PASSED,
  where a removal failure also ends a verified node KILLED. Same class,
  different terminal: found by reading the code, not reproduced.
- **A new escalation for stranded dependents.** The Operator chose a lock-out
  with a reason on 2026-10-13.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007]
```
