# Implementation Plan: Event journal and native capture

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 124-US1 | A cursor reads bounded attributable events and visible gaps |
| US2 | 124-US2 | Codex turn and tool metadata arrives without whole-file polling |
| US3 | 124-US5 | Claude turn hooks provide bounded observation only |

Required landed packages:

- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).
- [202: Batch records and quiet observation](../202-batch-records-and-quiet-observation-have-durable-identity/spec.md).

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
| US1 | `parse_factory_config` / `load_factory_config` in `factory/verify/factory_yaml.py`; `FactoryConfig` in `factory/verify/models.py`;195 runtime binding design; existing noun discovery | New `factory/events/__init__.py`, `models.py`, `journal.py`, `policy.py`; new `factory/cli/nouns/events.py`; manifest parser/types,195 `factory/supervision/runtime_bindings.py` event-store projection; `docs/cli/events.md` |
| US2 | `CodexAdapter._current_evidence`, `SharedAttemptPolicy._monitor` in `factory/workgraph/adapter.py`; `CodexEventDecoder` in `factory/workgraph/codex_events.py` as final-evidence reference | New `factory/events/codex.py`, `source_reader.py`; adapter integration; unique Codex capture tests |
| US3 | `_seed_node_home`, `ClaudeCodeAdapter`, shared teardown in `factory/workgraph/adapter.py`; existing bwrap backend and ephemeral-home diff checks | New `factory/events/claude.py`, `collector.py`; adapter/home seeding after US2; collector sandbox integration in existing backend if needed; unique Claude tests |

## US1: envelope, journal, policy and first real reader

Version1 `LifecycleEvent` fields: schema version; stable event id; canonical
target and selected host/runtime identity; epic/run/node/physical invocation
where applicable; source kind (`workflow|codex|claude`), source incarnation,
monotonic source sequence; source timestamp and observed timestamp with clock
domain; category/action; closed optional phase/state/reason-class; qualified
native session/turn/item identity; capability version/coverage.
Operator agent events later use192's exact session/work generation rather than inventing
a factory node. Unknown fields and versions refuse at ingestion.

Only enums, bounded opaque native ids and approved structural metadata cross
this boundary. No command line, source output, prompt, thought/reasoning,
message text, environment, arbitrary file path or exception detail is copied.
An opaque native id is validated/redacted and capped at256 bytes; it is not
automatically trusted because the provider named it an id. No hash of raw secret-
bearing text is a substitute for exclusion.193 may add an allowlisted operation
classification from a qualified parser; arbitrary payload maps are forbidden.

Logical identity is the tuple target/runtime/source incarnation/sequence;
event id is a canonical digest of those non-secret identity fields. Workflow
incarnation includes Temporal run id; runner incarnation includes physical
invocation and file generation. Journal ordering is a separate increasing local
cursor. No total causal ordering across sources is inferred. A retry of identical
content at the same logical identity returns the original cursor; changed
content reports conflict without overwriting.

Use a dedicated `events.db` under the explicitly selected factory runtime root,
recorded in195's runtime binding/worker receipt as an additive capability.
Do not derive it from caller cwd or merge every target's existing stores.
Writer initialization occurs only on opted-in runtime activation. Read commands
open existing stores in read-only mode; missing/older schema is unavailable.
Tables hold versioned events, source health/gap intervals, cursor retention
watermarks and delivery receipts/outbox. Foreign target filters are mandatory.

Common manifest `events` policy is optional and closed:
`enabled` boolean (absent=false), `retention_days` positive integer default7,
`max_events` positive integer default100000, `max_bytes` positive integer
default268435456, `listeners` list defaultempty. Bound manifest records to64KiB,
32 listeners and explicit finite upper/lower limits documented in the parser.
Values are resolved once into the execution policy receipt. A null/unknown key
refuses, including `command`, `argv`, `shell` or Python callable entries.
Do not change the active repository manifest in the implementation story before
the deployed worker can parse it.

Each event is at most4KiB; append batches at most64 events/256KiB. SQLite busy
wait is at most25ms per transaction. Queue acceptance is acknowledged only after
commit. At most one256KiB append batch is pending per source collector; overflow
coalesces a gap range, not an unbounded list. Retention prunes oldest event rows
at configured age/count/byte bounds in bounded batches, maintaining watermarks.
Use a fixed bounded SQLite page budget and incremental free-page reclamation;
a failed prune/full disk rejects new capture with degraded status rather than
growing forever. Delivery backlog cannot pin the entire journal. Required
recovery/decision evidence must be copied into its incident/attestation owner
before referring to it durably; this journal is not that permanent evidence store.

Reader request has exact target/runtime, optional source filters and cursor,
at most256 entries/256KiB. Response has next cursor, retained floor, observed
ceiling, source health and explicit gaps. A stale cursor yields a gap plus
available data, never silently jumps. Quiet/no-new-event is different from
missing/failed producer. Consumers persist their cursors and deduplicate event ids.
Restarted processes must restore/reconcile source incarnation before emitting.

Add `ergane events read --after <cursor> --limit <n>` and
`ergane events status` with existing target/runtime selection conventions.
Neither starts a collector, migrates a DB nor calls a provider. Show unknown
scope and capture health; installed wheel/sdist tests must invoke real commands.

## US2: incremental Codex source

Keep the existing final-evidence decoder and launch/teardown semantics intact.
The new live reader tracks invocation, opened file identity, byte offset,
partial line and bounded metadata state; it does not repeatedly call the current
whole-file `_current_evidence` path. Use no-follow regular-file opens under the
owned archive, verify identity after open and detect replacement/truncation.
Read at most256KiB per tick, accept lines up to64KiB and retain at most128 live
item identities. Bound JSON nesting/collection sizes; parser state overflow emits
a gap and safely discards until the next record boundary.

Project qualified thread/turn/item start/completion/failure metadata, excluding
text and reasoning before journal ingestion. Deduplicate by native id plus
transition within the physical source generation. A malformed record advances
with a gap; unknown variants yield partial coverage, not inferred progress.
Native tool item id is a correlation id; only an actual owning control adapter
can expose a stoppable process/session handle. Terminal observation is cached
and consumed once; never issue repeated waits on an already completed handle.

Run collection in the existing owned attempt lifecycle as a cancellable bounded
observer task with no process-control authority. It uses local nonblocking reads/
short bounded threaded I/O where needed; storage and parse failures are contained.
It must not sit on the awaited heartbeat or process-wait critical path. One
outer process wait remains owned by `SharedAttemptPolicy._monitor`.
Drain remaining bounded bytes for at most2 seconds at exit, then report any
unconsumed tail. Keep final archival/evidence collection independent.

Disabled policy adds no live collector. Unknown client versions can retain final
legacy evidence while live capability is unavailable. Actual-version qualification
later proves the supported event shapes; fixtures alone are not client support.

## US3: fixed Claude observer collector

Qualify documented Stop, StopFailure, PostToolUse and PostToolUseFailure hooks
per supported version. Stop is response completion, not an interrupted turn,
finished background job or epic termination. Fields differ by hook; project
only known event/session/tool ids and outcomes. Do not derive count equality
until transcript flush/final drain is complete, and report unavailable coverage
where a native identity or hook is not guaranteed.

Seed only the factory's fixed hook collector in the owned home. It must emit
empty output and a nonblocking-success response on observation failure; never
return additional context, continuation, decision or blocking codes. Do not
import personal settings or execute any registry-defined user command. The
fixed invocation uses argument arrays and an owned executable/module path;
never interpolate event content into shell source.

The collector reads at most128KiB input, validates bounded JSON, retains only
the4KiB envelope, and appends under a short file lock to an owned bounded spool.
Concurrent invocations obtain persistent source sequence/receipt identity before
append; downstream ingestion retries reuse it. If a hook lacks a stable native
delivery identity, report that source's duplicate uncertainty rather than
claiming exact original hook count. It still uses idempotent journal ingestion.

Use the existing Linux bwrap mechanism to confine this fixed observer to a
writable event-spool directory and read-only required interpreter/package paths;
no network, credentials or writeable target worktree is needed. Do not promise
confinement from path validation alone. Bound collector CPU/file/process limits
and lock time; run a factory-owned parent watchdog with a250ms total collection
deadline. Descendants stay in the attempt's process ownership group and final
teardown reaps them. Do not rely on Claude's async-hook timeout, which does not
bound an already asynchronous command. Tests exercise the actual sandbox, slow
lock, full disk, oversized input and teardown cancellation.

Where required sandbox/hook support is not qualified, report partial/unavailable
Claude live capture; never silently drop the requirement and claim both clients
supported. Later199 release qualification must prove the declared supported
matrix. The adapter's attempt and final evidence still run under their existing
contract. Keep ephemeral `.ergane/homes/` artifacts out of commits and preserve
the existing diff refusal.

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

Estimated implementation+tests/evidence: US1 35–50KiB, US2 30–45KiB,
124-US4 35–50KiB, US3 35–50KiB, 124-US3 35–50KiB. Recheck the real diff bound before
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
