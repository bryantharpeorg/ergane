# Implementation Plan: Native owner and terminal results

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 192-US3 | The host owns the native session independently of its terminal |
| US2 | 193-US1 | An owned completed operation is consumed once |

Required landed packages:

- [124: Workflow events and isolated webhooks](../124-the-factory-emits-what-it-just-did/spec.md).
- [205: Context storage and Hindsight](../205-operator-context-and-memory-retain-scope-and-provenance/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Architecture and exact ownership

Keep the official native CLI as the terminal UI. A small host-owned session
process holds its PTY/process group and serves local authenticated attachment;
the terminal client transports bytes and resize events. It renders no chat UI,
implements no terminal emulator and opens no browser terminal. Closing that
transport is not closing the authorized work (D43).162 remains the durable
host authority; one native session has one generation and at most one input
writer. No tmux/new package/service dependency is needed: use Python stdlib PTY/
socket/process primitives on the already-supported Linux factory host.

Memory/history, native control and current authority remain distinct. An owned
session can execute only its authorized task. A reconstructed brief does not
re-grant an old action. A provider's private native state is never migrated
across providers;197 later starts a fresh provider-local session from the brief.

| Story | Checked reference or prerequisite | Owned implementation writes |
| --- | --- | --- |
| US1 |162 host workflow/action journal,195 boot/runtime receipts; existing scoped process teardown patterns in `factory/workgraph/adapter.py` | New `factory/operator/session_models.py`, `session_owner.py`, `transport.py`, `providers/__init__.py`; host registration/activity integration; new `factory/cli/nouns/operator.py` |

## Source and architecture: Architecture and checked ownership

The detector is deterministic, versioned and observational. It consumes124's
bounded metadata and registered operation receipts, emits changed assessments,
and delegates all recovery authority to196. Use approved stdlib/Temporal
dependencies. No new model, service or interpreter is needed for each tick.

The existing `SharedAttemptPolicy._monitor` in
`factory/workgraph/adapter.py` already creates one process wait future,
shields it across heartbeat waits and returns after process completion.
Preserve that behavior. The audit's repeated inner log reads are a different
caller; new detector and recovery integration must address their actual owner.
`CodexEventDecoder` in `factory/workgraph/codex_events.py` is schema knowledge,
not a new portable control handle or bounded live reader.

| Story | Owned implementation writes | Integration/proof |
| --- | --- | --- |
| US2 | New `factory/supervision/operation_results.py`;162 `factory/supervision/action_journal.py` additive result-consumption receipts;192 `factory/operator/session_owner.py` owned-handle continuation | `tests/test_206_us2_terminal_once.py`; actual registered session-owner caller with disposable process/result adapter |

## US1: host-owned session and attachment protocol

Create `OwnedSession` in `factory/operator/session_owner.py`, a registered
host-side process controlled by 162, not by a client task timer. Its durable
record contains owner generation, host boot id, PID/start identity, native id,
task/authority revision, provider capability receipt, current operation refs,
pending holds, private socket path and journal effect ids. Register intent
before spawn; reconcile uncertain spawn before starting another process.
A native session cannot be concurrently adopted by two owners.

The owner holds the PTY master and launches the official CLI in an owned process
group. The CLI attaches to its private Unix-domain socket through
`factory/operator/transport.py`; authenticate peer uid, private path ownership,
protocol version and scoped high-entropy attachment credential. Credentials
never enter process argv, chat context or public event payloads. No TCP listener,
public app-server endpoint or custom screen renderer is introduced.

Transport messages are length-prefixed, bounded data/resize/attach/detach/control
envelopes. Maximum64KiB frame,1MiB outbound queue per attachment and one input
writer lease. Backpressure disconnects a slow attachment while the owner keeps
draining native output; do not block the agent because nobody watches it.
Transient output buffering is bounded and never a durable transcript/credential
log. On reattach ask the qualified native TUI to redraw through its supported
resize/refresh behavior; full visible history is retrieved from 205-US1, not an
unbounded terminal replay. Sequence input acknowledgements, but never blindly
resend uncertain keystrokes after disconnect. Read-only attachments cannot send
input; taking over the input writer is an explicit attachment action.

D43 authorizes only continuation of the already accepted task. A new question,
permission request, memory hold or exhausted task boundary stays waiting while
detached; no automatic Enter or model continuation is generated from lack of
a viewer. Native task completion is retained and displayed on reconnect.

Owner restart checks exact boot/PID/start token and socket handshake. A compatible
surviving owner is reattached. A confirmed-dead owner triggers preserved-state/
native-id reconciliation before an authorized resume; unknown execution keeps
a hold. Host reboot cannot preserve a process, but must preserve task/history/
counts and establish old execution dead before native resume. Do not adopt by
PID/name scan or global last-session id.

Expose a typed control boundary for 193/196/197:
`inspect(session,generation)`, `stop_owned(...,effect_id,reason)`,
`resume_owned(...,effect_id,expected_revision)`, and bounded terminal-result/
observation subscription. These return actual receipts, never booleans inferred
from signal delivery. Internally use the provider's qualified interrupt then
bounded process-group termination when needed; preservation and in-doubt effect
reconciliation precede replacement. Allowance/route/hold authority belongs to
the caller's durable policy, not the control method.

Generic owner tests use a disposable terminal program, not a model.193 later
adds durable terminal-once continuation semantics on this actual boundary.
Keep a registry of the two fixed supported provider module names; missing or
unqualified implementation means unavailable, never arbitrary config imports.

US1 adds basic `ergane operator open|attach|sessions|history|status|stop`
through a common service, with explicit project/host/session selection.
Launching is a user action; read/status never starts processes.162 host activity
registration and journaling must follow existing deployment/poller lifecycle
and preserve unrelated factory workflows. Do not create a second story scheduler.

## US2: owned operation and terminal-result contract

A registered `OwnedOperationRef` contains target, host/boot id, role,
session or workflow run, physical invocation, operation id/generation,
owning adapter kind/version and a capability receipt. An opaque native tool
item may be associated with it, but cannot create it. PID reuse and global
native-session 'last' selection are invalid identity shortcuts.

A `TerminalResult` contains the exact reference, completed/failed/cancelled/
timed-out outcome, authoritative source revision/sequence, bounded sanitized
failure summary and retained result reference. Timeouts keep any earlier
assertion failures as separate facts. One monotonic receipt transition records
observed→consumption-reserved→consumed. Conflicting terminal outcomes remain a
conflict to reconcile, never last-writer-wins success.

At192's actual owned-handle caller, create one process/API wait and register
it once. On terminal delivery, persist the reservation and invoke a continuation
with the same idempotency key through 162's existing action fence. A lost
acknowledgement reconciles that effect before retrying. Mark consumed only
after the continuation accepts/reconciles the result. Cache terminality in
the owner; no future wait or poll for that handle generation is scheduled.
Polling a separate current operation or broad floor status remains legitimate.

If an owner restarts before consuming, query its authoritative backend once
within the existing bounded reconciliation cadence. Restore its terminal
receipt or report unavailable; never infer completion from a dead connection.
A completed native tool item without a qualified owner remains detector evidence
for 207-US2. Do not send a guessed signal or pretend this wrapper controls a
proprietary client's internal polling loop.

Tests must count waits/continuations at the real caller and preserve the current
outer-adapter control fixture. Include crash after continuation success before
receipt commit, reused handle/generation and a dropped terminal event. A helper
that can memoize a result beside an unchanged caller is insufficient.

## Preserved checks: Traps, checks, size and rollout

- **Terminal closure owns the task**: owner must keep draining native output;
  neither EOF nor network loss may terminate authorized host work.
- **Native UI replaced by a new chat app**: transport forwards bytes to the
  official UI; no custom rendering or browser terminal.
- **Wrong native session after restart**: exact provider/project/host identity,
  PID start token and generation; never `--last`.
- **Hook existence proves enforcement**: trust/version/capture/control require
  actual qualification. Never bypass native hook trust to make a test green.
- **Latest-message capture called full history**: qualify incremental visible
  message coverage and delayed flush; unknown formats fail visibly.
- **Health means memory works**: scoped recall/retain/delete and async status
  semantics are independently tested.
- **Sync duplicates or resurrects deleted context**: stable async operation ids,
  immutable revisions, tombstones and in-doubt reconciliation.
- **Memory becomes a permission source**: actual current authority is checked
  outside prose. Conflicting or unavailable context cannot broaden scope.
- **Helper writes production while parent pauses**: real isolation and parent
  hold propagation, not a role label.
- **Unrelated user files lost in cleanup**: compare owned before/after identities,
  preserve source worktrees/config and never clear global temp/home directories.

Each story begins with failing boundary tests, runs its unique test module plus
affected existing credential/config/skill/workflow suites, then full declared
handoff gates and independent verification. Stub protocols support deterministic
tests; both real-client/host matrices and the D39 pilot are later authorized
release qualification. No provider/account or memory mutation is performed by
this planning task.

Implementation+proof estimates: 205-US1 30–45KiB; 205-US2 35–50KiB; US1 40–55KiB;
192-US4/192-US5 each30–45KiB; 192-US6 30–45KiB; 192-US7 35–50KiB; 192-US8 30–45KiB. Check actual
diffs against the configured64KiB refusal bound and split by ownership if needed;
do not merge the two provider stories or discard isolation evidence to fit.

Land parser/store/owner/worker registration before opt-in native setup. New
sessions carry versioned context/control policy. Old ordinary native sessions
are never seized; migration is an explicit launch/resume with identity checks.
Rollback disables new managed launches while compatible owners finish or safely
pause existing work; retain history/tombstones and unresolved effects. No
service install, runtime activation, dispatch or external publication is part
of this planning deliverable.

## Preserved checks: Traps, validation and size

- **Outer versus inner operation**: the existing outer wait is already correct;
  actual internal-loop coverage needs supported evidence and196 recovery.
- **Activity is progress**: no heartbeat/log growth/reset shortcut.
- **Observation is authority**: detector output cannot answer decisions or start
  remedies. A memory/model/event payload cannot widen it.
- **Terminal result loses failure**: preserve earlier assertions alongside
  TIMEOUT/cancel; a later event cannot turn a failed result into success.
- **Threshold hides a missing client**: unavailable metadata remains a visible
  capability gap, not a passing negative test.
- **Different error text earns two more restarts**: reason wording is not cause
  identity; preserve196's per-step histories.
- **Uncertainty timer resets on reconnect**: persist the original interval and
  effective common policy with explicit evidence for any resolving transition.
- **Ambient host tests**: compare owned before/after identities, never global
  temporary-directory counts or unrelated running processes.

Test-first focused checks use the owning193 module and affected124/162/192
caller tests; all stories run complete declared gates and independent handoff.
Artifacts record exact candidate, fixture/command, positive and negative results.
No provider request or production interruption is needed for deterministic tests.

Implementation+proof estimate: US2 25–40KiB; 207-US1 25–40KiB; 207-US2 30–45KiB;
207-US3 25–40KiB; 193-US5 35–50KiB. Recheck actual diff bounds and split by owning
consumer if integration grows; do not remove negative controls to fit.

Rollout: parser/worker/qualified source support first, then opt in new sessions.
Rollback disables new assessments while preserving incident/timer evidence and
current holds; it cannot revive stopped work or reset196. No destructive store
migration, service restart or runtime enablement occurs in this planning task.

## One actual native owner

US1 creates the registered owned-session control boundary. US2 adds durable
terminal consumption to that same caller after US1 lands. Native provider
bindings and pause/delegation consumers in192 must wait for both; they cannot
create a competing owner or use the old repeatedly-polled completion path.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
