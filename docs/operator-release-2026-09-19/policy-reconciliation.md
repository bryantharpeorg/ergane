# 0.7 policy reconciliation for refinement

**Draft release proposal, 2026-09-20. Not an active standards amendment or live
authorization.** Accepted intent is recorded in [decisions.md](decisions.md).
This document makes the required changes reviewable before implementation; it
does not edit the constitution or the immutable decision log.

## The behavior which needs to change

The current constitution VI says: “Escalations that expire default to kill, but
only after salvage.” The existing `factory/escalation/workflow.py` also applies
its fail-safe immediately when delivery fails. That behavior cannot implement
D08's hold after the bounded supervisor-recovery limit.

The new contract covers explicitly versioned recovery, review and Operator-agent
memory holds. Their scopes differ: recovery holds affected work, review pauses
that candidate's retries, and a memory outage pauses all affected Operator-agent
work. It must not reinterpret legacy escalation kinds, already compiled epics or
operator stop commands. Spec208 owns common policy/settlement;162 owns mandate
lifecycle,192 owns the memory pause and194 owns the pending-review consumer.

## Proposed normative changes for the implementation package

These are the reviewed replacement/additional words for208-US1, not active
standards. The accompanying [proposed patch](proposed-standards.patch) includes
the exact baseline change and a prospective D-060 entry. If that identifier or
the affected standards change before implementation, reconcile against the new
source instead of applying stale text or editing an existing decision.

### Constitution IV — bounded supervisor interpretation

Preserve the existing deterministic orchestration requirement. Add:

> A designated supervisor activity may interpret a bounded evidence packet and
> propose an action under an explicit operator mandate. A proposal cannot grant
> authority, change its own policy or execute an orchestration decision. Pure
> policy evaluation must validate current evidence, scope, remaining limits and
> authority before an existing action boundary performs any effect. Invalid,
> unavailable or ambiguous proposals authorize no effect.

This implements D03/D07 without making the supervisor a second scheduler or
turning model text into Temporal control flow. It does not widen builder or judge
roles, relax attribution, introduce an unapproved dependency or authorize paid
fallback. D19/D22 and D32 settle the delegated product direction; the recovery packages' trios binds each exact action to fresh evidence and the actual owning caller.

### Constitution VI — preserve work at the recovery boundary

Keep salvage on every actual termination path. Replace the unconditional
escalation-expiry sentence with the following scoped contract:

> Escalation behavior is declared and versioned when the decision is created.
> Existing escalation policies retain their recorded expiry behavior. An
> explicitly declared hold policy preserves its affected work awaiting the
> operator's decision: exhausted delegated recovery holds that work, paused
> independent review stops that candidate's retries, and unavailable required
> memory pauses the affected Operator-agent work. Missing delivery, elapsed
> notification time, an absent reply and recovery of an external service do not
> resolve these holds or authorize killing or discarding preserved work.
> Unaffected approved work remains eligible under its existing dependencies,
> holds and resource constraints. Attention on still-running inconclusive work
> is not itself a hold or an execution deadline. Explicit stop still revokes
> continuation, and an actual termination still salvages before cleanup.

“Unrelated” cannot mean work sharing the failed resource, the same exclusive
credential owner, or an unmet dependency. The implementation must show the
blocker accurately rather than claim continued throughput in those cases.

D28's explicit stop revokes continuation and safely stops owned work with
preservation. D29's optional deadline closes new story admission while admitted
stories may finish verification/landing under existing hold/reply requirements.
Neither behavior equates a notification attention limit with an execution deadline.

## Boundaries already settled

- Two failed supervisor recoveries are separate from builder ladder attempts.
  Reset only after crossing the blocked step (D06/D16). A restart, new output or
  partial progress cannot reset the count. D18 gives distinct causes within
  that step their own two-failure allowances; prior cause history remains.
- Inconclusive stall checks keep work running and monitored until the agreed
  per-kind wait limit (D17). Silence alone is not permission to terminate.
  D23 respects a known operation deadline, or asks after ten minutes of uncertainty
  if none is known.207 freezes the common configuration and persists the original
  uncertainty clock; repeated output or reconnect cannot reset it.
- Recovery preserves useful work and is scoped to the affected work. Shared
  services, installation, credential changes, product changes, discarding work
  and unknown authority remain operator decisions (D07).
- Operator agents and factory work agents with confirmed loops, crashes or
  wedges may be recovered automatically within their per-cause allowance after
  preservation and isolation checks (D19/D22). Prove the old execution
  stopped before replacement; the grant does not cover shared-service restart.
- A confirmed unstarted remedy enters a five-minute quiet startup wait before
  requesting operator attention, without consuming a failed-recovery allowance
  (D20/D21). Lost acknowledgement is not proof of
  non-execution; reconcile uncertain effects before retrying.
- The initial decision/reply channel is Telegram, with decision-bound replies
  and an outcome report (D09). A delivery retry cannot become a recovery attempt
  or an implicit decision.
- Automatic subscription failover is for the operator agent/supervisor only. Frozen
  builder/judge routes and evidence identity are preserved (D10).
- Memory is scoped evidence with provenance and correction history; it cannot
  grant authority or become a binding rule merely by being retained (D11/D12).

## Existing-spec reconciliation

| Existing contract | Required final treatment | Owner |
| --- | --- | --- |
| Old 162 requires a deadline and rejects an absent one | The rewritten trio permits no deadline; D28 safe stop and D29 deadline drain have distinct acceptance/race cases. | 162 |
| 162 assigns scheduled ticks to desktop/Claude client bindings | Host owner survives client closure. Clients attach; Temporal remains the only factory scheduler. Preserve honest unavailable client capabilities. | 162/192 |
| 162 prohibits every escalation decision | Replace the blanket restriction only with the exact delegated/reserved matrix accepted under Q04. Do not let a general “away” switch answer arbitrary escalation buttons. | 196 with162 integration |
| 162 prohibits unattended memory retention | Replace only with192's accepted scoped retention/provenance contract; current conversation memory never grants execution authority. | 192 with162 integration |
| Existing escalation delivery/expiry can select the fail-safe | New hold-policy decisions preserve affected work when delivery/reply is absent. Old policy histories keep their prior semantics. | 196 |
| Existing reviewer transport failure can flow through legacy completion behavior | D25–D27: fifteen-minute quiet retry, then pause until reply; same candidate and unchanged unexpired gate evidence. The 194 trio owns actual caller integration. | 194 |

These are future contract changes. Preserve the old assertions as compatibility
tests where their policy still applies; replace only assertions governing the
new policy. A failing old test is not automatically obsolete, and an old test
name does not override a newly accepted requirement.198 owns recording the
disposition and evidence for each replacement.

## Required compatibility and negative evidence

1. Replay a history created under the old policy: identical command sequence,
   deadline and expiry result; no retroactive hold or new authorization.
2. Create a new hold-policy decision, lose Telegram delivery, restart the host,
   and pass the old expiry interval: work and decision remain preserved, with
   accurate delivery status and no kill effect.
3. Deliver the same reply twice, replay after a crash, and race a reply with stop:
   at most one authorized effect, durable outcome and no duplicate notification.
   D28 revocation prevents new effects; D29 deadline drain retains only admitted
   story authority. Exercise both, including pending review.
4. Exhaust recovery for one node while an independent approved node can run:
   the first is held and the second proceeds; a dependent or shared-resource
   node correctly waits with the actual reason.
5. Feed a forged/stale/memory-derived authority claim or an out-of-scope model
   proposal: no effect, no hidden expansion of the mandate, bounded explanation.
6. Restart a process or provider without crossing the blocked step: preserve
   every cause's failure count. Exercise two distinct causes with one failure
   each, recurrence of the first cause, and resetting only after passing the step.
7. Observe quiet work with inconclusive checks: preserve the running process,
   monitor without repeated model turns, and surface one actionable decision
   when its agreed wait limit is reached.

Use actual policy/action/store/workflow callers with failing effect fakes and
Temporal replay fixtures. Helper-only tests cannot prove these boundaries.
Rollout must first deploy compatible readers/activities, then enable the new
policy only for new mandates/executions. Rollback disables further new-policy
actions while retaining ownership, holds, decisions and evidence; it must not
reinterpret held work as an expired legacy kill. Exact deployment/drain barriers
belong in the final release DAG.

## Adoption and activation

208-US1 implements the exact prospective standards change and immutable append;
208-US2 implements versioned holds;194 implements the production review consumer;216 owns final registration and activation.
The integration contract and final DAG order their shared sources and activation.
Earlier epics may land additive, disabled support. Bounded supervisor model
interpretation and new recovery/hold behavior require the amended standards and
compatible consumer/worker capability before activation. Ordinary observation
does not gain recovery authority in the meantime.

The accepted release direction authorizes preparing these concrete documents.
It does not authorize this planning session to amend active standards or run the
new policy on live work.
