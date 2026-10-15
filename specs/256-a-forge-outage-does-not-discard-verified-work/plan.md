# Plan: A forge outage does not discard verified work

## Reviewed source

Reviewed at `b148a3f93f8d82758e0d077a5fdf7ca8bfd92341` on `ergane-buildout`.
255 has landed there as a spec but not as code, and 247 has not landed. Both
edit `_poll_landing` before this spec dispatches, so recheck every anchor by
symbol at the assignment base. The line numbers are hints.

Re-reviewed at `f37725cf81a15a83b44e50cb3384914103008354`, after 247 and 255
landed (Operator, 2026-10-14). Neither touches the `poll_landing` call this
spec wraps, and none of the three test files it edits changed. What changed
around it:

- 255 guards `_stop_landing` for an already-MERGED node.
- 255 catches the worktree-removal failure on the MERGED branch, behind the
  `merged-survives-cleanup` patch.
- 255 locks out dead-edge dependents when the scheduler exits.
- 247 reads required checks over GraphQL inside `GhClient`.

Traps 17 and 18 cover the two that this spec's tests meet.

- `factory/workgraph/workflow.py:4953` — `_poll_landing` (US1: the `poll_landing` call is the only thing wrapped)
- `factory/workgraph/workflow.py:4814` — `_ride_landing` (unchanged; it still catches everything that is not a failed forge call)
- `factory/workgraph/workflow.py:4847` — `_stop_landing` (unchanged except by 255)
- `factory/workgraph/workflow.py:4340` — `_page_the_operator` (the escalation child both stories page through)
- `factory/workgraph/workflow.py:4410` — `_refuse_unoffered` (079-US1's re-ask rule)
- `factory/workgraph/workflow.py:4589` — `_escalate_ref_conflict` (the model: a page raised from landing code, reason written at page time)
- `factory/workgraph/workflow.py:5949` — `_apply_landing_resolution` (the ending semantics to reuse)
- `factory/workgraph/workflow.py:4711` — `_land` (US2: the first landing's open and enqueue)
- `factory/workgraph/workflow.py:4529` — `_open_landing` (US2)
- `factory/workgraph/workflow.py:5739` — `_reenqueue` (US2: the requeue path's open and enqueue)
- `factory/workgraph/workflow.py:2393` — `_kill_landings` (trap 7)
- `factory/workgraph/workflow.py:1151` — `epic_status` (FR-002: where `NodeStatus` is built)
- `factory/workgraph/workflow.py:581` — `_failure_detail`
- `factory/mergequeue/models.py:422` — `LandingConfig`
- `factory/mergequeue/models.py:207` — `PrSnapshot` (its merged state; trap 14 on `auto_merge_requested`)
- `factory/workgraph/models.py:366` — `NodeRecord`
- `factory/cli/landing.py:118` — `add_landing_dial_flags`
- `factory/cli/landing.py:82` — `_dial`
- `factory/cli/nouns/build.py:522` — `render_status`
- `factory/activities/merge_activities.py:425` — `open_landing_pr` (idempotent through `find_proposal`; unchanged)
- `factory/activities/merge_activities.py:515` — `enqueue_landing` (maps every `ForgeError` to `rejected`; unchanged)
- `factory/activities/merge_activities.py:535` — `poll_landing` (unchanged)
- `factory/mergequeue/gh.py:599` — `_classify` (unchanged; trap 5)
- `factory/verify/ladder.py:116` — `offered_choices`
- `tests/test_landing_poller_failure_is_visible.py:139` — `PollingWorld`
- `tests/test_interpreter.py:890` — `ScriptedWorld`

The dial table is `LANDING_DIAL_FLAGS` (`factory/cli/landing.py:68`). The retry
budget every forge call already spends is `_RETRIES`
(`factory/workgraph/workflow.py:406`), carried by `_FAST`
(`factory/workgraph/workflow.py:453`) and `_GIT`
(`factory/workgraph/workflow.py:468`). Neither changes: the bound sits above
them.

> **Prior attempt, 2026-10-14.** The first dispatch, epic base `e3943daf`,
> implemented US1. Its own full self-check passed. The factory gate then failed
> twice, for reasons in the host rather than in US1:
>
> - The worker units ran gates at the systemd default limit of 1,024 open files,
>   while the builder ran at 524,288. One gate worker hit EMFILE after a Temporal
>   test-server fixture failed at setup.
> - At `local-12`, the kill-deadline test in `tests/test_us4_boundary.py` is
>   sensitive to load.
>
> The Operator fixed the host on 2026-10-15: gates now run at `local-8` with a
> limit of 65,536 open files. The third launch rightly declined to widen scope,
> and the epic's launch allowance ran out. Its commits are on `origin` at
> `b8847483`, branch `operator/256-attempt1`:
>
> - `d831459`: queued landings keep watching through a forge outage
> - `e9b9fc4`: the status-defaults control for the forge-outage dial
>
> You may start from them. Skip `02975b2`, `8903e38`, `b51e247` and `b884748`.
> They record that attempt's evidence and the host failures, not this story. Treat
> that code as a draft, not as reviewed. Your evidence must be produced fresh on
> your own base: the failing controls first, then the passing run. Do not repair
> the shared test infrastructure. It stays outside Writes.

## US1 design

**The dial.** Add `forge_unavailable_after_s: int = 1800` to `LandingConfig`,
with a comment naming D-074. Add `--forge-unavailable-after-s` to
`LANDING_DIAL_FLAGS` and to `add_landing_dial_flags`, refused below 1 through
`_dial(..., floor=1)`. Every `EpicInput` site already builds the config from
that table, so nothing else is wired by hand.

**The window, on the node.** Add two defaulted fields to `NodeRecord`:
`forge_unavailable_since: str | None` and `forge_unavailable_reason: str | None`.
They live on the node, not the landing, because US2's open failures happen
before a landing exists. Carry both onto `NodeStatus` in `epic_status`, also
defaulted. `render_status` prints one token when they are set:
`  forge unavailable since <since>: <reason>`, flattened like `_reason_token`.

**The poll.** In `_poll_landing`, wrap only the
`workflow.execute_activity(poll_landing, …)` call in `try/except ActivityError`.
On that branch:

- Call `workflow.patched` with one new id, for example
  `"forge-failure-is-unknown"`. If it answers False, re-raise. Old histories
  keep their path.
- Set `forge_unavailable_since` if it is unset; never move it while failures
  continue. Set `forge_unavailable_reason` to `_failure_detail(exc)`.
- If less than `config.forge_unavailable_after_s` has passed since
  `forge_unavailable_since`, measured in workflow time, `continue`: the loop
  waits the poll interval and asks again.
- On a successful read, clear both fields, then classify exactly as today.

**The page.** At the bound, call one new helper, for example
`_page_forge_unavailable`. It builds the page and the operator's answer is
applied in place; US2 reuses the helper. It:

- writes `terminal_reason` as the ref-conflict page does, naming the pull
  request, the unavailable span and the reason;
- builds an `EscalationRequest` whose `history_summary` says the same;
- offers `offered_choices(retry_grants_work=True)`;
- pages through `_page_the_operator` with cause `"forge_unavailable"`;
- keeps 079-US1's refusal loop (`_refuse_unoffered`,
  `_REFUSALS_BEFORE_FAILSAFE`), as `_escalate_ref_conflict` does.

`None`, or an undelivered page, is the KILL fail-safe. The answers:

- **RETRY:** set `forge_unavailable_since` to now and keep riding. Nothing is
  pushed, opened or enqueued.
- **Every other answer:** apply the same endings `_apply_landing_resolution`
  applies (KILL, PAUSE_EPIC, KILL_EPIC, and expiry), with the same branch
  preservation, packet and archive steps. If its signature gets in the way,
  factor its ending half into one helper and call it from both places
  (trap 8).

**Tests** in `tests/test_256_us1_landing_rides_out_a_forge_outage.py`. Reuse
`PollingWorld`: its `_Refuse` answer raises `ApplicationError`, which reaches
the workflow as `ActivityError` once the activity's budget is spent. Use a
connection-shaped message, never a captured live one. Set a small bound
through `LandingConfig(forge_unavailable_after_s=…, poll_interval_s=…)` so
histories stay small, and keep one test at the default to prove 1800
(trap 4). Script the page answer with `ScriptedWorld`'s `press` and expiry
knobs.

**Replace** the three refused-poll tests in
`tests/test_landing_poller_failure_is_visible.py`:
`test_a_landing_poll_that_dies_stops_reporting_enqueued`,
`test_the_stopped_poller_names_its_reason_in_the_rendered_status` and
`test_a_poller_spawned_by_the_requeue_path_is_watched_too`. A failed read no
longer stops the poller. What those tests proved still has to be proved for
an exception that is not a failed forge call, so keep their names. Drive
them with a ride that raises from something else (trap 12). The requeue-path
test also proves the second spawn site keeps watching through a forge
failure. `test_a_poll_that_fails_once_and_recovers_lands_normally`,
`test_a_kill_while_a_landing_polls_behaves_as_it_did_before`,
`test_the_landing_poller_is_still_spawned_at_both_sites` and
`test_another_node_runs_while_a_landing_is_still_polling` must pass unedited.

**Extend** `tests/test_landing_dials_reach_the_epic.py`:
- add `assert landing.forge_unavailable_after_s == 1800` to
  `test_nothing_set_leaves_all_four_dials_at_todays_values`;
- add a below-floor `--forge-unavailable-after-s 0` case to
  `test_an_impossible_dial_is_refused_by_name_at_the_command`'s
  parametrization.

The set-based and `ast`-based tests then hold the dial everywhere else.

**Writes**:
- `factory/mergequeue/models.py`
- `factory/workgraph/models.py`
- `factory/cli/landing.py`
- `factory/cli/nouns/build.py`
- `factory/workgraph/workflow.py`
- `tests/test_256_us1_landing_rides_out_a_forge_outage.py`
- `tests/test_landing_poller_failure_is_visible.py`
- `tests/test_landing_dials_reach_the_epic.py`
- `specs/256-a-forge-outage-does-not-discard-verified-work/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

## US2 design

**Open.** In `_open_landing`, an `ActivityError` from `open_landing_pr` whose
cause is not `LANDING_REF_CONFLICT`, not `LANDING_PUSH_REFUSED` and not
`PUSH_FAILED` follows US1's window. Behind the same patched id:

1. record `forge_unavailable_since` and `forge_unavailable_reason`;
2. sleep the landing's poll interval with `workflow.sleep`, or a
   `wait_condition` on `_kill_requested` with that timeout, as
   `_poll_landing` waits;
3. call `open_landing_pr` again, until it succeeds or the bound passes;
4. at the bound, page through `_page_forge_unavailable`. RETRY restarts the
   window. An ending answer returns `None` from `_open_landing`, which both
   callers already treat as "the node has been ended or parked".

The activity is already idempotent: `find_proposal` reuses the branch's open
pull request. Keep it that way.

The two non-retryable types keep their own routes: the ref conflict goes to
its escalation at once, and the ownership refusal is raised as today.
`PUSH_FAILED` keeps its route too: Temporal's three attempts, then KILLED with
git's reason, and no page. A git push failure is not a failed forge call
(FR-007), and
`tests/test_100_ref_conflict_escalates.py::test_an_ordinary_push_failure_still_retries_and_pages_nobody`
pins exactly that and must pass unedited.

> **Prior attempt, 2026-10-15 (US2).** The first US2 dispatch, base
> `327d6321`, asked this question, and the Operator answered: preserve
> `PUSH_FAILED`'s route, as above. The epic's launch allowance had run out, so
> it ended there. Its commits are on `origin` at `b6e6b1c3`, branch
> `operator/256-us2-attempt1`:
>
> - `99eab10`: the failing controls for open and enqueue outages
> - `9b5ea0b`: the read-before-enqueue negative control and baseline evidence
>
> You may start from them. Skip `b6e6b1c`: it is the salvage record. Treat that
> code as a draft. Your evidence must be produced fresh on your own base.

**Enqueue.** In both `_land` and `_reenqueue`, `enqueued.rejected` no longer
ends the node, and no longer pages through `_escalate_and_apply`, which would
spend a recovery cycle on a forge outage. Behind the same patched id, a
rejected request:

1. records the window and the rejection's reason;
2. marks the landing `enqueue_unconfirmed=True`, a new defaulted `Landing`
   field;
3. sets the landing ENQUEUED, as an accepted request does;
4. starts the ride at the site that already starts it, so no new spawn site
   is added.

In `_poll_landing`, after a successful read that classifies to nothing
terminal, a landing whose enqueue is unconfirmed sends `enqueue_landing`
again:
- **Accepted:** clears the flag and the window.
- **Rejected:** stays in the window, and at the bound pages through the same
  helper.

A read that says MERGED takes the existing MERGED branch, so no enqueue
request is sent after a merge is observed. Never record `DEQUEUED_BY_HUMAN`
for a rejected request. The forge-unavailable token on the status line is
what tells an Operator that the ENQUEUED landing has not been confirmed.

**Tests** in `tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py`.
Subclass `ScriptedWorld` and replace only `open_landing_pr`, `enqueue_landing`
and `poll_landing`, matched by activity name, as `PollingWorld` does. Each
answers from a per-node script: fail, reject, succeed or merged. Cover:

- open failing then succeeding: one PR number in `script.landing_requests`'
  results;
- enqueue rejected then accepted on the first landing and on the requeue
  path;
- enqueue rejected while the next read says MERGED: no enqueue request
  after that read;
- open and enqueue past the bound: one page, then expiry ending KILLED with
  the reason;
- the ref-conflict and ownership controls, through
  `tests/test_100_ref_conflict_escalates.py` unedited.

**Writes**:
- `factory/mergequeue/models.py`
- `factory/workgraph/workflow.py`
- `tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py`
- `specs/256-a-forge-outage-does-not-discard-verified-work/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

**Size.** US1 is the larger story: one dial, two record fields, one token,
the poll window and the page helper, plus three replaced tests. Expect about
40 to 45 KB. US2 should come in around 25 to 30 KB. If either passes 60 KB,
stop and ask rather than trimming docstrings to fit.

## Named traps

1. **Wrap the forge call, not the ride.** Only `poll_landing`'s activity call
   (US1) and `open_landing_pr` or `enqueue_landing` (US2) become unknown. A
   bug in `classify`, a raise in 255's cleanup, or any other exception must
   still reach `_ride_landing` and `_stop_landing`, which is 078-US3's
   visible stop (FR-007).
2. **Catch `ActivityError`, never `BaseException`.** `_kill_landings` cancels
   the ride, and `asyncio.CancelledError` must pass through.
   `test_a_kill_while_a_landing_polls_behaves_as_it_did_before` is the
   control.
3. **Replay needs the patch; the proof needs no fixture.** A failed forge
   call used to end the ride, or kill the node through `_reap_finished`. Now
   it schedules timers and more calls, so the commands differ. A query on a
   closed workflow replays it, so without the patch, `ergane build status` on
   any retained epic whose history holds one of these failures (166's, for
   one) fails with a nondeterminism error. To make the pre-fix history in the
   test, run the S1 epic with `workflow.patched` monkeypatched to answer False
   for your id only, delegating every other id to the real function, as
   `tests/test_238_complete_review_input.py` patches it. Fetch that history,
   restore the real function, and replay both histories with
   `Replayer(workflows=[EpicWorkflow], workflow_runner=UnsandboxedWorkflowRunner())`.
   Do not commit a recorded history: one epic's history is about 230 KB
   (`tests/fixtures/replay-032/`).
4. **Bound in workflow time, tested small, plus one test at the default.**
   Measure from `forge_unavailable_since` with the workflow clock, never wall
   time. Time skipping only advances while a client awaits the result, so
   drive these epics with `run_epic` and bound them with `asyncio.wait_for`.
   Small `poll_interval_s` and `forge_unavailable_after_s` keep each history
   short. Keep one test at the default of 1800 seconds, with a 60-second
   interval and time skipping, so the literal default is exercised and not
   only parsed. That is 081's trap 2: storing a value is not implementing a
   dial.
5. **Do not branch on the error kind.** `GhClient._classify` files
   `error connecting to api.github.com` as `GH_REFUSED`, which was reproduced
   on 2026-10-13. A remedy keyed on the kind would treat the 166 outage as a
   refusal. This factory has paid for remedies keyed on a status code before:
   a LiteLLM cooldown passed for a rate limit. The rule here is kind-blind on
   purpose (D-074). Leave `_classify`, `ForgeError` and the activities alone.
6. **RETRY re-sends nothing, and the ride survives it in place.** Do not
   route an unavailable landing through `_run_recovery` or `_reenqueue`: they
   push, open and enqueue, and they spend recovery budgets. Do not add a
   third `ensure_future` site either:
   `test_the_landing_poller_is_still_spawned_at_both_sites` pins exactly two.
7. **KILL_EPIC from the ride: end the node first, then set the flag.**
   `_kill_landings` cancels every ride task once `_kill_requested` is set,
   which would abort this node's teardown halfway. The ref-conflict page sets
   the flag first, but it runs in the scheduler's in-flight set, where the
   drain waits for it. The ride does not.
8. **One set of endings.** PAUSE_EPIC parks the node (`_PARKED`), ends the
   landing KILLED and pauses the epic exactly as `_apply_landing_resolution`
   does. 079-US4's park guard in `_dead_edge` then spares the merge-gated
   dependents. Don't write a third copy of KILL, PAUSE_EPIC or KILL_EPIC.
9. **The escalation timeout is the epic's.** The ride holds no `EpicInput`.
   Carry the timeout on the instance, the way `_landing_config` is carried
   (set once in `run`), never as a literal.
10. **Keep 081's dial discipline.** Name the new default literally in the
    defaults control, refuse a bad value at parse time, and never compare
    against `LandingConfig()`. The dial table and the `ast` site test do the
    rest.
11. **Defaulted fields only.** `tests/test_temporal_payload_shape.py`: a field
    an older payload never carried is a `TypeError` on decode, and a
    `NodeStatus` query against an older epic would die on it.
12. **Replace, don't delete, 078's stopped-poller tests.** Its FR-008 and
    FR-009 still hold for a poller that genuinely stops. Inject a raise that
    is not a forge call, such as a `classify` that raises, and assert the same
    visible stop: not ENQUEUED, the reason rendered, both spawn sites watched.
13. **The stall clock keeps running through an outage.** It runs from
    enqueue, and this spec does not change it (R6 does). Keep scripted
    outages well short of `stall_after_s`, or a test will classify STALLED on
    its first good read and look like a regression.
14. **A rejected enqueue is ambiguous, and auto-merge state can't settle it.**
    A forge failure and a genuine refusal both come back as `rejected=True`,
    so treat both as unconfirmed under the bound. Do not infer "already
    queued" from `auto_merge_requested`: GitHub clears it when the queue takes
    the pull request, and the old auto-merge-absence heuristic killed 009/us1
    four seconds before GitHub merged it (`701a7f5`). A re-request against a
    pull request GitHub already queued may itself be refused. That is
    unconfirmed too: the next read catches the merge, and the bound pages if
    it never comes.
15. **Never a second pull request.** `open_landing_pr` reuses the branch's
    open pull request through `find_proposal`. Retry the activity, never
    `open_proposal` from the workflow, and assert one PR number per branch.
16. **The judge sees only the diff.** Paste each run, the failing control
    first, into the story's evidence file: commands, pass counts, rendered
    status lines and the page's text. No test touches a live forge, `gh` or
    a network.
17. **247's required-check read fails inside `poll_landing`, and that is this
    spec's case.**
    - `GhClient` raises `GH_REFUSED` when its GraphQL reading comes back
      partial, missing or as a provider error ("required check observation:
      …"). That raise happens inside the `poll_landing` activity.
    - Under this spec, that failure is therefore an unknown forge read. It
      keeps watching and pages at the bound, exactly like a connection
      error. That is the stated intent, so don't special-case it.
    - A snapshot that is *read* and reports a required check failing to
      execute is different. It is 247's CHECK_EXECUTION exit, and it still
      ends KILLED. Keep one test of each.
18. **After a forge page ends a node, its dependents end with a reason, not
    PENDING.**
    - Since 255, the scheduler's exit locks out every dead-edge dependent
      with `not dispatched: <dep> did not merge`.
    - The reproduction under "What happened" predates that. Assert the
      locked-out reason, not `PENDING attempt 0`, wherever a test answers
      the page with KILL.
    - A node that rides out the outage and ends MERGED releases its
      dependent exactly once (255-US1).

## Refinement Record

```yaml
version: 1
reviewed_revision: f37725cf81a15a83b44e50cb3384914103008354
stories:
  US1:
    tests:
    - path: tests/test_256_us1_landing_rides_out_a_forge_outage.py
      status: new
      disposition: add
      assertion: A landing whose reads fail keeps riding, shows the unavailable window, lands a merge that happened during the outage, pages once at the bound with RETRY and the endings, honours the dial and its default, and replays with and without the patch.
      decision: spec.md FR-001 to FR-004 and FR-007; docs/decisions.md D-074
    - path: tests/test_landing_poller_failure_is_visible.py
      status: existing
      disposition: replace
      assertion: A poller stopped by an exception other than a failed forge call still stops visibly, with its reason rendered at both spawn sites; a failed forge read keeps the ride alive.
      decision: spec.md FR-001 and FR-007; docs/decisions.md D-074
    - path: tests/test_landing_dials_reach_the_epic.py
      status: existing
      disposition: preserve
      assertion: Every landing default is named literally, now including 1800, and every dial is offered by the command and refused below its floor.
      decision: spec.md FR-004
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Ordinary landings open one PR, enqueue once, poll to MERGED and remove the worktree last.
      decision: spec.md FR-007
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every payload field has a default or an allowlisted reason.
      decision: spec.md FR-007
    preserved_behavior:
    - A kill while polling records no reason, a single failed read is invisible, and the ride is spawned at exactly two sites.
    - Queue classification, the stall window and every non-forge exception path are unchanged.
    - Pre-change workflow histories replay unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_landing_poller_failure_is_visible.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the window to reach the floor'
    writes:
    - factory/mergequeue/models.py
    - factory/workgraph/models.py
    - factory/cli/landing.py
    - factory/cli/nouns/build.py
    - factory/workgraph/workflow.py
    - tests/test_256_us1_landing_rides_out_a_forge_outage.py
    - tests/test_landing_poller_failure_is_visible.py
    - tests/test_landing_dials_reach_the_epic.py
    - specs/256-a-forge-outage-does-not-discard-verified-work/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/mergequeue/models.py
      other_spec: 256-a-forge-outage-does-not-discard-verified-work
      other_story: US2
      disposition: merge_order
      reason: US1 adds the dial and US2 adds the enqueue_unconfirmed field to the same module; US2 is declared depends_on_merged on US1.
    - path: factory/workgraph/workflow.py
      other_spec: 256-a-forge-outage-does-not-discard-verified-work
      other_story: US2
      disposition: merge_order
      reason: US2 reuses US1's window and page helper in the same module and is declared depends_on_merged on US1.
    - path: factory/workgraph/workflow.py
      other_spec: 255-cleanup-cannot-kill-a-landing
      other_story: US1
      disposition: merge_order
      reason: 255 edits _poll_landing's MERGED branch and _stop_landing; this spec declares it in depends_on_landed.
    - path: factory/workgraph/workflow.py
      other_spec: 247-terminal-required-checks
      other_story: US1
      disposition: merge_order
      reason: 247 edits _poll_landing's landing consumer; this spec declares it in depends_on_landed.
    open_questions: []
  US2:
    tests:
    - path: tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
      status: new
      disposition: add
      assertion: A failing open or a rejected enqueue, on the first landing and on the requeue path, is retried under the bound, reuses one PR, stops enqueueing once the PR reads MERGED, pages once at the bound, and never records DEQUEUED_BY_HUMAN.
      decision: spec.md FR-005 and FR-006; docs/decisions.md D-074
    - path: tests/test_100_ref_conflict_escalates.py
      status: existing
      disposition: preserve
      assertion: A non-fast-forward push refusal pages through its own escalation at once.
      decision: spec.md FR-006
    - path: tests/test_merge_activities.py
      status: existing
      disposition: preserve
      assertion: enqueue_landing still maps a forge refusal to rejected and open_landing_pr still reuses an open PR.
      decision: spec.md FR-006
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Ordinary landings open one PR, enqueue once and land.
      decision: spec.md FR-007
    preserved_behavior:
    - Ref-conflict and ownership push refusals keep their routes.
    - The activities and the forge taxonomy are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py tests/test_100_ref_conflict_escalates.py tests/test_merge_activities.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the window to reach the floor'
    writes:
    - factory/mergequeue/models.py
    - factory/workgraph/workflow.py
    - tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
    - specs/256-a-forge-outage-does-not-discard-verified-work/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 255-cleanup-cannot-kill-a-landing
      other_story: US1
      disposition: merge_order
      reason: 255 edits the same landing code; this spec declares it in depends_on_landed.
    - path: factory/workgraph/workflow.py
      other_spec: 247-terminal-required-checks
      other_story: US1
      disposition: merge_order
      reason: 247 edits _poll_landing's landing consumer; this spec declares it in depends_on_landed.
    open_questions: []
```
