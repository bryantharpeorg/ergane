# Implementation Plan: Host ownership and batch lifecycle

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US3 | 162-US3 | One host owner survives client closure and worker restart |
| US6 | 162-US6 | Temporal admits only approved batch work |
| US4 | 162-US4 | Explicit stop preserves work and reports incomplete stopping |
| US7 | 162-US7 | A deadline drains admitted stories without admitting more |
| US10 | 162-US10 | Fresh approval resumes the same batch's preserved remainder |

Required landed packages:

- [195: Actual builder and scorer readiness](../195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md).
- [202: Batch records and quiet observation](../202-batch-records-and-quiet-observation-have-durable-identity/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Architecture and authority

Use Temporal for the durable host owner as well as existing scheduling. Introduce
HostSupervisorWorkflow, with a unique host/namespace identity and explicit
versioned input. It retains batch mandates, owner generation, outstanding
admission/effect requests, observations and stop/drain state. It does not derive
story order or independently select ready specs: RoadmapWorkflow and
EpicWorkflow keep those decisions. Clients attach through a shared typed service.

The existing worker serves this new workflow; no new daemon, external service,
dependency or client wakeup API is needed. Register a host-qualified queue
alongside the existing legacy queue, using the same deployed build, full activity
registration, boot identity and cancellation constraints. New managed roadmaps,
epics and host-bound activities route to that exact queue. Preserve default
legacy queue behavior and worker registration tests. A host identity is durable
installation identity, not a hostname inferred from a client or mutable cwd.

195 owns actual runtime/host receipts. Refuse a wrong-host activity or incompatible
worker before effects. A copied installation identity must not create two active
hosts: the existing physical host identity and registered owner generation must
agree; unknown identity is a visible refusal. No fallback to a general queue.

The host workflow is the authority boundary. The database is a retained history
and effect journal, never an alternate scheduler or authority source. A database
row, native CLI conversation or stale GUI cannot mint a mandate.

## Source and architecture: Admission protocol shared by all consumers

Roadmap proposes an eligible epic; EpicWorkflow proposes a ready story only when
its actual execution slot and prerequisites permit starting. Before the proposed
start, request authorization from the exact host owner with a stable request id,
target/batch generation, spec revision, epic/run and node identity. Use a typed
request/response signal protocol with durable correlation; do not invent a
synchronous cross-workflow Update API. HTTP/CLI clients may use the SDK's supported
client update API to the owner, with deterministic validation.

The owner serializes grants with amendments, stop and deadline:
- A grant recorded before an explicit stop belongs to the set that must be
  stopped/reconciled. A later proposal refuses.
- A story grant before deadline belongs to the drain set. A grant after expiry
  refuses, including downstream nodes inside an existing epic.
- An epic grant marks the spec started for D31 even before its first agent.
- Lost grant responses repeat the same request id. The owner returns its recorded
  disposition/current revocation rather than admitting another execution.
- Consumed, rejected, cancelled and uncertain grants are distinct. Bound pending
  requests and reconcile unanswered requests; never manufacture success on timeout.

Normal readiness and capacity are checked by their real scheduler before asking;
the owner is a scope/authority gate, not another scheduler. Direct explicit build
requests for specs already owned by a batch must use that authority or refuse
the ownership conflict; they cannot bypass the managed spec's guards. Unrelated
explicit standalone work retains its own existing authorization.

One managed roadmap per project can serve disjoint batches on that host, carrying
the responsible batch/mandate on each selected spec. Overlapping ownership of one
spec refuses; different batches do not cancel or consume each other's authority.
An existing unscoped legacy roadmap is a visible adoption conflict. Do not
silently kill it, seize its children or flip its schedule. Before activation all
workers able to dispatch into the managed project need the compatible admission
checks; preserve old histories under their prior policy.

## Source and architecture: Checked source and allocation

| Story | Existing source checked | New/modified ownership |
| --- | --- | --- |
| US3 | factory/worker.py build_worker/WORKFLOWS/ACTIVITIES/main, boot interceptor and deployment registration | new factory/supervision/host_workflow.py and client.py; actual worker registration/host queue extension |
| US6 | RoadmapInput/RoadmapCarryOver/_run_inner/_dispatch, EpicWorkflow.run/_run_node; actual build and roadmap dispatch callers | those exact workflow/model/dispatch files plus new factory/supervision/admission.py |
| US4 | EpicWorkflow.kill_epic/_kill_landings/_kill_remaining and per-node drain; worktree salvage; normal queue interface | versioned stop protocol in host_workflow/admission and actual interpreter/merge activity outcomes |
| US7 | Roadmap's wait/continue-as-new and EpicWorkflow admission; actual packet finalizers | deadline/drain handling in the same owner/interpreter files; completion projection |
| US10 | Actual closed EpicStatus/history, retained worktree/snapshot references and ordinary ladder admission | new factory/supervision/continuation.py plus host/interpreter versioned resume handling |

## US3: host workflow, queue and restart

Use a deterministic host workflow id derived from the declared installation id
within its Temporal namespace, with conflict/reuse policy that returns the
existing active owner rather than replaces it. Inputs and signals use defaulted
versioned dataclasses. All clock/timer and state transitions are deterministic;
host reads, journals and notification live in activities.

Add host-qualified worker construction alongside build_worker; preserve existing
full registration, boot-stamped revision, deployment registration and heartbeat
cadence. Register all workflows/activities needed by host-queued roadmaps and
epics. main must supervise both pollers and propagate shutdown/error rather than
leave one silently dead. Queue selection is part of a dispatch's pinned host
binding, and _dispatch must stop hard-coding the legacy queue for new managed
children. No background worker is actually launched during implementation tests.

Bound history through continue-as-new at safe quiescence for outstanding
admission/effect handshakes; preserve active child ids and all relevant pending
state. Unlike an assumption that clients can resubmit, crash tests must cover
every request/response boundary. Paginated batch/effect references can live in the
journal, but authority needed for decisions must be recoverable exactly and
verified, never reconstructed from an untrusted status projection.

Do not cancel unrelated workflows when the owner restarts. Unknown external
effect state is retained until reconciled. A client detach is observational;
only an explicit batch stop changes the mandate.

## US6: integrate actual scheduling and amendments

Add optional batch authority to RoadmapInput, carry-over and EpicInput, and the
typed request/reply handlers described above. Carry new fields through both
factory/cli/nouns/build.py and factory/activities/roadmap_activities.py paths,
preserving 195 readiness checks and 198 refinement checks. New absence means
legacy behavior only for historical/unmanaged work; a managed batch cannot drop
its authority fields to escape the guard.

Filter the actual roadmap dispatchable set by selected spec ownership after
normal readiness computation. Keep full dependency evidence visible; selection
is not a mutation of frontmatter. The roadmap still computes order/capacity.
Revalidate authority after awaited preflight work and before child admission.

Fix wait predicates to wake for accepted membership/authority changes while a
child is still running. Current _run_inner waits only for a child to finish in
that branch: merely adding a signal field would leave stop/amendment wedged.
Carry state through quiescent continue-as-new. Direct spec promotion/unpark does
not imply membership approval or batch resume.

D31 amendment validation and spec admission arbitrate at the same owner boundary.
Removing an unstarted prerequisite may block its selected dependents, which stay
visible; do not silently remove or add more specs. New scope must satisfy normal
readiness checks. Disjoint batches may share the single managed roadmap; a spec
belongs to at most one active batch. No automatic legacy-roadmap adoption.

## US4: safe explicit stop through real callers

Apply the batch contract, not a broad host kill. Record revocation first, then
notify each owning interpreter/consumer. Distinguish request accepted, stopping,
confirmed stopped and completed effects which won the race. Standard process
cancellation must still drain per-node teardown and salvage before cleanup.
The current interpreter deliberately waits for its lifecycle tasks rather than
task.cancel bypassing their finally blocks; preserve that property.

Current _kill_landings swallows a disable_auto_merge ActivityError and writes
LandingState.KILLED anyway. New-policy batch stopping must retain a typed queue
withdrawal result and reconciliation-needed state instead. Keep legacy replay
unchanged. Requery the actual PR/queue identity after ambiguous failure; a
completed merge is an observed fact and is not reverted.

No polling stop receipt can turn process absence, timeout or lost queue response
into a successful fence without the existing owning evidence. Preserve partial
salvage failure and prevent sweeping the only copy. Test untracked files and
multiple in-flight nodes. 194/196 later register their typed cancellation and
retained-candidate hooks against this boundary; this story's fake consumers test
the core protocol without claiming those integrations exist.

## US7: deadline, drain and completion

Use workflow time and original declared deadline, not a new duration on restart.
Only story admissions recorded before expiry enter the drain set. The owner
closes new admissions and broadcasts the typed drain state; actual scheduler
guards still prevent a late dependent start. An already-running epic is not a
blanket grant for all its remaining nodes.

Drain preserves normal ladder and existing hold/reply requirements. It supplies
neither another coding grant nor an answer to a paused review. Explicit stop
during drain invokes US4. Deadline edits or resumption require explicit current
authority; a member amendment cannot extend time.

Normal completion requires actual approved scope landed plus required attestation
packets, using existing finalize_attempt_packet/finalize_epic_packet evidence
and spec rollup. An empty running set can also mean waiting, stopped or expired
with remainder. Packet failure preserves completed code with an attestation gap;
reconcile/finalize evidence through its existing idempotent service, never rebuild
or claim promotion. No push to main, release publication or deployment is added.

## US10: resume the retained remainder under fresh authority

D40 keeps the batch identity. An explicit resume request names the expected
membership/outcome revision, current remaining scope and optional new deadline;
an old expired deadline cannot silently be extended by reconnect. The owner
records a new mandate generation with lineage to the stopped/expired one.
Completed landings remain completed and old stop outcomes remain in history.

Use a typed continuation plan in factory/supervision/continuation.py. Resolve
the exact retained work/candidate, old epic/run/node, approved story fingerprint,
frozen route/base, ledger history and effect fences through existing read APIs.
Use current dependency/preflight checks before admission. A closed killed epic
cannot be un-killed: create a new explicitly linked continuation only after its
preserved state has been verified. Retain spent ladder/recovery/extra-grant state
for unchanged approved work; a different run id is not new work.

Continue from preserved work through the normal implementation or pending-review
consumer, not a blank rebuild solely because a batch was stopped. A missing or
incompatible snapshot/base is a visible unresolved condition; preserve it and
use the normal scoped repair/decision path rather than silently dropping it.
196's cause/grant consumers and 194's candidate lifecycle supply their own
versioned continuation data later. Fake consumers prove this core's transport
and denial boundaries without claiming those features implemented here.

Rebind existing unanswered holds to current authority without implicitly
answering them. Batch resume may include an explicitly selected current offered
decision action, but the generic resume operation alone is not that answer.
Reject stale replies from the previous mandate. Recheck evidence freshness and
in-doubt effects before each real continuation; duplicate or raced resume/stop
requests yield one ordered transition. Test through actual host/interpreter
callers with temporary useful work, not only a state enum.

## Preserved checks: Test disposition and traps

1. **A client timer is not a durable owner.** New host continuation cannot rely on
   Codex desktop or Claude keeping a window open; preserve old fixture claims as
   historical behavior only.
2. **Two queues can halve registration silently.** Construct actual workers with
   the production workflow/activity sets and prove host routing and error shutdown.
3. **A completed child is not the only wake event.** Exercise stop/amendment while
   the roadmap is awaiting another child's completion.
4. **Owner permission is not scheduler selection.** Keep readiness, dependency and
   capacity logic in actual existing schedulers.
5. **A database record is not workflow authority.** Unknown persistence or network
   outcomes never authorize a duplicate action.
6. **Stop acceptance is not a process fence.** Include partial salvage, uncertain
   scorer and queue withdrawal outcomes.
7. **Deadline is not stop.** Test new downstream nodes inside existing epics and
   operator holds on already-admitted nodes.
8. **Membership is not mandate identity.** Do not reset counts/clocks or invalidate
   unrelated running work when an unstarted spec is added.
9. **Quiet heartbeats still grow history.** Compact current cursors and paginate;
   no full status append or model turn per tick.
10. **Terminal observability bundles are not a live bus.** Preserve a bounded
    reconciliation path when future 124 wakeups are dropped or unsupported.
11. **A paid probe is still a paid fallback.** No model call for health detection.
12. **The browser is untrusted input.** Current authority, actor and generation
    are checked by the shared service, not button state.
13. **Missing packages masquerade as working source.** Rebuild sdist/wheel and
    invoke actual installed command/static assets outside the checkout.
14. **Deferred161 is not a landed dependency.** Use current worker/190 continuation
    and 195 readiness contracts, then 199's actual release qualification.
15. **Future consumers can create dependency cycles.** This core exports typed
    authority/journal seams; 192/193/196/197 own their later implementations.

Existing tests/test_roadmap_scheduler.py, test_roadmap_durability.py,
test_roadmap_readiness.py and test_roadmap_child_result.py retain legacy semantics.
Add separate versioned new-policy cases; do not blanket-replace old assertions.
Preserve tests/test_worker.py and actual interpreter kill/salvage/landing tests.
The old unimplemented 162 tests were planned tasks, not proof that a feature
already exists. New scenario tests are named per story.

## Preserved checks: Size, validation and rollout

Estimated implementation plus compact proof (not measurements): 202-US1 20–30 KiB;
202-US2 25–35; 202-US3 25–40; US3 35–50; US6 40–55; US4 35–50; US7 25–40; 203-US1 25–40;
203-US2 35–50; US10 35–50. Compare against the resolved diff bound and split before dispatch if
a story cannot include meaningful proof. US3/US6 and web security are the major
integration risks, not reasons to omit tests.

Run focused real-caller tests during implementation, all declared handoff gates,
independent verification and merge-group checks. Retain compact exact commands,
source revision, clock/effect counts and negative controls per story. No external
provider/Telegram, production Temporal, live store or service change during tests.

195 parser/worker support lands first. Deploy additive types/readers and compatible
worker registration before new managed admission; drain incompatible workers.
Activate observation mode and verify quiet waits before enabling registered
effects from 196. Rollback closes new admissions and keeps new-policy workflows
on compatible workers until reconciled; never replay them under old kill/expiry
semantics or abandon pending decisions. 199 proves the integrated release.

Review cross-epic shared writes in worker.py, roadmap/workgraph workflows, config,
CLI and packaging. Consumers must reuse this core, not bring a competing owner.
The source validation, task graph and semantic/sizing review are recorded in
the release integration review. Recheck changed prerequisite sources at dispatch. This plan neither changes the constitution nor grants live action.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
