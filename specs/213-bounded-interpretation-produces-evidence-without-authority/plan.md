# Implementation Plan: Bounded evidence interpretation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US8 | Bounded interpretation produces evidence without granting authority |

Required landed packages:

- [212: Qualified operator provider eligibility](../212-operator-provider-eligibility-is-qualified-and-read-only/spec.md).
- [192: Native bindings, memory pause and delegation](../192-one-launch-restores-the-operators-working-context/spec.md).
- [208: Recovery policy and shared holds](../208-recovery-policy-and-shared-holds-preserve-authority/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Checked source and story ownership

The current ladder in `factory/verify/ladder.py` uses `next_action`,
`grant_produces_work`, `offered_choices` and `_attempts_spent`; operator RETRY
resolutions are human grant provenance. `EpicWorkflow._refuse_unoffered` in
`factory/workgraph/workflow.py` refuses unsupported choices.
`_close_out` salvages then removes/archives work for terminal paths. Recovery
must not call that destructive terminal path merely to pause a retained attempt.

`EscalationWorkflow.run` in `factory/escalation/workflow.py` currently settles
an undelivered decision immediately and expires delivered decisions after their
timer. `insert_escalation`, `resolve_escalation`, `expire_escalation` and
`_transition` in `factory/verify/store.py` provide guarded settlement;
`send_escalation` / `settle_escalation` in
`factory/activities/notify_activities.py` and `CallbackBridge` in
`factory/notify/service.py` own delivery/reply paths. Reuse these boundaries,
not an invented `factory/escalation/store.py`.

| Story | Owned writes | Proof boundary |
| --- | --- | --- |
| US1 | New `factory/supervision/interpretation.py` and `factory/activities/operator_interpretation.py`;192 read-only delegate API and212 qualified operator role | `tests/test_213_us1_interpretation.py`; actual owned runner/activity/request dedup and invalid-output controls |

## US1: actual bounded interpretation owner

Implement the shared `InterpretationRequest`/`InterpretationResult` in
`factory/supervision/interpretation.py` and one activity in
`factory/activities/operator_interpretation.py`.192 supplies the read-only
owned delegate transport;212 supplies the qualified operator-role eligibility
and unavailable status.197 separately implements sticky switching and outage recovery. 196-US7 registers this activity and connects162's changed-state
requests. Do not claim a future192 module already performs this integration.

Closed purposes are `assess_incident`, `failure_guidance`,
`explain_intervention` and `factual_answer` (D46, consumed by 214-US2). Requests bind target/host, authorized work/mandate,
source revision, immutable evidence references, purpose, semantic fingerprint,
provider/profile and stable effect id. Source freshness/scope checks and bound
construction happen before launch. Use at most32KiB of input and8KiB of final
output; reject oversized/invalid structured output without a semantic retry.
Read common `operator.interpretation_timeout_s` from 212's parsed snapshot:
integer seconds1–120, default60, excluding booleans. Expose that effective value
in the readiness receipt; do not use the unused legacy `llm.timeout_s` field. A timer bounds inference, not proof of stopped
execution; cleanup and unknown outcomes retain the normal process fence.

Call192's `submit_child` with research/read-only capability, declared source
snapshot and separate artifact directory. No production writes, notification,
credentials, shared administration or scheduler effects are exposed. The model
can inspect only the supplied bounded evidence; other source reads require a
new current evidence packet through the owner. Do not inject a background turn
into a human's interactive native session. No new package or provider transport.

Temporal makes one physical activity attempt. Persist request intent before
invocation, consume its result by exact id, and reconcile unknown starts through
192's `inspect_child` before another request. Ordinary retry delivery cannot
repeat the model turn. The effect journal deduplicates `(work,purpose,semantic
fingerprint)`; heartbeat, request time and repeated notification are excluded.
A genuinely new evidence revision permits a new bounded request under current
policy; it does not reset recovery counts or create a coding grant. Guidance
adds 214-US1's tighter once-per-failure/evidence and unused-credit checks.

Validate the closed result schema, source citations, current input identity and
labels for observed fact/hypothesis/unavailable. Cite immutable source revision
and symbol/line or event id; model confidence alone is insufficient. Unsupported
claims or conflicting requirements cannot enter a trusted factual answer or
justify an effect. A valid proposal still reaches deterministic action policy;
`explain_intervention` only drafts text, and 211-US1 alone handles authorized delivery.
Do not ask for hidden reasoning or store it as conversation/evidence.

Honor192's memory hold,208's shared holds and212's unavailable provider status
before any inference.196 later verifies composition with197's outage owner. The
host's deterministic observations, existing approved factory work and pending
human reply channels continue under their own authority. Unavailable
interpretation produces a factual status/recommendation limitation, not a fresh
model retry on every tick. Stop/pause cancels only this owned child and preserves
its artifacts/unknown outcome before releasing the execution fence.

## Preserved checks: Traps, checks and size

- **Recovery count becomes coding budget**: distinct physical invocation,
  charged attempt and per-cause action history.
- **Startup failure versus lost acknowledgement**: only proved non-execution
  avoids a failure charge and permits another start; unknown never duplicates.
- **Restart success becomes reset**: require the original blocked-step predicate.
- **New cause by renaming**: cause evidence, not exception/model wording.
- **Hold implemented as old PAUSE_EPIC/EXPIRED**: versioned consumer policies
  preserve only affected work; old histories retain their own outcomes.
- **Fake operator RETRY**: typed delegated grant and source provenance.
- **Partial preservation reported complete**: actual tracked/untracked/artifact
  evidence, no cleanup until preservation/fencing is established.
- **A reply overrides changed authority**: consumer checks current state after
  settlement, including stop, fresh batch approval and other holds.
- **Timeout hides a behavioral failure**: retain earlier failed assertions and
  current evidence; do not grant an infrastructure-only diagnosis from TIMEOUT.
- **The channel executes the action**: bridges settle data; owners perform
  authorized effects and later report observed outcomes.

Test first, run each unique196 suite plus affected existing ladder, worktree,
escalation, callback, native-owner and workflow tests; finish full declared
handoff gates and independent verification. Evidence artifacts are compact
commands/results with candidate and fixture identities. Later199 runtime/
pilot proof remains mandatory; no live escalation is answered by these tests.

Estimated implementation+tests/evidence: 208-US1 30–45KiB, 208-US2 35–50KiB,
210-US1 40–55KiB, 215-US1 30–45KiB, 214-US1 30–45KiB, 211-US1 30–45KiB, 196-US7 35–50KiB.
Review actual diffs against the configured bound and split by caller where
needed; never drop preservation/replay controls to fit.

This prospective plan does not itself edit active standards, alter services,
dispatch work, answer a current decision, change credentials or authorize
publication. Actual factory implementation/activation follows the release plan.

US1 implementation plus compact proof is estimated at30–45KiB; it owns the
interpretation transport wrapper so 214-US1 remains a separate coding-grant slice.
These are sizing estimates, not measured future diffs.

## Provider boundary needed by this package

Consume212's qualified eligibility/status API and192's owned child runner.
Provider outage is a rejected/unavailable launch result at this boundary;197
owns sticky switching and durable outage recovery. This package neither calls
that later switching implementation nor registers another provider monitor.
196 joins both completed consumers before recovery activation.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
