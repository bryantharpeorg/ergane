# Implementation Plan: Batch records and quiet observation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 162-US1 | An approved batch has exact durable scope |
| US2 | 162-US2 | Continuation effects have one durable intent and outcome |
| US3 | 162-US5 | Unchanged waiting stays quiet |

Required landed packages:

- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).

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
| US1 | 195 runtime binding/receipt contract; current pure roadmap grammar and spec fingerprint vocabulary | new factory/supervision/batch_models.py and batch_store.py |
| US2 | factory/attestation/journal.py connect/connect_readonly/journal_path and append-only launch pattern | new factory/supervision/action_journal.py and actions.py; additive tables in existing attestation journal |
| US3 | factory/cli/status.py collect_floor and read-only status types; factory/escalation/client.py open_escalations; current terminal-bundle limits | new factory/supervision/watch.py and watch_activities.py; additive watch cursor/journal persistence |

## US1: batch policy, retained history and read boundaries

Define immutable versioned request/projection types: target installation/host,
canonical project identity, batch id, mandate generation, membership revision,
approved per-spec judgeable fingerprints, optional UTC deadline, actor/request id
and declared notification policy. Keep membership revision separate from mandate
revocation so unrelated additions do not invalidate active work.

The authoritative state is in the host workflow; batch_store retains projections,
accepted amendments and outcomes for history/readback. Follow existing resolved
runtime and override provenance from 195; do not invent another cwd-based store.
Read paths use non-creating read-only opens and return unavailable for absent or
older tables. Write initialization is explicit and additive.

Bound decoded requests to 64 KiB and 256 spec selections per batch; reject
unsupported versions, duplicate spec identities, path traversal and oversized
inputs with explicit errors rather than truncate approval. History is paginated
at 100 records with a stable cursor and bounded evidence references. No retention
or deletion of required audit evidence is added.

Approved content binding uses current parsed judgeable story/requirement/workgraph
fingerprints and plan/task scope identity; record precise content provenance.
A material unapproved change prevents its new dispatch. Pure display whitespace
or timestamp changes alone must not manufacture an approval interruption.
Unprovable comparison is a named gap; do not silently dispatch changed scope.

## US2: one effect journal, no generic shell runner

Keep effect-envelope types self-contained in this story; do not import US1's new
batch models before they land. Exact identity fields use this existing standalone
action contract. 162-US3 joins the two modules at the actual authority boundary.

Extend the existing attestation journal with additive operator_intents and
operator_outcomes tables. Scope unique ids by target/host/batch, mandate generation,
consumer/work generation and stable request id. Store redacted typed parameters
or evidence references; never tokens, raw prompts or executable arbitrary strings.
Allow at most 64 KiB per redacted record. Immutable conflicts refuse.

Proposed states: recorded, authorized, started, completed, failed, outcome_unknown,
with explicit confirmed_not_started distinct from a timeout. One action registry
maps closed kinds to precondition, execution, reconcile and evidence adapters.
Unknown kinds refuse. This story tests a fake action through the real registry
mechanism; it does not enable recovery, builder grants or decision replies.
196 owns registering those actual remedies after its contract is implemented.

Permit only an effect bound to a current owner authorization; persist intent
before issuing it. In-doubt state prevents another physical execution until the
owning system proves the result/fence. Workflow history is authoritative even
if projection recording fails; repair projection from durable identities without
inventing another permission. A completed effect with a missing receipt stays
observable as a reporting gap, not a reason to repeat it.

## US3: bounded quiet watch, interpretation and notifications

Use incremental versioned observation envelopes containing source/cursor, target,
role/work identity, allowlisted state, evidence references and available/gap
status. Fingerprint semantic state excluding clocks, heartbeat timestamps and
delivery attempts. Separate process liveness from useful progress; 193 supplies
the latter's actual classification.

Initial reconciliation cadence: 30 seconds, one owner. Common optional supervision
configuration supplies reconciliation_interval_s (integer 5–300, default 30).
193 later adds uncertainty_alert_after_s to this same parser, not another client
configuration. Bound a tick to 256 observation envelopes/256 KiB total with cursor
continuation and at most 5 seconds per external read. Overflow becomes a cursor
gap plus continuation; never success or an unbounded same-tick scan.

Do not call collect_floor repeatedly as an unbounded full-transcript reader.
Reuse its typed query/read-only primitives; supply explicit bounded target/work
selection and paginate workflow listings. Read a full corpus only at its existing
scheduler boundary when necessary. The old final WorkflowBundleEvent is not a
live event journal. 124's future wakeups reduce latency but are neither authority
nor the only recovery mechanism.

Unchanged observations update compact current cursor/health state without
appending one full status snapshot per tick. Meaningful transitions append a
stable redacted event. Persist delivery intent before notification. Distinguish
one logical notification from uncertain physical Telegram delivery: no claim of
exactly-once HTTP delivery without provider support. Reconcile known outcomes;
bound retries and display delivery unknown when acknowledgement cannot be proved.

This core emits factual notifications via the existing notifier and a typed
interpretation-request event. It does not add a model call in orchestration.
192 supplies owned delegation,197 qualifies its operator subscription, and
213-US1/162-US7 implement/register bounded interpretation at an activity boundary;
no interpreter means factual monitoring continues with capability unavailable.
Its output is evidence/proposal, not scheduling, retry or escalation authority.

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

Estimated implementation plus compact proof (not measurements): US1 20–30 KiB;
US2 25–35; US3 25–40; 162-US3 35–50; 162-US6 40–55; 162-US4 35–50; 162-US7 25–40; 203-US1 25–40;
203-US2 35–50; 162-US10 35–50. Compare against the resolved diff bound and split before dispatch if
a story cannot include meaningful proof. 162-US3/162-US6 and web security are the major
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
