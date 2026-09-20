# Implementation Plan: CLI and LAN batch controls

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 162-US8 | CLI controls and packaged skills use the same batch owner |
| US2 | 162-US9 | The ordinary LAN page uses the CLI's guarded controls |

Required landed packages:

- [162: Host ownership and batch lifecycle](../162-away-mode-has-one-owner-and-an-explicit-policy/spec.md).
- [198: Coherent refinement and testing](../198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md).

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
| US1 | auto-discovered CLI Noun interface; .agents/skills/away-mode; factory/cli/skills.py inventory; pyproject wheel/sdist mappings | new factory/cli/nouns/batch.py and common service/CLI docs; canonical skill and package checks |
| US2 | CallbackBridge guarded settlement; escalation workflow reads; US1 shared service | new factory/operator_web/server.py and bundled static assets; serve verb and scoped interface docs |

## US1: CLI and skill delivery

Introduce ergane batch start/status/list/amend/stop/resume using the shared typed client.
All mutations require explicit batch/target and request identity; amend uses
expected membership revision. start takes the named spec list, target/host and
optional deadline; defaults do not discover and approve every ready spec.

Commands return accepted request identity followed by available current outcome,
not a fake synchronous completion of long cleanup. Text and JSON must distinguish
live facts, last-known facts and unavailable transport. History pagination works
without a running operator agent. A stopped batch never resumes from an inspect command.

Rewrite .agents/skills/away-mode to describe host-owned approved batches and remove
ScheduleWakeup/TaskStop assumptions and the mandatory deadline. Preserve canonical
packaging/Claude compatibility as 198 establishes. Capability messages concern
the installed host/client interface, not a claim that fixture rendering proved a
real scheduled task. Installing a skill does not start a batch.

## US2: packaged LAN control surface

Use Python's standard-library HTTP server/TLS facilities for a small explicitly
bounded local control surface; no new web framework/dependency is approved here.
Keep handler code separate from authority: invoke the same typed service as CLI.
Serve only an allowlisted bundled HTML/CSS/JS asset set via package resources;
no filesystem browser, shell, arbitrary proxy or custom terminal.

Default bind is loopback. Explicit LAN binding requires configured TLS with a
usable certificate/key or a declared trusted TLS reverse-proxy arrangement; no
automatic public exposure, certificate provisioning or firewall edits. Use the
standard existing host identity, bind/Host allowlist and a locally provisioned
operator credential. Bootstrap via a short-lived single-use secret shown through
the local CLI, never a query URL or a logged request field. Bind the resulting
session to the authenticated operator, with HttpOnly/SameSite cookies, Secure
over TLS, CSRF protection and same-origin mutation checks. No wildcard CORS.
A supplied request-body actor id is not authentication.

Only GET reads; POST mutations carry expected generation/revision and idempotency
key. The service rechecks current authority even if the button is enabled on a
stale page. Display accepted versus completed status and exact unresolved effects.
Read decision state from its owning workflow, not stale pending database rows.
Keep the existing guarded decision service; 196 adds its policy-specific reply
adapter later. Do not create another permission or decision database.

Bound concurrency to eight connections, each request body to 64 KiB and socket
operations to ten seconds; paginate history and bound rendered evidence. Escape
all untrusted output, apply a restrictive CSP, no remote scripts/assets or secret
browser storage. Stream only bounded state deltas or use bounded polling; browser
closure has no effect on the host owner. LAN limitations must be explicit in
operator setup docs; tests must use a real disposable listener, not only handler
helpers.

Expose ergane batch serve through the shared CLI, with packaged assets verified
in both wheel and rebuilt sdist. Deployment/service enablement is separate; no
live listener is started by a library import or status command. Core acceptance
requires functional usable phone/desktop widths, not a design exploration.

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
202-US2 25–35; 202-US3 25–40; 162-US3 35–50; 162-US6 40–55; 162-US4 35–50; 162-US7 25–40; US1 25–40;
US2 35–50; 162-US10 35–50. Compare against the resolved diff bound and split before dispatch if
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
