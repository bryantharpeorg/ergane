> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Recovery authority — checked existing choices and proposed action matrix

Checked 2026-09-20 against
`7cfa628139718fe79b13624b1f157d01c166c994`. Read with the release
[policy proposal](../../docs/operator-release-2026-09-19/policy-reconciliation.md)
and [decision register](../../docs/operator-release-2026-09-19/decisions.md).
This is a planning matrix, not permission to act on current escalations.

## The existing ladder is not the recovery budget

`factory/verify/ladder.py` — `next_action` owns builder/verification progression.
`_attempts_spent` computes its attempt accounting; `grant_produces_work` asks
whether an explicit retry grant actually supplies work. `offered_choices` returns
`RETRY` only when it can execute, plus `KILL`, `PAUSE_EPIC` and `KILL_EPIC` as
ending choices. Those four choices are not an extensible supervisor-remedy
vocabulary.

`EXPIRED` is deliberately treated as an ending resolution by the old ladder.
Unknown/unoffered resolutions are not permissions to retry. In
`factory/workgraph/workflow.py`, `_refuse_unoffered` preserves the actual offered
choice check. A new hold must not be implemented by sending a made-up old button,
relabelling a kill as retry, or pressing `PAUSE_EPIC` and thereby stopping unrelated
approved work.

`factory/escalation/workflow.py` owns a decision correlation id, durable timer,
signals and settlement activities. Its guarded store update arbitrates answer
versus expiry. It settles undelivered decisions immediately under the old policy.
196 must deliberately version the new hold behavior while preserving those
arbitration and replay properties. A new reply channel cannot become a second
authority that writes a competing decision outcome.

## Proposed action matrix for the next authority interview

“Candidate for delegation” means the accepted work-scoped direction supports
refining this action; Q04 must still settle the exact allowed set. Existing
ordinary factory behavior retains its own policy and accounting.

| Operation | Current intent classification | Evidence/boundary required in the final contract |
| --- | --- | --- |
| Read current status, consume a completed owned result, reconcile a missed event | Observation; no recovery grant needed | Exact target/run/operation identity, bounded current read, no effect hidden in a resolver or status operation.162/193 own quiet handling. |
| Retry an interrupted status read or notification delivery | Infrastructure observation/delivery retry, not a failed recovery | Bounded one-owner retry, stable event/decision id and honest delivery state; never refresh the work-recovery budget. |
| Retry pending review after a transport failure |194 owns same-candidate review lifecycle; candidate for automatic execution under that contract | Frozen target/candidate/criteria/gate evidence and reviewer route, one retry owner, no builder launch solely for review outage. Q05 settles timing. |
| Isolated recovery of a confirmed looping, crashed or wedged agent | Accepted D19/D22 for operator agents and factory work agents, within the per-cause allowance and mandate | Qualified owning interface for each role, fresh identity, preserved useful work, confirmed old execution stop and no effect on other work or duplicate execution; exact outcome predicate and failure accounting. Frozen factory routes remain unchanged. |
| Resume a preserved attempt after a work-scoped transient problem | Candidate for delegation | Same accepted scope and pinned route; prove the prior execution stopped or reconcile an uncertain result. No blind redispatch after a timeout. |
| Grant another builder attempt or change a rung/model | Existing ladder/operator-grant policy; no blanket supervisor grant | `offered_choices`/remaining-work logic remains authoritative. Two recovery failures cannot be translated into two new builder attempts or a route switch. |
| Run normal gated landing and attestation for approved batch work | Accepted batch completion scope under D05 | Use normal factory/merge-queue/attestation paths and recorded evidence. New ready specs, promotion, deployment and publication are outside that batch grant. |
| Switch the operator agent/supervisor subscription route after outage | Accepted D10;197 owns the transition | Only configured operator-role subscriptions, durable/in-doubt action reconciliation, no paid fallback and no builder/judge switch. |
| Restart a shared service, install a tool or modify credential configuration | Reserved operator decision under D07 | No inferred authority from a failing launch receipt or a memory lesson. Preserve existing ordinary credential lifecycle behavior; do not confuse it with new host administration. |
| Change product intent, weaken a gate, discard useful work or override unknown authority | Reserved operator decision | Current evidence, concrete options and affected scope. A model proposal or remembered preference cannot grant it. |
| Hold affected work after the recovery limit | Accepted D08; new explicit policy required | Durable affected-work hold and pending decision; preserve useful work and unrelated eligibility. Missing delivery/reply must not invoke old expiry-to-kill behavior. |

This table is deliberately not an all-purpose action runner. Each enabled action
needs an existing or explicitly implemented owning boundary, exact preconditions,
effect identity, completion evidence, crash reconciliation and a failure outcome.

## Incident and action identity requirements

Bind incident state to the actual target, batch/mandate generation, workflow/run
and still-blocked operation. Bind each attempted remedy to that incident and a
stable intent id. Record proposed, authorized, started, observed-completed,
failed and outcome-unknown separately; the final schema may use different names
but must preserve these distinctions.

An outcome-unknown action cannot be retried just because the supervisor restarted
or changed provider. First reconcile its actual owning system. If duplicate
execution cannot be excluded, preserve the hold and request the operator's
decision with that uncertainty. Provider failover must not reset the incident,
manufacture a new action id or turn prior success into another effect.

D16 fixes the reset boundary: only evidence of passing the blocked step resets
the failed-recovery count. The selected remedy returning success, a fresh
heartbeat, output or partial progress is insufficient. D18 now gives each
distinct cause its own two-failure allowance within the same blocked step.
Retain all prior cause counts until the step is passed. A different error label
does not itself prove a new cause; define matching from the observed evidence.

The final failure definition must distinguish at least: remedy rejected before
execution, remedy executed and failed, remedy completed but work stayed blocked,
uncertain effect, notification failure and a new problem after crossing the
blocked step. Choose the user-visible counting behavior explicitly; do not let
exception classes accidentally decide how many attempts the operator granted.

D20 now settles one boundary: confirmed temporary inability to start a remedy
does not consume its failure allowance. It enters a separately bounded startup
wait. This requires proof of non-execution; an acknowledgement loss stays
outcome-unknown and must be reconciled before another effect. D21 sets five
minutes before operator attention; do not substitute the builder ladder or
reviewer timeout, or reset the window on each failed check.

## Work preservation and quiet uncertainty

`factory/workgraph/workflow.py` — `_close_out` and the worktree salvage boundary
already preserve output before cleanup. Recovery must preserve uncommitted and
untracked useful work as well as committed output; an inability to preserve or
fence must be visible rather than reported as a successful restart.

193 distinguishes a demonstrated loop from inconclusive quiet work. D17 keeps
the latter running and monitored until its agreed kind-specific wait limit, then
asks the operator. Neither the detector nor this matrix introduces a silence-only
kill. A positive loop diagnosis still needs authority for its particular remedy.

## Cases required at real callers

- A duplicated/stale/wrong-target reply cannot authorize a new effect. The same
  valid reply through CLI, Telegram or the eventual LAN surface settles once.
- Crash after an external success but before outcome persistence: reconcile
  before any second action. Include provider failover during the uncertainty.
- A retry choice which cannot grant actual work is not offered or executed;
  preserve the existing ladder boundary rather than resetting its budget.
- A held node does not become a paused epic; independent approved work continues
  subject to real dependencies, shared resources and credential ownership.
- Old expiration/undelivered histories replay with old outcomes. New hold-policy
  cases preserve the decision and work across delivery failure and host restart.
- A partial salvage or uncertain process fence produces a clear unresolved
  outcome, never a successful recovery receipt.
- The remedy command succeeds but the original loop resumes: retain the failed
  recovery history. Only the declared blocked-step predicate can reset it.
- A model, event payload or retained memory proposes broader authority: the
  deterministic policy refuses it without performing the proposed action.

Q02 is resolved by D18 and Q04a by D19's isolated, work-preserving agent restart.
Q04b is resolved by D20: a confirmed unstarted remedy waits within its own bound
without consuming a failed recovery. D21 fixes that window at five minutes;
D22 extends isolated recovery to both agent roles and all three confirmed failure
classes. Other Q04
decisions and Q06 still constrain the action/stop contract. Research
has reduced the mechanism questions; it does not replace those product answers.
