# Plan: A roadmap run replays on any worker build

## Reviewed source

Reviewed at `fef1871038d4ddfbbd42cfd4befe13765e1ded6e` on `ergane-buildout`
(252 landed). Recheck every anchor by symbol at your assignment base. The
line numbers are hints.

- `factory/worker.py:360` — `_WorkerRevisionInterceptor` (the in-memory stamp; its `None` guard fills `RoadmapInput.worker_revision` and `EpicInput.worker_revision`)
- `factory/worker.py:329` — `build_worker` (default sandboxed runner, the interceptor, `ACTIVITIES`)
- `factory/roadmap/workflow.py:289` — `RoadmapInput` (`worker_revision` defaults to `None`)
- `factory/roadmap/workflow.py:211` — `_skew_park_detail` (pure; unchanged)
- `factory/roadmap/workflow.py:915` — `_run_inner` (the precedent: `workflow.patched("roadmap-early-signals-survive-carry-over")`)
- `factory/roadmap/workflow.py:1308` — `_dispatch` (step 7, the skew check: the tree read, then `_skew_park_detail(request.worker_revision, tree_revision)`)
- `factory/activities/roadmap_activities.py:989` — `tree_revision_activity` (the sibling the new activity sits beside)
- `factory/cli/roadmap.py:420` — `roadmap_status_command` (catches `RPCError` only)
- `factory/cli/roadmap.py:454` — `_is_wedged_workflow_task`
- `factory/cli/roadmap.py:459` — `_render_disposition`
- `factory/cli/status.py:613` — `_disposition` (how `ergane status` already degrades a refused reading)
- `tests/test_roadmap_scheduler.py:695` — `run_roadmap` (the harness; its activity list, `_BootRevisionInterceptor`, `child_starts`)
- `tests/test_roadmap_scheduler.py:176` — `_BootRevisionInterceptor` (the harness twin of the production interceptor)
- `tests/test_roadmap_operator_surface.py:586` — `test_supplied_authentic_histories_replay_deterministically` (the replay-a-history pattern)
- `tests/test_roadmap_wedge_visibility.py:163` — `FakeTemporalClient` (the faked floor for the status verb)

The production activity list is `ACTIVITIES` (`factory/worker.py:116`), and
the tree read is registered in it at `factory/worker.py:222`. The roadmap's activity options are `_FAST`
(`factory/roadmap/workflow.py:532`). `QUERY_REFUSED` is defined at
`factory/cli/status.py:159`. The harness's boot stamp is `HARNESS_REVISION`
(`tests/test_roadmap_scheduler.py:82`), `"feedc0d"`.

## US1 design

**The activity.** Add `worker_revision_activity` to
`factory/activities/roadmap_activities.py`, directly after
`tree_revision_activity`:

```python
@activity.defn
async def worker_revision_activity(stamp: str | None) -> str | None:
    return stamp
```

It is an echo, and that is the whole design. The stamp the workflow passes is
the in-memory one `_WorkerRevisionInterceptor` gave the worker now executing
the workflow task. The activity's result is written to history, so a replay
reads the recorded value and never the replaying worker's. It takes a bare
optional string, not a new record, so the payload-shape sweep has nothing new
to allowlist. Its docstring says why it reads nothing (FR-004): the workflow
already holds the right value, and the activity exists only to make it durable.

Register it in `ACTIVITIES` directly after `tree_revision_activity`, with a
`268-US1` comment in the style of the 156 line above it. Import it into
`factory/roadmap/workflow.py`'s `imports_passed_through` block beside
`tree_revision_activity`.

**The workflow.** In `_dispatch`, step 7, between the tree read's `try` and
the `_skew_park_detail` call:

```python
worker_revision = request.worker_revision
if workflow.patched("roadmap-worker-revision-recorded"):
    try:
        worker_revision = await workflow.execute_local_activity(
            worker_revision_activity, request.worker_revision, **_FAST
        )
    except FailureError as exc:
        self._park(spec_dir, "dispatch", self._roadmap_failure_message(exc))
        return
refusal = _skew_park_detail(worker_revision, tree_revision)
```

- **Local, not regular.** A local activity runs on the worker executing the
  task and records one marker, with no task-queue round trip. The prototype
  proved both kinds replay; local is the one that cannot be served elsewhere.
- **Per check, not per run.** A run that is open across a deploy and
  dispatches again afterwards must compare the worker serving it *then*.
  Recording at the check gives every comparison its own value.
- **The patch call sits at the check.** A history that never reached a skew
  check is unaffected. A pre-fix history replaying past a check answers
  `False` and keeps today's comparison (FR-002).
- Extend step 7's comment with one sentence naming 268 and why the value is
  recorded. Leave `_skew_park_detail` and the continue-as-new comment
  untouched: their reasoning still holds.

**The harnesses.** Eight test modules hand-build a roadmap worker's activity
list, and each of their roadmaps reaches the skew check. Each needs
`worker_revision_activity` imported and registered beside
`tree_revision_activity`, and nothing else:

- `tests/test_roadmap_scheduler.py` (`run_roadmap`, which most roadmap tests share)
- `tests/test_roadmap_operator_surface.py`
- `tests/test_roadmap_first_tick_on_fresh_init.py`
- `tests/test_roadmap_failure_notifications.py` (two lists)
- `tests/test_ergane_roadmap.py`
- `tests/test_scheduled_epics_carry_the_dials.py`
- `tests/test_023_us2_dispatch_pin.py`
- `tests/test_163_declared_gate_deadline.py`

US1-S5 needs a recording that raises. If `run_roadmap` cannot be handed a
replacement activity, add the smallest keyword that lets a test swap one
activity by name, and keep its default list as above.

**Tests** in `tests/test_268_us1_roadmap_replays_across_builds.py`. Drive
`run_roadmap` with `build_corpus` and `RoadmapWorld`, the way
`test_an_aligned_worker_dispatches_and_the_tree_seam_is_the_answer` does. The
`env` fixture is defined in `tests/test_roadmap_scheduler.py`, not in
`tests/conftest.py`, so import it from there along with the harness.

- **Fetch the first run** with `env.client.get_workflow_handle(handle.id,
  run_id=handle.first_execution_run_id).fetch_history()` (trap 1). Assert the
  history holds one `StartChildWorkflowExecutionInitiated`, so the test cannot
  pass on a history that never dispatched.
- **Replay** with `Replayer(workflows=[RoadmapWorkflow],
  interceptors=[_WorkerRevisionInterceptor(<stamp>)],
  workflow_runner=UnsandboxedWorkflowRunner())` and
  `raise_on_replay_failure=False`, asserting `replay_failure is None`. Use the
  production interceptor from `factory.worker`, not the harness twin, because
  the production interceptor is what the defect lives in.
- **S1.** A dispatch under `feedc0d`, replayed under `b0b0b0b` and under `None`.
- **S2.** `RoadmapWorld(tree_revision="deadf00")` parks. Replay under `deadf00`.
- **S3.** Record a dispatch with the patch reported absent, by wrapping
  `temporalio.workflow.patched` so it answers `False` for
  `roadmap-worker-revision-recorded` and delegates every other id. Restore it
  before replaying. Assert the history holds no marker naming that patch id,
  then replay under `feedc0d` (passes) and `b0b0b0b` (fails with `TMPRL1100`
  in the failure's text).
- **S5.** A replacement `@activity.defn(name="worker_revision_activity")`
  that raises a non-retryable `ApplicationError`. Two READY specs: both park
  with check `dispatch` and the error's text in the detail, no child starts,
  and the run returns its status.
- **S4** is the four existing tests, unedited.

**Evidence** in `specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us1-evidence.md`:
S1's replay under `b0b0b0b` failing on your unchanged base (the harness's own
`RoadmapWorkflow`, the production interceptor), then the passing run of the new
module and the harness modules.

**Writes**:
- `factory/activities/roadmap_activities.py`
- `factory/worker.py`
- `factory/roadmap/workflow.py`
- `tests/test_268_us1_roadmap_replays_across_builds.py`
- `tests/test_roadmap_scheduler.py`
- `tests/test_roadmap_operator_surface.py`
- `tests/test_roadmap_first_tick_on_fresh_init.py`
- `tests/test_roadmap_failure_notifications.py`
- `tests/test_ergane_roadmap.py`
- `tests/test_scheduled_epics_carry_the_dials.py`
- `tests/test_023_us2_dispatch_pin.py`
- `tests/test_163_declared_gate_deadline.py`
- `specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_268_us1_roadmap_replays_across_builds.py tests/test_roadmap_scheduler.py tests/test_roadmap_operator_surface.py tests/test_roadmap_first_tick_on_fresh_init.py tests/test_roadmap_failure_notifications.py tests/test_ergane_roadmap.py tests/test_scheduled_epics_carry_the_dials.py tests/test_023_us2_dispatch_pin.py tests/test_163_declared_gate_deadline.py tests/test_131_us3_roadmap_skips_a_built_spec.py tests/test_131_us5_bounded_reads.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One mechanism in three production modules, plus one line per harness. Expect
about 20 to 30 KB with the test and evidence. If it passes 55 KB, stop and ask
rather than trimming docstrings to fit.

## US2 design

**The verb.** In `roadmap_status_command`, keep the `RPCError` arm exactly as
it is, and add an arm for `QUERY_REFUSED` (import it from `factory.cli.status`):

1. Read the run's close status with `await handle.describe()`, taking
   `description.status`. A describe that raises anything, or a status of
   `None`, reads as `unknown`.
2. **Open run** (`WorkflowExecutionStatus.RUNNING`): raise `OperatorError`
   with `EXIT_TRANSPORT`. The sentence names the run, says its history does
   not replay on this worker, and quotes the refusal's first line. It ends
   "Terminate the run and let the schedule start a fresh one.", the wedged
   arm's remedy.
3. **`--json`**, any other status: raise `OperatorError` with
   `EXIT_TRANSPORT`. The sentence names the run, its close status and the
   refusal's first line. Stdout stays empty, because `--json` promises the
   query's document and there is none.
4. **Otherwise**: print `_render_disposition(location)`, then one line giving
   the run's close status (for example `last run: closed FAILED`), then one
   line saying the status is unavailable with the refusal's first line. Return
   `EXIT_OK`.

"First line" means the first line of `str(error)`, or the exception's type
name when that is empty: Temporal's nondeterminism text can carry a
multi-line payload. Keep the healthy path's call sequence unchanged: describe
only after a refused query.

**Tests** in `tests/test_268_us2_roadmap_status_degrades.py`. Reuse
`tests/test_roadmap_wedge_visibility.py`'s `FakeTemporalClient`,
`scheduled_floor`, `FakeWorkflow`, `invoke` and the `fake_temporal` fixture.
Import them, the fixture included, since it is defined in that module and not
in `tests/conftest.py`; do not edit that module. Its `_FakeWorkflowHandle.describe`
returns no `status`, so give your own module a handle or client subclass, or a
monkeypatch, whose describe returns one, or raises for S4. Raise
`temporalio.client.WorkflowQueryFailedError` with the real TMPRL1100 sentence
from the spec. Assert the exit code, both streams, the absence of `Traceback`
and `unexpected error`, and for S5 that the healthy and wedged outputs match
what the existing tests already pin.

**Evidence** in `specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us2-evidence.md`:
S1 on your unchanged base (the `unexpected error` line and its exit code), then
the passing run.

**Writes**:
- `factory/cli/roadmap.py`
- `tests/test_268_us2_roadmap_status_degrades.py`
- `specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_268_us2_roadmap_status_degrades.py tests/test_roadmap_wedge_visibility.py tests/test_roadmap_schedule_discovery.py tests/test_131_us1_roadmap_status_names_the_spec.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One arm in one function. Expect about 10 to 15 KB with the test and evidence.

## Named traps

1. **The child start is in the first run of the chain.** A roadmap run
   continues as new at the end of its tick, and the handle `run_roadmap`
   yields follows the chain to its latest run, which has no child. Fetch by
   `first_execution_run_id`. A test that replays the latest run passes on the
   unchanged base and proves nothing.
2. **Do not stop the interceptor from stamping.** Every harness drives the
   boot stamp through it (`run_roadmap(worker_revision=...)`), and pre-fix
   histories need it for today's path. The fix records what it stamped; it
   does not replace it.
3. **The activity must not read the boot revision itself.** Reading
   `_WORKER_REVISION` or `current_worker_boot_identity()` in the activity
   would ignore the harness's stamp. Every 156 test would then compare the
   test host's checkout instead of `HARNESS_REVISION`. Echo the argument.
4. **Do not touch the epic.** `EpicWorkflow` records nothing new.
   `_worker_advertisement` (`factory/cli/nouns/build.py`) reads an open
   epic's `epic_status` answer as the revision of the worker serving it now.
   A recorded stamp there would make the CLI refuse every dispatch after a
   redeploy. The complete-input arm is out of scope (spec, Out of scope).
5. **No new enforcement words anywhere under `factory/`.**
   `test_the_component_cannot_even_spell_a_cap` (`tests/test_final_sweep.py:627`)
   sweeps every module under `factory/` for the words in `ENFORCEMENT_WORDS`
   (`tests/test_final_sweep.py:470`), comments included. 252 lost an attempt to
   this.
6. **One patch id, spelled once per use.** `roadmap-worker-revision-recorded`
   is new. Do not reuse `roadmap-early-signals-survive-carry-over`, and do not
   rename an existing patch id: a renamed id makes every history recorded
   under the old one take the other branch.
7. **The park on a failed recording is the tree read's park.** Same check,
   `dispatch`, same `_roadmap_failure_message`, same `return`, so the line
   proceeds (156 trap 5). Never let the recording raise out of `_dispatch`.
8. **Activity-sequence assertions.** `tests/test_131_us3_roadmap_skips_a_built_spec.py`
   and `tests/test_131_us5_bounded_reads.py` record which activities a tick
   ran, through `_ActivityRecordingInterceptor`, which also sees local
   activities. They filter by name today. If one pins an exact sequence that
   now gains `worker_revision_activity`, stop and ask: it is not in Writes.
9. **The verb's `--json` is a contract.** It prints the query's document
   verbatim. A degraded reading under `--json` is a refusal on stderr, never
   a new JSON shape on stdout.
10. **The judge sees only the diff.** Paste each story's failing control from
    your unchanged base, then the passing run, into its evidence file.

## Refinement Record

```yaml
version: 1
reviewed_revision: fef1871038d4ddfbbd42cfd4befe13765e1ded6e
stories:
  US1:
    tests:
    - path: tests/test_268_us1_roadmap_replays_across_builds.py
      status: new
      disposition: add
      assertion: A roadmap run that dispatched under one stamp replays under another stamp and under None; a run that parked for skew replays under a stamp equal to the recorded tree revision; a run recorded without the new patch marker replays under its own stamp and still fails under another; a recording that raises parks the spec with check dispatch and the line proceeds.
      decision: spec.md FR-001 to FR-004
    - path: tests/test_roadmap_scheduler.py
      status: existing
      disposition: preserve
      assertion: The harness registers worker_revision_activity; the four 156 skew tests pass unedited.
      decision: spec.md FR-003
    - path: tests/test_roadmap_operator_surface.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; the authentic legacy histories still replay.
      decision: spec.md FR-002
    - path: tests/test_roadmap_first_tick_on_fresh_init.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; the first tick still dispatches.
      decision: spec.md FR-003
    - path: tests/test_roadmap_failure_notifications.py
      status: existing
      disposition: preserve
      assertion: Both hand-built workers register worker_revision_activity; failure notices are unchanged.
      decision: spec.md FR-003
    - path: tests/test_ergane_roadmap.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; the verb's behaviour is unchanged.
      decision: spec.md FR-003
    - path: tests/test_scheduled_epics_carry_the_dials.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; scheduled epics still carry the dials.
      decision: spec.md FR-003
    - path: tests/test_023_us2_dispatch_pin.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; the dispatch pin is unchanged.
      decision: spec.md FR-003
    - path: tests/test_163_declared_gate_deadline.py
      status: existing
      disposition: preserve
      assertion: The hand-built worker registers worker_revision_activity; the declared gate deadline still reaches the child.
      decision: spec.md FR-003
    - path: tests/test_131_us3_roadmap_skips_a_built_spec.py
      status: existing
      disposition: preserve
      assertion: A built spec is skipped before any dispatch read.
      decision: spec.md FR-003
    - path: tests/test_131_us5_bounded_reads.py
      status: existing
      disposition: preserve
      assertion: Each tick's reads stay bounded.
      decision: spec.md FR-003
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every boundary record has a default or is allowlisted; the activity adds no record.
      decision: spec.md FR-004
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - _skew_park_detail, its wording and its None arms are unchanged.
    - The interceptor still stamps RoadmapInput and EpicInput with its None guard.
    - Continue-as-new still carries no stamp.
    - EpicWorkflow, epic_status and the CLI skew refusal are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_268_us1_roadmap_replays_across_builds.py tests/test_roadmap_scheduler.py tests/test_roadmap_operator_surface.py tests/test_roadmap_first_tick_on_fresh_init.py tests/test_roadmap_failure_notifications.py tests/test_ergane_roadmap.py tests/test_scheduled_epics_carry_the_dials.py tests/test_023_us2_dispatch_pin.py tests/test_163_declared_gate_deadline.py tests/test_131_us3_roadmap_skips_a_built_spec.py tests/test_131_us5_bounded_reads.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; before redeploying, replay plate-solver''s closed roadmap-specs-2026-10-29T11:40:00Z with the landed code under stamp 0624bad0 and expect a clean replay (the patch gate keeps a real pre-fix history on today''s path); redeploy only between epics and not while plate-solver''s epic-012 is open (C8)'
    writes:
    - factory/activities/roadmap_activities.py
    - factory/worker.py
    - factory/roadmap/workflow.py
    - tests/test_268_us1_roadmap_replays_across_builds.py
    - tests/test_roadmap_scheduler.py
    - tests/test_roadmap_operator_surface.py
    - tests/test_roadmap_first_tick_on_fresh_init.py
    - tests/test_roadmap_failure_notifications.py
    - tests/test_ergane_roadmap.py
    - tests/test_scheduled_epics_carry_the_dials.py
    - tests/test_023_us2_dispatch_pin.py
    - tests/test_163_declared_gate_deadline.py
    - specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_268_us2_roadmap_status_degrades.py
      status: new
      disposition: add
      assertion: A closed run whose query is refused prints the disposition, its close status and the refusal and exits 0; an open one exits EXIT_TRANSPORT naming the run and the terminate remedy; --json leaves stdout empty and exits EXIT_TRANSPORT; a failing describe reports the status as unknown; healthy and wedged output is unchanged.
      decision: spec.md FR-006 to FR-008
    - path: tests/test_roadmap_wedge_visibility.py
      status: existing
      disposition: preserve
      assertion: A wedged workflow task still names the run and the terminate remedy.
      decision: spec.md FR-008
    - path: tests/test_roadmap_schedule_discovery.py
      status: existing
      disposition: preserve
      assertion: The discovery ladder and the disposition lines are unchanged.
      decision: spec.md FR-006
    - path: tests/test_131_us1_roadmap_status_names_the_spec.py
      status: existing
      disposition: preserve
      assertion: A healthy status still names each spec.
      decision: spec.md FR-008
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A healthy query's output, with and without --json, is byte-identical.
    - The wedged-task RPCError arm and its wording are unchanged.
    - The healthy path makes no describe call.
    checks:
      development:
      - uv run pytest -q tests/test_268_us2_roadmap_status_degrades.py tests/test_roadmap_wedge_visibility.py tests/test_roadmap_schedule_discovery.py tests/test_131_us1_roadmap_status_names_the_spec.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the verb is CLI code and reaches the floor with the next checkout update, no worker redeploy needed'
    writes:
    - factory/cli/roadmap.py
    - tests/test_268_us2_roadmap_status_degrades.py
    - specs/268-a-roadmap-run-replays-on-any-worker-build/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
