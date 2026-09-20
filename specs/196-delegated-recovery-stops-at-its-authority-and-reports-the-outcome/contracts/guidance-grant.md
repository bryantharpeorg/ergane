> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Proposed guidance-qualified extra coding attempt

Accepted D32 (2026-09-20): allow one extra coding attempt only when Ergane
provides new, relevant guidance addressing the latest failure. This is a
spec196 implementation contract, not permission to answer a current escalation.

## Scope and qualifying evidence

The normal ladder runs first. When it has no further coding work available,
the supervisor may propose one additional attempt with a retained guidance
record. Bind it to the canonical target, batch/mandate, approved story work
generation, exact failed attempt/candidate and failure evidence.

The record states:
- What failed, with current evidence references.
- The new answer, diagnostic guidance or extra context and why it addresses that
  failure, with its provenance and factual-versus-hypothesis status.
- How it differs from context already supplied to the failed attempt; repeating
  the failure, “try again”, reformatting advice or changing a provider is not new.
- What observation the next attempt should use to judge the proposed remedy.
- What current authority and preservation conditions permit this attempt.

A hypothesis may remain a labelled hypothesis; it cannot invent a fact, resolve
product ambiguity, alter acceptance criteria, weaken tests or become authority.
A bounded interpretation activity may propose guidance. Deterministic policy
checks the closed grant envelope, exact failure/work binding, evidence presence,
novel contribution identity, authority, remaining grant and actual ladder
eligibility. If relevance/novelty cannot be supported by the recorded evidence,
request the operator's decision instead of manufacturing qualifying context.

## Distinct grant, not a forged operator reply

Current source in factory/verify/ladder.py counts escalation resolutions as
grants; each RETRY adds one attempt, and grant_produces_work checks next_action
with one more grant. Current workflow record.escalations means answered operator
decisions. Do not append a fake operator RETRY to obtain this new behavior.

Add a versioned typed delegated-grant input/lifecycle with explicit source and
guidance identity. Feed its validated count into the same ladder calculation
and actual builder caller. Retain explicit human escalation provenance and old
payload/replay behavior. The implementation must prove a real extra attempt
would be available before offering/executing it; terminal stop, rejected work,
route restrictions and unrelated ladder limits remain authoritative.

Do not autonomously settle an already-open operator hold to spend this grant.
Evaluate the permitted grant at the exhausted-ladder boundary before creating
a new human decision. Existing unanswered holds, exhausted recovery-cause holds
and stopped mandates require their existing operator action.

## Once means once for the same approved story work

Record reservation/authorization before dispatch, with an idempotent grant id.
Consume the one credit when its physical coding attempt starts under existing
launch accounting. Confirmed non-execution, outcome-unknown and executed failure
stay distinct; an unknown launch cannot start a competing attempt. Existing
bounded launch/refusal handling still applies and creates no additional credit.

Retain grant state across client/worker/provider restart, batch amendment,
deadline drain, resume and redispatch of the same approved work. A fresh workflow
id alone cannot mint another extra attempt. New context after that attempt fails
does not replenish it: preserve the work and ask the operator with the actual
attempted guidance and outcome. Starting genuinely new approved work requires
its own explicit scope identity, not relabelling the failed story.

This credit is independent of 196's two failed recoveries per cause. Neither
count can buy, erase or reset the other. Passing a blocked step resets the
applicable recovery counter under D16, not an already-spent coding grant.
Frozen builder/judge routes, normal gates and independent review remain required.

## Required proof in the final 196 trio

- Fresh relevant guidance reaches the actual assembled extra-attempt prompt,
  with exact failure/guidance provenance and one physical builder launch.
- No new guidance, repeated context, wrong-target/stale failure or unsupported
  claim produces a grant or a synthetic operator reply.
- One guidance-qualified attempt fails; later guidance/restarts do not grant
  another. The operator receives one useful decision with preserved work.
- Crash before/after authorization and before/after physical launch: reconcile
  exact intent/outcome without duplicated execution or lost consumed credit.
- A paused review, recovery hold, explicit stop or material scope conflict
  cannot be bypassed by this credit. Deadline drain permits only admitted work.
- Legacy ladder fixtures replay unchanged, including offered-choice validation,
  pre-agent failures and terminal escalation decisions.
