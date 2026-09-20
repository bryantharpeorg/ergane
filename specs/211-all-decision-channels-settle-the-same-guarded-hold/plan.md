# Implementation Plan: Guarded decisions across channels

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US6 | Telegram, CLI and LAN show one actionable question and its outcome |

Required landed packages:

- [203: CLI and LAN batch controls](../203-batch-controls-use-one-service-in-cli-and-lan/spec.md).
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
| US1 | Notify service/messages, CLI answer/escalations and ordinary LAN guarded decision service | `tests/test_211_us1_decisions.py`; real bridge/store/reply path with fake Telegram |

## US1: one decision across Telegram, CLI and LAN

Reuse existing `CallbackBridge`, message/callback builders, question/escalation
identity and guarded action services. Extend transport mapping to typed policy
actions without changing old callback formats/history. Telegram's64-byte callback
limit means a compact opaque decision/action token; full host/target/generation
binding remains in the server-side record. Authenticate configured responder,
never trust identity supplied in a web request body.

The brief includes affected work/current state, cause and evidence, failed
automatic actions/limits, preservation or uncertainty, requested choice,
consequences and recommendation. It must explain why existing authority cannot
finish this case. No raw transcript, secret, hidden reasoning or speculative
completion claim. CLI and ordinary LAN page render the same record/actions.

Notification delivery is separate from decision settlement, execution and
outcome. Persist delivery attempts/receipt and bounded retries with same id;
silence is not read acknowledgement. Unchanged hold generates no new notice or
model work. A material urgency/evidence/outcome change updates the same incident
history; new permission requires a current exact decision generation.

A valid reply is recorded once. The consumer's later actual succeeded/failed/
held/in-doubt outcome is sent on the same decision history, idempotently.
If the callback signal was delivered but acknowledgement lost, reconcile store/
workflow before retrying. Exercise competing Telegram/CLI/LAN answers, malformed
tokens, stale generation, unauthenticated sender, wrong target and unoffered
action through the real bridge/store boundary.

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
210-US1 40–55KiB, 215-US1 30–45KiB, 214-US1 30–45KiB, US1 30–45KiB, 196-US7 35–50KiB.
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
