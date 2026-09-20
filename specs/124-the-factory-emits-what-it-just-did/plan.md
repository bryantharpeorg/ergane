# Implementation Plan: Workflow events and isolated webhooks

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US4 | 124-US4 | Actual factory transitions reach the live journal before completion |
| US3 | 124-US3 | A declared webhook receives events without controlling the attempt |

Required landed packages:

- [162: Host ownership and batch lifecycle](../162-away-mode-has-one-owner-and-an-explicit-policy/spec.md).
- [204: Event journal and native capture](../204-bounded-native-events-have-one-journal/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Design and ownership

Keep observations separate from authoritative workflow state. Add a bounded
source journal, two runner metadata producers, a workflow producer and a
separate webhook delivery queue. No local event-command extension is shipped
(D42). Use existing Python, SQLite, httpx, Temporal and declared Linux sandbox;
no new package or service.162's host owner lands first and remains the one
supervisor; this spec does not schedule stories or decide recovery.

| Story | Checked reuse | Owned writes |
| --- | --- | --- |
| US4 | `EpicWorkflow._observe`, `_finalize_observability` in `factory/workgraph/workflow.py`; `finalize_observability_bundle` in `factory/activities/observability_activities.py`; `BundleEvent` / `write_bundle` in `factory/observability/bundle.py`; worker registration | New `factory/activities/event_activities.py`, `factory/events/workflow_capture.py`; workflow producer/payloads and `factory/worker.py`;162 `factory/supervision/watch.py` event wake hint/cursor integration |
| US3 | Existing outbound/redaction doctrine in `factory/notify/webhook.py`;162 host workflow; 204-US1 journal/policy | New `factory/events/webhook.py`, `delivery.py`; event activities/worker registration after US4;162 `factory/supervision/host_workflow.py` bounded delivery wakeups; events noun/status/docs after 204-US1 |

## US4: deterministic live workflow capture

Current `_observe` exits when retrospective observability is off. Separate the
live policy test from that legacy flag. Retain all existing category/action
spellings in research and existing bundle schema. New allowlisted state events
cover launch refusal, explicit cancellation, salvage result and terminal errors
where current observation calls omit them. Later194/196 integrate their new
pending/held transitions rather than this story inventing those states early.

The new workflow-local producer increments a deterministic source sequence and
enqueues sanitized structural metadata synchronously. It performs no file,
network, environment or wall-clock I/O. Use recorded workflow time and immutable
dispatch/runtime identity. A bounded asynchronous workflow flush task batches
up to64 events or a five-second timer, whichever comes first, calling a journal
activity with a2-second start-to-close timeout and one transport attempt.
A new flush task is never started while the previous flush remains in flight.

Bound workflow pending metadata at256KiB; coalesce dropped source ranges into
a fixed-size gap marker. Keep pending batches until confirmed or marked capture
uncertain; redelivery uses the same ids. On storage outage retain compact source
health/gap state in workflow query/status so a failed DB cannot also hide its own
failure. At terminal/cancel/error finalization await at most one bounded flush,
then preserve uncertainty and terminate normally. Background tasks are owned/
drained/cancelled and cannot leak into a closed workflow. No external webhook
latency is awaited by the epic.

New workflow commands require explicit versioned history routing using the
repository's deployed-worker compatibility mechanism. Exercise old histories
and all live/export on/off combinations. Compare events against launch,
verification, decision and landing facts from actual callers, including a
refused launch that never started a process. A queued activity is not a physical
agent start.

162 consumes event cursors as wake hints: it still reconciles authoritative state
and maintains its own action fence. A gap forces a bounded source-state read;
it does not spawn a model turn, grant an action or fabricate intermediate events.
Unchanged reads stay quiet. Shared worker registers the new journal activity on
the appropriate host queue, with bounded heartbeat/timeouts as applicable.

## US3: outbound isolation and delivery semantics

A listener declaration has stable id, endpoint **environment-variable name**,
explicit event filters and enabled flag. No credential URL in a committed
manifest. Resolve the endpoint only in its host delivery activity; validate
http/https (TLS verification forhttps), no redirects, no URL user-info logging,
and explicit registered destination only. Existing notify redaction helpers
protect endpoint secrets; the event adapter remains separate from notification
rendering/decision replies. No listener response is parsed as factory input.

Freeze listener revision and event id in each outbox intent. Endpoint secret
rotation is resolved at send time under the same declared variable; a different
registration revision retires old pending intents with visible cancellation.
New registrations start at current cursor by default, with explicit bounded
historical replay through a separate `events replay --listener ... --after ...`
action that rejects stale/unavailable ranges. The read/status commands never
replay implicitly. Replay is delivery only, not replay of a factory action.

Send one event perPOST with `Idempotency-Key` equal to event id; include listener
id/revision separately. Receivers must deduplicate before effects.2xx acknowledges
delivery; other status/transport failure is a receipt with a redacted reason.
Discard response body after at most4KiB; no commands or verdict ingestion.

Delivery is an activity on a dedicated host-qualified events queue, polled by
the existing worker process with maximum4 concurrent deliveries,1 per listener.
No new external daemon or second scheduler.162's host workflow schedules bounded
delivery drains from durable cursor/outbox state; idle source does no model work.
Set5-second total request timeout including connection/read, maximum3 physical
attempts at 0/5/30-second delays, with retry owner only in the durable delivery
state and Temporal activity retry disabled. Retry-After is honored only within
a60-second delivery window; otherwise defer to a visible exhausted outcome.
Lost acknowledgement means unknown/retryable, not delivered=false certainty.

Outbox cap1000 pending events per listener and10000 per runtime. Overflow or
retention loss records skipped cursor intervals and failure counts, then allows
future events to proceed; it cannot grow disk/memory unbounded or block other
listeners. Exhaustion preserves a failure receipt and continues with later events.
No infinite head-of-line retry. Status names delivery lag, last receipt,
unknown acknowledgement, skipped ranges and source health separately.
Operator-requested replay creates new delivery generation but same logical event
id; it cannot promise the remote receiver forgot previous delivery.

Register the events poller with the same lifecycle/failure propagation as162's
existing worker pollers. Bound HTTP work and cancel/reconcile in-flight deliveries
on shutdown; do not kill unrelated agents. Verify actual heartbeat/attempt
completion while fake endpoints block, flood or fail. Compare outcomes and
measured finite overhead, not impossible byte-identical histories or zero time.

## Preserved checks: Traps, verification and compatibility

- **Activities redeliver**: stable logical ids and durable deduplication, not the
  false claim that moving I/O into an activity makes it exactly once.
- **Terminal export is not live capture**: integration must observe before
  termination and compare against independent status/verification facts.
- **Healthy queue hides a missing producer**: expose capture coverage separately
  from journal/delivery success; report outages even when the journal is broken.
- **Observation wedges heartbeat**: bounded separate observer task and delivery
  queue; one process owner, bounded shutdown and real failure-injection proof.
- **Native item id masquerades as a kill handle**: preserve capability boundary.
- **Raw hidden text sneaks into metadata**: schema allowlist, no raw hashes,
  bounded redacted parse errors, source-id collision negative controls.
- **Hook becomes a second agent**: no model-facing return payload, no arbitrary
  command registry or inherited personal hooks.
- **Retained event mistaken for durable recovery evidence**: consumers copy
  decision-relevant facts before pruning; missing facts remain unavailable.

Per-story development checks run the unique124 test module and affected existing
adapter, workflow, bundle, config or CLI suites. Test first and finish full
declared handoff gates plus independent verification. Keep compact command output,
candidate and fixture identities in each story's artifacts; no production
endpoint/model call is needed for deterministic tests. Actual supported-client
proof is later authorized qualification, not invented from CLI help.

Estimated implementation+tests/evidence: 204-US1 35–50KiB, 204-US2 30–45KiB,
US4 35–50KiB, 204-US3 35–50KiB, US3 35–50KiB. Recheck the real diff bound before
dispatch. Split collector/provider integration if actual proof cannot fit;
never drop containment/negative controls to satisfy size.

Deploy parser/types, journal, producers and worker activity registrations before
opting new executions into events. Do not edit the active manifest as self-
activation. Old histories follow their recorded version; rollback disables new
capture/delivery, retains receipts and serves existing new-policy histories
with compatible worker code. Source capture disablement cannot cancel approved
factory work. No old store mutation on read and no promotion/publication action.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
