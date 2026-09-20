# Implementation Plan: Recovery policy and shared holds

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US1 | Deterministic recovery policy preserves cause history and authority |
| US2 | 196-US2 | New hold policies preserve work and settle one exact decision |

Required landed packages:

- [207: Progress rules and uncertainty clock](../207-progress-evidence-distinguishes-loops-from-legitimate-waits/spec.md).
- [202: Batch records and quiet observation](../202-batch-records-and-quiet-observation-have-durable-identity/spec.md).
- [209: Review candidate and delivery foundations](../209-review-candidates-and-transports-have-exact-identity/spec.md).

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
| US1 | New `factory/supervision/recovery_models.py`, `recovery_policy.py`, `recovery_store.py`; prospective constitutionIV/VI amendment and appended immutable decision | `tests/test_208_us1_policy.py`; pure transitions, persistence conflicts and policy/legacy controls |
| US2 | New `factory/escalation/holds.py`; existing escalation workflow/client, verification models/store and notify activity payloads | `tests/test_208_us2_holds.py`; real guarded store/workflow replay, no fake legacy enum choice |

## US1: policy, incident state and exact failure accounting

Implement the accepted [policy reconciliation](../../docs/operator-release-2026-09-19/policy-reconciliation.md)
as a prospective constitution amendment plus one new appended immutable
decision, after preserving the existing decision log byte-for-byte. The amended
source is supplied as the [exact proposed patch](../../docs/operator-release-2026-09-19/proposed-standards.patch),
with a checked source fingerprint. Reconcile a changed baseline or occupied
D-060 id before implementation; never overwrite a landed decision. The amended
text permits bounded designated interpretation/proposal at an activity boundary
and versioned recovery/review/memory holds, without changing old expiry histories.
Do not weaken deterministic routing, independent review, salvage or attribution.
This planning task edits neither active normative source.

`RecoveryIncident` binds canonical target/runtime, role, approved work identity,
current execution/mandate generation, blocked-step id/predicate,193 assessment
and cause family/evidence. The durable work identity survives workflow/run/
provider/batch-resume changes. Execution generation is a fence, not a fresh budget.
A versioned `RecoveryCause` retains distinct positive evidence and its failed
automatic actions. Renamed error text or another provider is not another cause.
If distinctness cannot be proved, preserve existing history and report uncertainty
rather than minting another allowance.

Closed automatic remedy: `restart_owned_agent` for confirmed loop/crash/wedge,
using the qualified factory or operator native owner. Routine bounded observation,
normal batch landing/attestation and194 review retry are their existing paths,
not additional recovery remedies. Shared service restart, install, credential
change, product/acceptance change, work discard and unknown authority refuse
with an operator decision requirement. No arbitrary command field is accepted.

A `RecoveryAction` carries immutable intent/effect id, incident/cause, exact old
execution, policy revision, preservation/control evidence and outcome:
proposed, authorized, startup-wait, started, observing, succeeded, failed,
outcome-unknown or held. Persist authorization/reservation before external effect.
At most one unresolved action per cause/work and no concurrent replacement for
the same execution across distinct causes.

Outcome rules:
- Confirmed transient inability to start: no failure charge; one original
  startup window for this action, with deadline start+300 seconds.
- Uncertain start/stop/effect: reserve the action, reconcile the owning system,
  refuse competing execution; never classify as confirmed non-start.
- Executed remedy fails, or positive evidence shows the same blocked cause
  recurs after restart: charge exactly one failed automatic action.
- Restart call succeeds but the original step is not yet passed: observing,
  not success/reset. Inconclusive quiet work follows193's clock and continues
  monitoring; silence is not a fabricated failed recovery.
- Trusted evidence of passing the declared blocked step: close that step's
  recovery histories as resolved, retaining the old audit. A later distinct
  blocked step starts new histories. Already-consumed coding grants remain spent.
- Two failed automatic actions for a cause: persistent affected-work hold before
  any third automatic remedy. Distinct proven causes retain their own histories;
  an already open human hold is not bypassed by inventing another cause.

Freeze a completion predicate when opening the incident: exact owned operation
terminal result plus its accepted successor/verification milestone, or explicit
typed workflow milestone appropriate to the blocked step. A model saying
'fixed', a heartbeat, native turn boundary, changed file or restart is insufficient.
If the required predicate cannot be defined/proved, do not auto-recover under
a guessed success criterion. Preserve incident and ask with that specific gap.

Bound evidence references to32 per incident/64KiB envelope; copy material
diagnostic facts into immutable incident evidence before 124 journal retention
can remove them. Do not preserve raw transcript, secret or hidden reasoning.
Persist histories durably through the existing selected runtime; bounded reads
page rather than deleting unresolved incident history.

## US2: additive hold policy at existing guarded boundaries

Implement the [hold interface](../196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/contracts/hold-interface.md) as an additive
versioned request/record channel in the existing escalation machinery. Do not
coerce new choices through `EscalationChoice`, append a fake old button or
change the meaning of old enum values.

Keep existing rows/requests on legacy behavior. Add explicit policy version,
target/run/work/mandate/consumer generation, hold reason, immutable evidence
reference, closed typed action list, reply identity, settlement version and
outcome receipt fields. Existing projection/read callers tolerate absent new
fields and expose unsupported versions. Reads never migrate a store.

Guarded settlement validates exact decision id, generation, current offered
action and authenticated source. Persist before delivery; repeated hold creation
is idempotent. One atomic compare-and-set wins a reply, and an outbox/consumer
acknowledgement bridges store settlement to the owning workflow without duplicate
effect. A delivered signal alone is not completed settlement. Consumer then
checks actual authority, fences and current input identity before execution.

New policies:
- recovery-exhausted-v1: affected-work hold, no timer default.
- recovery-start-unavailable-v1:300-second confirmed non-start window exhausted.
- review-paused-v1:194's paused candidate; resume_review/keep_held only as its
  typed consumer offers. No builder RETRY and no outage-as-approval.
- operator-memory-paused-v1:192's existing pause; retry_memory,
  proceed_with_local_context or keep_paused, using that consumer's exact scope.
- uncertainty-attention-v1:193's still-running inconclusive work; attention is
  visible while monitoring continues and never pauses/kills implicitly.

Recovery holds may offer a current explicitly authorized one-time retry,
keep-held or stop-affected-work when that owner can execute it safely.
A human-granted extra remedy is recorded as human authority, not a reset or
new automatic allowance. Unknown/in-doubt effect may offer reconcile/keep-held
instead; never offer a retry that would launch competing execution.
Review/memory consumers define their own precise actions. Register closed
consumer kinds and schema versions; no arbitrary callback import/shell payload.

New-policy delivery failure and prolonged silence preserve the pending hold.
Legacy expiry/undelivered defaults retain their history semantics. Avoid an
ever-growing workflow history by continue-as-new with exact hold/id/policy/
outcome state and deduplicated delivery cursor; never mint a new decision id to
reset a pending hold. Unchanged pending state causes no model turn or new alert.

Explicit stop invalidates continuation while preserving evidence/work.
Deadline drain keeps already-admitted stories' holds intact. D40 fresh batch
approval rebinds eligible preserved work to a fresh authority generation only
through 162 continuation; unresolved holds remain unresolved and old replies
cannot cross the generation. A fresh approval is not a hidden answer.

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

Estimated implementation+tests/evidence: US1 30–45KiB, US2 35–50KiB,
210-US1 40–55KiB, 215-US1 30–45KiB, 214-US1 30–45KiB, 211-US1 30–45KiB, 196-US7 35–50KiB.
Review actual diffs against the configured bound and split by caller where
needed; never drop preservation/replay controls to fit.

This prospective plan does not itself edit active standards, alter services,
dispatch work, answer a current decision, change credentials or authorize
publication. Actual factory implementation/activation follows the release plan.

213-US1 implementation plus compact proof is estimated at30–45KiB; it owns the
interpretation transport wrapper so 214-US1 remains a separate coding-grant slice.
These are sizing estimates, not measured future diffs.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
