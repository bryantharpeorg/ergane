# Implementation Plan: Preserved factory-agent recovery

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US3 | Factory-agent recovery preserves work and the original coding contract |

Required landed packages:

- [124: Workflow events and isolated webhooks](../124-the-factory-emits-what-it-just-did/spec.md).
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
| US1 | New `factory/supervision/factory_recovery.py`; actual `factory/workgraph/workflow.py`, `models.py`, `adapter.py`, `factory/activities/agent_activities.py`; preservation boundary extensions if needed | `tests/test_210_us1_factory_recovery.py`; actual owned agent/worktree/receipt path |

## US1: factory recovery without another coding allowance

Extend the actual agent execution contract with a versioned supervised-recovery
handoff. Do not feed recovery interruption into the old terminal kill/close-out
path and then recreate a clean worktree. Use the original approved story,
candidate/worktree, attempt identity and frozen route.

Before replacement, ask the owning adapter to quiesce/stop the exact process
group, await its real terminal/teardown fence, then preserve tracked/untracked
useful work and relevant declared artifacts through the current salvage
boundary. Record the resulting tree/ref and any failures before cleanup.
No blind git reset, worktree removal or shared process kill. Exclude credentials/
ephemeral homes under existing rules; ignored secrets are not 'useful work' to
force into git. If preservation is incomplete or execution still uncertain,
leave the original material in place and hold.

A supervised restart is a new **physical invocation within the interrupted
coding attempt**, not another builder allowance. Add explicit invocation/
recovery-generation identity and attribution while preserving original attempt/
rung/route and original deadline. Do not overwrite immutable launch records or
pretend a second process used the same invocation id. Preserve launch count
versus charged attempt semantics in189. If ordinary attempt budget/deadline
already ended, follow its ordinary terminal/verification policy; recovery cannot
buy more time or synthesize another rung.

Workflow/activity handoff distinguishes recovery-requested interruption from
explicit operator stop, timeout, normal failure and completed candidate.
Pass exact recovery intent/fence and preserved-work reference through the
versioned agent activity payload/result. Existing histories default to legacy
behavior. Actual gates and independent review still run on the resulting exact
candidate through normal paths.194 later integrates its separate pending review.

Temporary confirmed non-start retries use5/15/30/60-second bounded delays within
the original300-second window, with one durable owner and no implicit Temporal
physical-launch retry. At the window boundary ask once and hold. A later explicit
reply can authorize retry under a new reply-bound startup window without erasing
past failed-recovery history. Uncertain launch is reconciled first.

Observe the declared blocked-step predicate or positive repeated failure.
Charge one failure idempotently when justified, not on each repeated symptom.
After two, hold only the affected work. Remove held execution from active slot/
credential leases only after actual teardown; do not claim unrelated throughput
when it shares a still-busy resource. Update scheduling wakeups so a held node
does not freeze otherwise-eligible work or spin at zero delay.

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
US1 40–55KiB, 215-US1 30–45KiB, 214-US1 30–45KiB, 211-US1 30–45KiB, 196-US7 35–50KiB.
Review actual diffs against the configured bound and split by caller where
needed; never drop preservation/replay controls to fit.

This prospective plan does not itself edit active standards, alter services,
dispatch work, answer a current decision, change credentials or authorize
publication. Actual factory implementation/activation follows the release plan.

213-US1 implementation plus compact proof is estimated at30–45KiB; it owns the
interpretation transport wrapper so 214-US1 remains a separate coding-grant slice.
These are sizing estimates, not measured future diffs.

## Detector boundary needed by this package

207 supplies typed, qualified assessment/cause evidence. Tests drive that real
projection/rule result through the actual factory recovery caller.193 later
wires continuous observation and must land after this package because both
change factory/workgraph/adapter.py and workflow.py. Automatic host recovery
remains unregistered until196 joins the completed detector and action consumers.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
