> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Progress detection — ownership and evidence contract

Checked 2026-09-20 against
`7cfa628139718fe79b13624b1f157d01c166c994`. Read with124's
[event research](../124-the-factory-emits-what-it-just-did/research.md). This is a
source-backed refinement of the loop requirements, not a claim that either
historical Paper Pelican incident was reproduced on this worker.

## The process handle distinction is material

`factory/workgraph/adapter.py` — `SharedAttemptPolicy._monitor` owns the outer
agent process. It creates one `process.wait()` future, shields that same future
while waiting in heartbeat-sized intervals, and stops the loop when it completes.
That source does not by itself reproduce repeatedly polling a completed test
inside an agent. Replacing its correct wait pattern would not fix the reported
inner loop.

The subprocess/tool handle returned *inside* Codex or Claude is a different
boundary. `factory/workgraph/codex_events.py` exposes command-item identity and
terminal information; those fields are not a portable handle for the provider's
tool/session API. The Claude hook contract similarly exposes tool-use identity
and tool-specific results, not a universal operating-system process handle.

Keep the outcome requirement: completed work must not be polled indefinitely.
Qualify it separately at each actual caller the factory owns and each supported
client interface. Do not claim that wrapping the outer process prevents a
proprietary client's internal tool calls. Where an inner operation cannot be
controlled directly,193 must recognize the supported evidence of repetition and
196 must apply an authorized, qualified recovery path. Prompt advice alone does
not prove that recovery worked. If an intended client cannot expose or support
the necessary boundary, report that capability gap before claiming readiness.

## Evidence fields and their limits

The eventual typed observation needs source, target, role, workflow/run,
invocation/delivery, operation identity, observed sequence/time and capability
version. Include an actual tool handle and generation only where the owning
interface supplies them. Never substitute a PID, a command string or an item id
for an absent handle. A reused handle in another delivery must not inherit a
terminal result or a recovery count.

| Evidence | What it supports | What it cannot prove alone |
| --- | --- | --- |
| Outer process exists; worker heartbeat arrives | Process/activity liveness at a stated time | Useful progress, a live child job or absence of a loop |
| New output or new event bytes | Observable activity | Meaningful work, successful tests or reset of recovery limits |
| Trusted command/job completion with identity and outcome | That exact operation reached a terminal result | Overall story completion, correct code or permission to ignore a failed result |
| New test outcome or changed work product | A concrete change potentially relevant to progress | That the original blocked step was passed;196 owns that declared predicate |
| Explicit wait with named job, decision, dependency or provider backoff | A reason to wait and a next event to observe | Unlimited waiting or completion merely because a deadline passes |
| Repetition of the same completed-operation observation or known no-op | Evidence of a specific loop when matched to a bounded rule | General proof that every quiet/unchanged interval is broken |
| Missing, invalid, rotated or unsupported telemetry | A gap in observation | Failure, success, no cost or authorization to terminate |

The detector outputs evidence and a typed assessment. It never answers an
escalation, kills a process, changes a route, spends a builder rung or resets
196's recovery counter. Client/model text is evidence with its provenance, not
an instruction to execute or a new authority source.

## Proposed independent slices and actual tests

### Owned wait/result consumption

Inventory all supervising wait callers introduced by162/192/197 and current
adapter wait behavior. At a factory-owned handle boundary, retain one terminal
result per handle generation, deliver it once to the owning continuation and
never schedule another wait after terminal consumption. Duplicate terminal
delivery is an idempotency case, not another result. Test success, assertion
failure, cancellation, timeout with prior output, handle reuse and a dropped
terminal notification recovered from a currently valid source.

The existing outer adapter pattern is a preserve/control fixture unless a
reproduction shows a defect there. The affected new caller must demonstrate the
failure before its fix; do not manufacture a passing helper beside an unchanged
poll loop. A failure result must remain visible after timeout or cancellation.

### Bounded progress projection

Consume124's live metadata incrementally. The current Codex final-evidence
decoder is reused for its schema/classification knowledge, not repeatedly fed
the complete accumulated transcript on every monitoring tick. Separate liveness,
activity, useful-progress candidates, explicit waiting, terminal facts and gaps.
Test cursor rotation, partial records, restart, unknown event versions and bounded
work per tick through the actual adapter/supervisor consumer.

Keep raw prompts, hidden reasoning, command output and credentials out of the
detector record. Derive only the minimum non-reversible/restricted fingerprint
needed to recognize a qualified loop; a hash is not automatically safe if the
source is low-entropy secret material. Prefer structural identifiers and
allowlisted classifications.124 owns capture/projection bounds;193 owns its
bounded rule state and evidence references.

### Loop recognition and uncertainty

Replay the two supplied incident shapes as labelled synthetic fixtures: repeated
no-op work and repeated reads of an already completed result. A detector rule
must state the required identity/evidence, bounded observation window, trigger,
clearing condition and version. Emit one changed assessment per incident; stable
repetition should not cause repeated model interpretation or alerts.

Counterexamples include a long silent test, active computation without output,
provider backoff, changing files without commits, a waiting operator question,
an unresolved dependency and an unavailable event stream. D17 requires continued
monitoring during unresolved uncertainty and attention at the agreed per-kind
wait limit. D23 now settles the default: respect the actual operation's known
deadline, or ask after ten minutes of unresolved uncertainty; D24 makes the
fallback configurable in the common manifest. The exact clock contract is in
[uncertainty policy](contracts/uncertainty-policy.md). A whole-attempt timeout
cannot stand in for a missing inner-operation deadline, and the historical
ten-minute detector target is not a separate accepted kill/restart timeout.

## Recovery handoff and reset evidence

An assessment identifies the still-blocked operation and its evidence.196 keeps
the counter and declares what observation proves that operation was passed. D16
already excludes restart, fresh output and partial progress as reset triggers.
It does not authorize193 to infer semantic completion from those observations.

Two distinct clocks/counters must remain distinct: the uncertainty wait limit and
the failed-recovery count. An observation which refreshes a health reading cannot
silently refresh either. D18 gives distinct causes within one blocked step
separate two-failure allowances; recognizing a new cause cannot erase the old
one's history or reset it before D16's boundary.

Late or cross-generation evidence cannot clear the current incident. When the
required completion fact is unavailable, retain uncertainty and prior recovery
state. Successful intervention needs evidence at the actual caller: the loop
ceased and work crossed the declared boundary, rather than merely a successful
restart command or a model saying it is fixed.

## Implementation and qualification traps

- The outer agent process and its inner tool jobs have different owners and
  interfaces. Source metadata cannot invent control over an unavailable API.
- Existing `CodexAdapter._current_evidence` reads the whole event file. Reusing
  it on every tick would grow observation work with the trace; the serializer's
  small output bound is not an input or memory bound.
- A Claude Stop event does not imply all background work has completed, and its
  transcript may still be flushing. Record the actual event meaning.
- Usage/ferry failures currently do not kill heartbeat monitoring. Detector
  failure must preserve that isolation and the existing teardown/salvage path.
- Preserve earlier assertion failures alongside later timeouts. A timeout is
  not sufficient to classify the original problem as infrastructure-only.
- Do not count detection/notification retries as failed recoveries, and do not
  count supervisor recovery as a builder ladder attempt.
- Source clocks can disagree. Use recorded workflow durations for orchestration
  and monotonic local durations for process observation; clock conversion must
  not manufacture a long stall or reset. Preserve the recorded uncertainty
  interval through reconnect/restart; only evidence resolving that uncertainty
  ends it, independently of 196's stricter blocked-step counter reset.

## Evidence still needed before a complete trio is ready

Map the supported official-client operation/steering interfaces to the real
consumer path, allocate shared adapter writes with124/195, select the bounded
rules and accepted wait policies, and run actual-client qualification under199
after implementation. Deterministic fixtures prove classification and ownership;
they do not establish that a real client stopped looping. Keep both evidence
levels in the final plan and tasks.
