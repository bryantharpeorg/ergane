# Plan: Cleanup cannot kill a landing

## Reviewed source

Reviewed at `213149477bce943d333e852cec8f596dbe076682` on `ergane-buildout`
(253 landed). 247 lands first and edits `_poll_landing`'s rejection branch, so
recheck every anchor by symbol at the assignment base. The line numbers are
hints.

Re-anchored at `f5d9602d` after 247 landed (`_poll_landing` and `_remove_worktree`
moved). 247 also changed `_stop_landing`: when a landing ended on a required
check that failed to execute, it now prefixes the existing `terminal_reason`.
It also added a KILLED exit for that case in `_poll_landing`'s rejection branch,
which removes the worktree and then records KILLED. The US1 guard and the US2
sweep both still apply. A removal failure on that new exit is the out-of-scope
"other terminal paths" class.

- `factory/workgraph/workflow.py:4855` — `_poll_landing` (US1: the MERGED branch; US2 reads the DEQUEUED_BY_HUMAN/STALLED branch)
- `factory/workgraph/workflow.py:4784` — `_ride_landing` (US1: where the raise is caught)
- `factory/workgraph/workflow.py:4817` — `_stop_landing` (US1: what writes KILLED)
- `factory/workgraph/workflow.py:4998` — `_remove_worktree` (US1: packet collection, then the `remove_worktree` activity under `_GIT`)
- `factory/workgraph/workflow.py:581` — `_failure_detail` (US1: the innermost cause, already used by `_stop_landing`)
- `factory/workgraph/workflow.py:1207` — `run` (US2: the scheduler loop; the exit is the `if self._all_landings_terminal(): break` under `if not in_flight:`)
- `factory/workgraph/workflow.py:2190` — `_lock_out_dependents` (US2)
- `factory/workgraph/workflow.py:2216` — `_dead_edge` (US2: unchanged, including its park guard)
- `factory/workgraph/workflow.py:2176` — `_edges_satisfied` (US2: trap 8)
- `factory/workgraph/workflow.py:2318` — `_reap_finished` (US2: today's only lock-out caller)
- `factory/workgraph/workflow.py:1727` — `_finalize_epic_packet` (US2: the "did not verify"/"did not merge" phrases)
- `factory/activities/agent_activities.py:1110` — `remove_worktree`
- `factory/workgraph/worktree.py:1823` — `remove`
- `factory/cli/nouns/build.py:781` — `_reason_token` (renders `reason:`, unchanged)
- `factory/cli/nouns/build.py:801` — `_housekeeping_token` (renders `housekeeping:`, unchanged)
- `tests/test_landing_poller_failure_is_visible.py:139` — `PollingWorld` (the harness to reuse)
- `tests/test_landing_poller_failure_is_visible.py:133` — `_activity_name`
- `tests/test_interpreter.py:890` — `ScriptedWorld`
- `tests/test_interpreter.py:2043` — `run_epic`

The retry budget is `_RETRIES` (`factory/workgraph/workflow.py:406`), and
`_GIT` (`factory/workgraph/workflow.py:468`) runs `remove_worktree` under it.
Read the number from the module in tests; don't restate it.

## US1 design

**Contain the removal failure in the MERGED branch.** Keep the existing order:
attempt the removal, then record MERGED. In the MERGED branch of
`_poll_landing`, catch `ActivityError` from `_remove_worktree`, which is what
`workflow.execute_activity` raises once the retry budget is spent. On that
branch only, call `workflow.patched` with a new id, for example
`"merged-survives-cleanup"`. If it answers False, re-raise: old histories keep
their old path. If it answers True, keep `_failure_detail(exc)` and continue
down the existing merged path: landing MERGED with `merge_commit_sha` and
`merged_at`, node MERGED, the two `_observe` calls, and
`_finalize_node_packet(outcome="merged")`. Then write the failure to
`record.housekeeping_report` as
`worktree cleanup after merge failed: <detail>`, joined with `"; "` after any
report already there. Leave `terminal_reason` unset. Rewrite the branch's
comment so it states what happens when the removal fails.

**Guard `_stop_landing`.** If `record.state == NodeState.MERGED` when it is
called, it must not touch `state`, `landing` or `terminal_reason`. It records
`landing ride stopped after merge: <detail>` in `housekeeping_report` (same
join) and returns. This is the general form of FR-001. Today nothing after
MERGED can raise (both packet calls swallow their own failures), so it guards
against the next regression, not today's. Update its docstring.

**Do not** change `remove_worktree`, `worktree.remove`, the retry policy, the
renderers, `classify`, `_ride_landing`'s `except Exception` line, or the kill
path. The renderers already print `housekeeping:` and `reason:` for any state.

**Tests** in `tests/test_255_us1_merge_survives_cleanup.py`. Write a
`ScriptedWorld` subclass that replaces only `remove_worktree`, matched by
activity name through `_activity_name`, as `PollingWorld` replaces
`poll_landing`. Its answer is per node: always raise, raise once then succeed,
or succeed. Raise `ApplicationError` with a git-shaped message and type
`WORKTREE_FAILED`. Use the two-node graph us1, us2 `depends_on_merged: [us1]`.
Assert, scenario by scenario:

- **S1.** States, landing states, merge sha present, `terminal_reason is
  None`, removal attempts `== _RETRIES.maximum_attempts`, and the rendered line
  from `render_status` over the JSON round trip containing `housekeeping:` and
  the refusal text. Reuse `as_json_document` and `node_line`.
- **S2.** `script.sequence("us2")` holds exactly one `run_agent_attempt`.
  `script.landing_requests` and `script.enqueue_requests` each hold exactly
  one request for us1. The epic is COMPLETED.
- **S3.** The fail-once control: MERGED, `housekeeping_report is None`.
- **S4.** Two `Replayer` controls (trap 3).
- **S5.** The existing tests in `tests/test_landing_poller_failure_is_visible.py`
  pass unedited.

**Evidence** in `specs/255-cleanup-cannot-kill-a-landing/artifacts/us1-evidence.md`:
the failing control run on your base before any production change, then the
passing run, each with the rendered status lines pasted.

**Writes**:
- `factory/workgraph/workflow.py`
- `tests/test_255_us1_merge_survives_cleanup.py`
- `specs/255-cleanup-cannot-kill-a-landing/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_255_us1_merge_survives_cleanup.py tests/test_landing_poller_failure_is_visible.py tests/test_127_us1_reason_survives_housekeeping.py tests/test_interpreter.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

## US2 design

**One sweep at the scheduler's exit.** In `run`, immediately before the
`break` taken when nothing is in flight and `_all_landings_terminal()` is true,
call `self._lock_out_dependents(resolved)`. Add no other call site (trap 8). The kill path
already writes over every non-terminal node through `_kill_remaining` and is
not touched.

**A reason on every lock-out.** When `_lock_out_dependents` ends a node, it
sets `terminal_reason` to `not dispatched: ` followed by each dead edge's
phrase, joined by `"; "` in declaration order: `<dep> did not verify` for a
dead `depends_on` edge, `<dep> did not merge` for a dead `depends_on_merged`
edge. Those are `_finalize_epic_packet`'s phrases for a node that never
launched. Put them in one small pure helper that both places call, so the
status line and the packet cannot drift apart. The helper renders the phrase
for one dependency and one edge kind. Each caller still chooses which
dependencies to list: the packet keeps its selection byte for byte, and the
lock-out lists only dead edges. Decide deadness per edge
exactly as `_dead_edge` does, including its park guard; don't write a second
definition of a dead edge. `_dead_edge` itself is unchanged.

**Tests** in `tests/test_255_us2_stranded_dependents_say_why.py`. Reuse
`PollingWorld` with `dequeued_snapshot()` and `stalled_snapshot()` from
`tests/test_interpreter.py`.

- **S1.** Two nodes, us1 dequeued. Assert us2 KILLED at attempt 0,
  `script.sequence("us2") == []`, the exact reason, and the rendered line.
- **S2.** Three-node merge-gated chain, us1 stalls. Assert both reasons.
- **S3.** A `depends_on` dependent of a node whose ladder fails. Assert the
  reason on the reap-path lock-out.
- **S4.** Run `tests/test_pause_is_not_a_kill.py`,
  `tests/test_109_us3_halt_mode.py` and `tests/test_interpreter_us1.py`
  unedited. Add one halt-after-pass control with a merge-gated dependent that
  stays PENDING with no reason.
- **S5.** `Replayer` over the S1 history.

**Evidence** in `specs/255-cleanup-cannot-kill-a-landing/artifacts/us2-evidence.md`:
the failing control on your base, then the passing run, with rendered lines.

**Writes**:
- `factory/workgraph/workflow.py`
- `tests/test_255_us2_stranded_dependents_say_why.py`
- `specs/255-cleanup-cannot-kill-a-landing/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_255_us2_stranded_dependents_say_why.py tests/test_pause_is_not_a_kill.py tests/test_109_us3_halt_mode.py tests/test_interpreter_us1.py tests/test_interpreter.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

Both stories are one mechanism each. Each should land well under the
65,536-byte bound, around 25 to 35 KB with its test and evidence. If either
passes 60 KB, stop and ask rather than trimming docstrings to fit.

## Named traps

1. **Removal stays ahead of the terminal.** The scheduler wakes when
   `_all_landings_terminal()` turns true. Record MERGED only after the removal
   attempt has returned or failed, never before it starts. Otherwise the epic
   can complete with a removal still running, which the merged branch's
   original comment exists to prevent. Existing order assertions in
   `tests/test_interpreter.py` pin `remove_worktree` as the last activity of a
   merged node. They must pass unedited.
2. **Catch the failure, not the cancellation.** `_kill_landings` cancels the
   poll task, and `asyncio.CancelledError` is a `BaseException`. Catch
   `ActivityError` only. `test_a_kill_while_a_landing_polls_behaves_as_it_did_before`
   is the control, and it must pass unedited.
3. **Replay needs the patch, and the proof needs no fixture.** On a failed
   removal, the old code stops, and the scheduler then completes the epic. The
   new code dispatches the dependent and finalizes a packet, so its commands
   differ. A query on a closed workflow replays its history: without the
   patch, `ergane build status` on any retained epic whose history holds this
   failure (155's, for one) would fail with a nondeterminism error.
   To make a pre-fix history in the test: run the S1 epic with
   `workflow.patched` monkeypatched to answer False for your id only,
   delegating every other id to the real function, as
   `tests/test_238_complete_review_input.py` patches it. Fetch that history,
   restore the real function, then replay both histories with
   `Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner())`.
   Do not commit a recorded history: one epic's history is about 230 KB
   (`tests/fixtures/replay-032/`), well past the diff budget. In the
   forced-off run, assert only us1's state. US2 lands next and changes how us2
   ends in that run, so a us2 assertion here would break when US2 lands, in a
   file US2 does not own.
4. **The `_stop_landing` guard keys on recorded state, not on the outcome
   list.** `record.state == NodeState.MERGED` never holds when pre-fix code
   reaches `_stop_landing`, so the guard does nothing to old histories. Keying
   on "MERGED is in `landing.outcomes`" would turn 155-shaped histories MERGED
   on replay. Their dependents would become ready, the replay would emit
   commands the history does not have, and it would fail as nondeterministic.
5. **Contain, don't delete.** The directory git refused may be registered to
   another clone. That is the case the ownership refusal in
   `factory/workgraph/worktree.py` exists for, and why its remedy names the
   owning clone. Never `rm -rf` it, never prune from another repository, and
   never treat "not a working tree" as success in `worktree.remove`. Report it.
6. **Housekeeping is never a cause (127-US1).** A merged node's
   `terminal_reason` stays `None`. `tests/test_127_us1_reason_survives_housekeeping.py`
   pins the other direction, that a report is never promoted into the cause,
   and it must pass unedited.
7. **A failed read is R5's.** A poll that raises before any MERGED
   observation still ends KILLED with `landing poll stopped`.
   `test_a_landing_poll_that_dies_stops_reporting_enqueued` must pass
   unedited. Do not soften `_ride_landing`, and do not reclassify a forge
   error.
8. **Sweep only at the exit.** `_edges_satisfied` and `_dead_edge` disagree
   about a `depends_on` dependent of a node that verified and whose landing
   later died. The first says ready, because the dependency is `verified`. The
   second says dead, because the dependency is KILLED. A lock-out at the top
   of every scheduler pass would kill a node the scheduler was about to
   dispatch. That changes behaviour and breaks replay. At the exit point
   nothing is ready, nothing is in flight and every landing is terminal, so
   the sweep pre-empts nothing. Don't resolve the disagreement here; it is
   out of scope.
9. **A park is not a death (079-US4).** `_dead_edge`'s park guard is the only
   thing that spares a parked node's dependents, and the sweep must go
   through it, not around it. `tests/test_pause_is_not_a_kill.py` ends two
   epics with a dependent still PENDING after resume, and it must pass
   unedited.
10. **The landing task is not in the in-flight set, on purpose.** That is why
    the lock-out never saw a dead landing. Don't fix it by awaiting the poller
    or putting it in `in_flight`: 078-US3 keeps it in the background so other
    nodes run while a pull request sits in the queue, and
    `test_the_landing_poller_is_still_spawned_at_both_sites` holds that
    structure.
11. **Time skipping only advances while a client awaits the result.** Drive
    these epics with `run_epic` and bound them with `asyncio.wait_for`, as
    `tests/test_landing_poller_failure_is_visible.py` does. A test that steers
    an epic through queries pays the poll interval in real seconds. Removal
    retry backoff is skipped only while the result is being awaited.
12. **The judge sees only the diff.** Every scenario's proof is a test
    assertion, or a run pasted into the evidence file: commands, the pass
    count and the rendered status lines. Describing a run is not evidence.
    Run the failing control on your base first, and paste it too.
13. **Keep the docstrings true.** The merged branch's comment ("Removal
    precedes the terminal state…") and `_stop_landing`'s docstring both
    describe today's behaviour. Edit them to say what happens now. Don't leave
    a docstring the code contradicts, and don't delete one to save bytes.

## Refinement Record

```yaml
version: 1
reviewed_revision: 213149477bce943d333e852cec8f596dbe076682
stories:
  US1:
    tests:
    - path: tests/test_255_us1_merge_survives_cleanup.py
      status: new
      disposition: add
      assertion: A MERGED observation followed by a failed worktree removal ends MERGED, releases the merge-gated dependent exactly once, reports the failure as housekeeping, and replays deterministically with and without the patch.
      decision: spec.md FR-001 to FR-004
    - path: tests/test_landing_poller_failure_is_visible.py
      status: existing
      disposition: preserve
      assertion: A poll that raises before any MERGED observation still ends KILLED with landing poll stopped, and a cancelled poller records no reason.
      decision: spec.md Out of scope (R5 owns a failed read)
    - path: tests/test_127_us1_reason_survives_housekeeping.py
      status: existing
      disposition: preserve
      assertion: A housekeeping report is never promoted into terminal_reason.
      decision: spec.md FR-002
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: A merged node's worktree removal follows salvage and is its last activity; one PR and one enqueue per node.
      decision: spec.md FR-002
    preserved_behavior:
    - MERGED is recorded only after the removal attempt returns or fails, so the epic never completes with a removal in flight.
    - A failed read before MERGED, a kill while polling, and the queue classification behave as before.
    - Pre-fix workflow histories replay unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_255_us1_merge_survives_cleanup.py tests/test_landing_poller_failure_is_visible.py tests/test_127_us1_reason_survives_housekeeping.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the patch to reach the floor'
    writes:
    - factory/workgraph/workflow.py
    - tests/test_255_us1_merge_survives_cleanup.py
    - specs/255-cleanup-cannot-kill-a-landing/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 255-cleanup-cannot-kill-a-landing
      other_story: US2
      disposition: merge_order
      reason: US2 edits the same module and is declared depends_on_merged on US1.
    - path: factory/workgraph/workflow.py
      other_spec: 247-terminal-required-checks
      other_story: US1
      disposition: merge_order
      reason: 247 edits _poll_landing's landing consumer; this spec declares it in depends_on_landed.
    open_questions: []
  US2:
    tests:
    - path: tests/test_255_us2_stranded_dependents_say_why.py
      status: new
      disposition: add
      assertion: A dependent whose edge is dead when the scheduler exits ends KILLED, never dispatched, with a reason naming each dead dependency; waiting dependents stay PENDING.
      decision: spec.md FR-005 to FR-007
    - path: tests/test_pause_is_not_a_kill.py
      status: existing
      disposition: preserve
      assertion: A dependent of a parked node is locked, not dead, and ends PENDING at attempt 0.
      decision: spec.md FR-007
    - path: tests/test_109_us3_halt_mode.py
      status: existing
      disposition: preserve
      assertion: In halt-after-pass mode PASSED is terminal and nothing about it changes.
      decision: spec.md FR-007
    - path: tests/test_interpreter_us1.py
      status: existing
      disposition: preserve
      assertion: A crashed node's dependents are locked out KILLED by the reap path.
      decision: spec.md FR-006
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: A merge-gated edge stays locked while its dependency is enqueued and unlocks on MERGED.
      decision: spec.md FR-005
    preserved_behavior:
    - Lock-out never pre-empts a dispatch; the only new call site is the scheduler's exit.
    - _dead_edge, including its park guard, is the single definition of a dead edge.
    - Epic end state, the kill path and the roadmap's landed reading are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_255_us2_stranded_dependents_say_why.py tests/test_pause_is_not_a_kill.py tests/test_109_us3_halt_mode.py tests/test_interpreter_us1.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the sweep to reach the floor'
    writes:
    - factory/workgraph/workflow.py
    - tests/test_255_us2_stranded_dependents_say_why.py
    - specs/255-cleanup-cannot-kill-a-landing/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 247-terminal-required-checks
      other_story: US1
      disposition: merge_order
      reason: 247 edits _poll_landing's landing consumer; this spec declares it in depends_on_landed.
    open_questions: []
```
