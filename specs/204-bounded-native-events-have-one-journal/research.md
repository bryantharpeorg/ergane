> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Live event refinement — source coverage and delivery limits

Checked 2026-09-20 against
`7cfa628139718fe79b13624b1f157d01c166c994`. The original124 brief predates current
observability and both-runner evidence. This research supersedes its assertions
about what exists, without pretending the unresolved delivery contract is ready.

## Existing factory events are retrospective

`factory/workgraph/workflow.py` — `EpicWorkflow._observe` appends a `BundleEvent`
to workflow-local state when observability is enabled. `_finalize_observability`
hands the accumulated bundle to `finalize_observability_bundle` in
`factory/activities/observability_activities.py` after the epic becomes terminal.
`factory/observability/bundle.py` — `write_bundle` writes the retrospective export
through a rename. There is no live durable consumer cursor at these seams.

An AST inspection found40 calls to `_observe`, covering these existing names:

| Category | Actions already present |
| --- | --- |
| agent | started, ended |
| dag | blocked, ready |
| epic | started, finished |
| escalation | started, ended |
| gate | started, ended |
| judge | started, ended |
| ladder | attempt_routed |
| landing | merged, pr_opened, queue_entered, queue_exited |
| scheduler | dispatched, started, ended |
| verification | started, ended |

These are checked call sites, not a proof of exhaustive state coverage. The final
trio must compare events with the actual lifecycle and verification records,
including early launch refusal, cancellation, unavailable review, salvage, final
landing, decision settlement and exceptional terminal paths. Do not rename these
events gratuitously or call an attempted start proof that a producer ran.

`BundleEvent.sequence` is local to that workflow buffer; it is not a global
cursor. `BundleInput` carries target/epic/run identity, which must accompany a
live event if it leaves the enclosing bundle. Same node or attempt numbers on
another target must not collide. Existing bundle output must continue working.

## Existing runner seams differ

`factory/workgraph/adapter.py` — `SharedAttemptPolicy._monitor` owns process wait,
heartbeat, usage and question-ferry cadence. It isolates observation failures
from process liveness. `ClaudeCodeAdapter` and `CodexAdapter` share that policy;
the change must not add independent process owners or weaken teardown fences.

Codex is already invoked with machine-readable events. `CodexAdapter._current_evidence`
currently reads the entire current event file and calls `decode_codex_events`.
`factory/workgraph/codex_events.py` — `CodexEventDecoder` accepts chunks, classifies
thread/turn/item events and rejects cross-thread/duplicate-terminal evidence.
Its small serialized summary limit is not a bound on the internal buffer or all
accumulated item text. Repeated whole-file decoding is not the live bounded
consumer124 needs. Preserve this existing final-evidence contract while adding a
bounded metadata projection and cursor at the live reader boundary.

The Claude adapter currently uses text output. `_seed_node_home` creates only
minimal git identity and, when applicable, the selected credential placement;
it does not seed event hooks. Claude turn evidence needs a separately qualified
hook/stream integration, not an assertion that Codex JSON fields are portable.

## Claude hook contract checked against current official documentation

Read [Claude Code hook reference](https://code.claude.com/docs/en/hooks.md) on
2026-09-20. This documents a current capability, not the version installed on a
worker. Pin and exercise each supported version during implementation qualification.

- `Stop` means the main agent finished responding; user interruption does not
  trigger it and API errors have `StopFailure`. A Stop notification is not an
  epic completion, a completed background task or proof of useful progress.
- `PostToolUse` includes `tool_use_id`, tool name and tool-specific input/result.
  A generic hook does not guarantee a portable subprocess handle. Successful
  completion and failure have distinct event paths.
- The documentation warns that the final message may not yet be in the
  transcript at Stop time. Comparing immediate hook counts with an incompletely
  flushed transcript would manufacture missing events.
- Background command hooks do not block Claude, but the documented `timeout`
  is not enforced on an already asynchronous hook. Noninteractive teardown may
  cancel unfinished hooks. Therefore `async: true` alone proves neither bounded
  resource use nor reliable final delivery.
- Hook responses can influence later model context. The factory's observer must
  emit no decision, additional context, continuation request or blocking exit
  code. A notification hook must not become another source of looping.

Use only the factory-owned, bounded local collector in the seeded home. Do not
run arbitrary user listeners inside an agent's hook process, import the operator's
personal hook configuration, or detach processes beyond the attempt's ownership
boundary. Account for truncated input, hook cancellation, concurrent writes and
final drain. Report unavailable/partial event support honestly when qualification
cannot prove coverage.

## Delivery properties that the old brief cannot promise

The original “no duplicate events because activities do not replay” explanation
is insufficient: activities can be redelivered after an uncertain completion.
Give each logical event a stable source identity; make ingestion idempotent; give
consumers stable cursors and duplicate-safe handling. An outbound HTTP request
whose acknowledgement is lost cannot promise physically exactly one delivery.
The consumer must recognize the event id before applying an effect.

Likewise, “indistinguishable wall time” is not a measurable containment contract.
Set bounded collector work and isolate listener timeouts/queues from the attempt's
critical path. A slow external destination must not consume builder attempts or
hold a process heartbeat hostage. A durable accepted event and best-effort source
capture are different claims: never conceal a capture gap behind a healthy queue.

The existing `factory/notify/webhook.py` — `WebhookAdapter` offers an outbound
POST precedent with redacted endpoint failures and a delivery receipt. It is
notification-shaped, not a live-event outbox, and deliberately creates no inbound
server. Reusing that doctrine does not mean adding events to escalation messages
or teaching an event listener to answer decisions. The core LAN page is a
separately accepted operator surface; it does not authorize a generic inbound
event-execution socket.

## Proposed decomposition to finish after scope reconciliation

The existing numbered stories are draft, not landed. The following are proposed
boundaries, not yet a replacement graph or task list:

1. Versioned bounded local event journal/cursor with a real read consumer,
   idempotent identities, explicit gaps and no provider calls.
2. Live factory-lifecycle producer at actual workflow/activity boundaries,
   preserving retrospective bundles and replay. Capture failures remain visible;
   authoritative-state reconciliation recovers supervision after missed delivery.
3. Bounded Codex metadata reader through the actual adapter, preserving existing
   raw evidence, classification and teardown.
4. Qualified Claude collector in the owned home, with the same envelope and
   actual sandbox/process-containment proof.
5. Declared outbound webhook delivery, independent cursor/failure reporting and
   bounded backpressure. Registered local commands are deferred by D42.

The first supervisor162 slice can compare authoritative facts without waiting
for the full listener surface.193 consumes capability-qualified runner evidence.
Do not create a124→162→124 cycle: keep generic source/cursor ownership in124 and
supervisor reconciliation/interpretation ownership in162. Adapter changes shared
with193/195 need explicit merge ordering or a single integration writer.

## Required negative and integration cases

| Case | Required evidence |
| --- | --- |
| Worker replay, activity redelivery and lost delivery acknowledgement | Stable logical id, no duplicate ingested record or consumer effect; any repeated network request is reported honestly. |
| Truncated, malformed, oversized or unknown runner event | Bounded memory/work, explicit incomplete coverage, no invented progress or command completion. |
| Two targets/runs with the same local node/attempt names | Distinct identity/cursors and no cross-target evidence or authority. |
| Slow/crashing destination or collector; full journal; disconnected consumer | Builder outcome, heartbeat, salvage and gate authority preserved; observable lag/gap/failure and bounded retries. |
| Agent emits secrets, reasoning, prompt text or arbitrary paths | Allowlisted metadata projection; no raw protected content in the event envelope, errors or listener delivery. |
| Hook return tries to block/continue the agent; async hook hangs at teardown | Observer cannot direct the model, ownership contains the process, and missing final evidence stays visible. |
| No registry/capture policy; old workflow history | Existing behavior preserved; no new required storage or external delivery. New workflow commands require compatibility/replay evidence. |
| A terminal event is missed but recorded factory state is available | Consumer reconciles the fact once; it neither polls an already terminal operation indefinitely nor fabricates missing intermediate turns. |

Remaining implementation contracts: retained history and overflow policy; collector and
delivery bounds; exact live-event naming/coverage; worker
activation/registration order. Choose mechanism from source where possible and
ask about unresolved operator expectations through the ongoing interview. This
research is not a ready trio.

D42 (2026-09-20) supersedes D41: external listeners are isolated outbound
webhooks only for 0.7. Registered local event commands can be considered later.
The factory-owned bounded source collector is internal observation plumbing,
not a user-command registry. Bound webhook timeout/output/concurrency, retain
delivery uncertainty and prohibit responses from becoming verdicts or permission.
