---
state: landed
depends_on_landed: []
fixes:
- roadmap/a-run-that-started-a-child-cannot-replay-on-another-worker-revision
---

# A roadmap run replays on any worker build

## Scope and authority

Bryan asked for this fix on 2026-10-30, from the plate-solver operator's
diagnosis, as a new spec (261 is the Rust boundary spec, and 262 to 267 are
earmarked by the 2026-10-16 cleanup plan). The ledger key above was first
recorded on 2026-10-16 and re-sighted live on 2026-10-30. The design is the
Operator's.

Two stories:

- **US1.** The roadmap records, in its own history, the worker revision its
  dispatch skew check compares, so a run that started a child replays on any
  build.
- **US2.** `ergane roadmap status` answers without a traceback when the last
  run's history will not replay on the worker that answers the query.

156's intent stays: the stamp is the revision of the worker serving the run,
taken by `_WorkerRevisionInterceptor`, re-stamped per continue-as-new run, and
compared against the tree revision at each dispatch. The only change is that
the value compared is written to history once per check, so a replay reads the
recorded value instead of the replaying worker's own.

## What happened

**The mechanism (2026-10-16, proven offline).** `_WorkerRevisionInterceptor`
fills `RoadmapInput.worker_revision` with the executing worker's revision
whenever the recorded start arguments carry `None`, which a schedule-started
run always does. The fill happens in memory and never reaches history.
`_dispatch` then branches on `_skew_park_detail(request.worker_revision,
tree_revision)`: equal starts the child, different parks. On replay the tree
revision comes back from history, but the stamp comes from the replaying
worker. On any other build the comparison takes the other branch and meets a
recorded `StartChildWorkflowExecutionInitiated`.

**The re-sighting (2026-10-30, live).** After the worker was redeployed to
`27d11763`, `ergane roadmap status specs` failed with:

```text
[TMPRL1100] Nondeterminism error: Activity machine does not handle this event: HistoryEvent(id: 67, StartChildWorkflowExecutionInitiated)
```

The query replayed plate-solver's last run, `roadmap-specs-2026-10-29T11:40:00Z`.
That run is closed (FAILED), every one of its workflow tasks ran on `0624bad0`,
and it started epic-012. The Operator replayed that history with today's
`RoadmapWorkflow` and the production interceptor:

- stamped `0624bad0`: PASS
- stamped `27d11763`: TMPRL1100 at event 67
- stamped `None`: TMPRL1100 at event 67

**The reach.**

- Every redeploy breaks `roadmap status` on every target until that target's
  next tick, because the status query replays a closed run. The verb prints
  `ergane: unexpected error (...)`. `ergane status` already degrades this
  reading to `dispatch: unavailable (...)`.
- A roadmap run that is open across a deploy, and whose next workflow task
  replays on the new build, wedges. This is the C8 hazard the Operator works
  around by not redeploying while an epic is open.

**The fix, proven on a prototype (2026-10-30).** A scratch workflow passed the
interceptor's stamp through an echo activity behind `workflow.patched` before
branching on it. A history recorded under stamp `aaaa` then replayed cleanly
under `bbbb` and under `None`, both as a local activity and as a regular one.
The same workflow without the echo failed exactly like production.

## User Scenarios & Testing

### User Story 1 - A roadmap run that started a child replays on any build (Priority: P1)

As an Operator, when I redeploy the worker, every roadmap run's history,
open or closed, still replays on the new build, so the status query answers
and an open run keeps going.

**Independent Test**: Run the roadmap harness on a worker stamped with one
revision until it dispatches a spec. Replay the first run's history with the
production `RoadmapWorkflow` and `_WorkerRevisionInterceptor` under other
revisions. Repeat for a run that parked a spec for skew, and for a run recorded
without the new marker.

**Acceptance Scenarios**:

1. **Given** a roadmap run whose worker was stamped `feedc0d`, whose tree answered `feedc0d`, and which started the child `epic-001-alpha` in its first run, **When** that first run's history is replayed through `Replayer` with the production `RoadmapWorkflow` and `_WorkerRevisionInterceptor("b0b0b0b")`, and again with `_WorkerRevisionInterceptor(None)`, **Then** both replays complete with no replay failure.
2. **Given** a roadmap run whose worker was stamped `feedc0d` and whose tree answered `deadf00`, so it parked `001-alpha` with check `dispatch` and started no child, **When** its history is replayed under `_WorkerRevisionInterceptor("deadf00")`, a stamp that now equals the recorded tree revision, **Then** the replay completes with no replay failure: the recorded stamp decides, not the replaying worker's.
3. **Given** a roadmap run recorded without the new patch marker, which dispatched a child under stamp `feedc0d`, **When** the changed code replays it under `feedc0d`, **Then** it replays cleanly. **And** under `b0b0b0b` it fails with TMPRL1100 at the child start, as every pre-fix history does today. The changed code takes today's path on a history without the marker.
4. **Given** the four existing 156 scenarios (an aligned worker dispatches; a skewed worker parks naming both revisions and the restart remedy; after a restart clears the skew, the park is spent through the unpark signal and the spec dispatches; an unknown worker parks with the unknown wording), **When** they run against the changed code, **Then** they pass unedited.
5. **Given** a roadmap run whose stamp recording raises, **When** the dispatch reaches the skew check, **Then** the spec is parked with check `dispatch` and the failure verbatim, no child starts, and the next dispatchable spec still dispatches.

### User Story 2 - Roadmap status answers when the last run will not replay (Priority: P1)

As an Operator, when `ergane roadmap status` cannot read the run it located
because the run refuses the query, I get the schedule's disposition and that
run's close status instead of a traceback, and an open run is named as the
thing to terminate.

**Independent Test**: Drive `ergane roadmap status` against a faked Temporal
client whose located run raises `WorkflowQueryFailedError` from its query and
describes itself as closed or as running, with and without `--json`.

**Acceptance Scenarios**:

1. **Given** a schedule-owned roadmap whose newest run is closed with status FAILED and whose query raises `WorkflowQueryFailedError("[TMPRL1100] Nondeterminism error: ...")`, **When** the Operator runs `ergane roadmap status <root>`, **Then** stdout carries the schedule line and the run line that a healthy answer prints, then the run's close status `FAILED` and the refusal's first line. Nothing on stdout or stderr reads `Traceback` or `unexpected error`, and the command exits 0.
2. **Given** the same refusal from a run that describes itself as RUNNING, **When** the Operator runs `ergane roadmap status <root>`, **Then** the command exits `EXIT_TRANSPORT` with one stderr line. The line names the run, says its history does not replay on this worker, and tells the Operator to terminate it and let the schedule start a fresh one.
3. **Given** the closed run of scenario 1, **When** the Operator runs `ergane roadmap status <root> --json`, **Then** stdout is empty, stderr carries one line naming the run, its close status and the refusal, and the command exits `EXIT_TRANSPORT`.
4. **Given** a refused query whose follow-up describe also fails, **When** the Operator runs `ergane roadmap status <root>`, **Then** the answer still degrades as in scenario 1 with the close status reported as `unknown`, and nothing reads `Traceback`.
5. **Given** a healthy run, and a run whose query fails with the wedged-task `RPCError`, **When** the Operator runs `ergane roadmap status <root>` with and without `--json`, **Then** the output and exit codes are byte-identical to today's.

## Functional Requirements

- **FR-001**: At each dispatch skew check, the roadmap MUST compare the tree revision against a worker revision recorded in the run's history. The recorded value MUST be the stamp of the worker executing that workflow task at the time of the check. A replay on any build MUST compare the recorded value.
- **FR-002**: The recording MUST be gated by a `workflow.patched` marker. A history without the marker MUST take today's path unchanged, comparing the in-memory stamp, so a pre-fix history replays on any build exactly as well as it does today.
- **FR-003**: On first execution, 156's behaviour MUST NOT change. An aligned stamp dispatches. A skewed stamp parks naming both revisions and the restart remedy. A `None` stamp parks with the unknown wording, and a `None` tree revision composes nothing. Continue-as-new carries no stamp, and the interceptor's `None` guard is unchanged. A recording that raises MUST park the spec with check `dispatch` and the failure verbatim, exactly as a failed tree read does.
- **FR-004**: The recording MUST be done by an activity registered at worker boot in `ACTIVITIES`, whose result is exactly the stamp the workflow passed it. It MUST NOT read git, a clock, the environment or the worker's boot globals.
- **FR-005**: `EpicWorkflow`, its `epic_status` answer, its observability bundle and the CLI's worker-skew refusal MUST NOT change.
- **FR-006**: When the run `ergane roadmap status` located is closed and its `roadmap_status` query raises one of `QUERY_REFUSED`, the human output MUST be the disposition lines, the run's close status, and the refusal's first line, with exit 0. A describe that fails MUST report the close status as `unknown`.
- **FR-007**: When the located run is open and its query raises one of `QUERY_REFUSED`, the command MUST exit `EXIT_TRANSPORT` with one stderr line naming the run, saying its history does not replay on this worker, and naming the terminate remedy.
- **FR-008**: With `--json`, a refused query MUST leave stdout empty and exit `EXIT_TRANSPORT` with the one-line refusal on stderr, naming the close status. The output of a healthy query and of the wedged-task `RPCError`, with and without `--json`, MUST NOT change.

## Out of scope

- **Pre-fix histories.** A history recorded before this lands stays
  non-replayable on any other build once it has started a child. US2 is how
  `roadmap status` survives them. Each one ages out under the namespace's
  72-hour retention, or ends with the run.
- **The epic's complete-input authority check** (`EpicWorkflow.run`, the
  `request.worker_revision != grant.worker_revision` arm). It reads the same
  in-memory stamp, but cannot pass on a real worker today. A grant's
  `worker_revision` must be 40 hex digits, and the boot stamp is `git rev-parse
  --short`, so no grant matches. No test drives it through a worker. Whoever
  makes that path reachable records the stamp the way US1 does.
- **The epic's query answer.** It keeps the in-memory stamp on purpose:
  `_worker_advertisement` reads an open epic's answer as the revision of the
  worker serving it now.
- **`ergane status`.** It already degrades a refused roadmap reading.
- **Redeploying the worker.** The Operator does that between epics, and not
  while plate-solver's epic-012 is open (C8).

## Work Graph

```yaml
US1:
  depends_on: []
  concurrent_with: [US2]
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
US2:
  depends_on: []
  concurrent_with: [US1]
  implements: [FR-006, FR-007, FR-008]
```
