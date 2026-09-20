> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Operator provider transition contract

Accepted D10/D37/D38, with D36 as an independent operator agent pause. This contract
belongs to spec197; 192 owns the actual official-client launch/session interface,
195 supplies capability evidence and 162 supplies durable authority/effect ids.

## Selection and return policy

A session starts with its explicitly selected configured provider and may use
only configured, currently qualified operator-role subscription alternatives.
“Logged in” is insufficient proof of the selected billing route; preserve the
checked authentication constraints in research.md. Unknown eligibility is not
usable. Do not perform a model request merely to probe availability.

On confirmed provider limit/outage, select the next usable configured alternative
through a deterministic order stored in the common launch policy. Never invent
a paid API route, switch the builder/judge or change a model behind a frozen
factory persona. Capture selection source and actual availability evidence.

After a successful switch, remain on the working fallback for this session.
Preferred-provider recovery alone causes no switch, restart or native-session
migration. A new session reevaluates its declared preference; an explicit switch
is a new guarded action. This avoids provider recovery producing repeated
interruptions or destroying useful native conversation continuity.

## Preserve one owned execution

Before replacing an owned provider execution, reconcile any existing effect
under the same journal/mandate/work generation. Establish that the old native
turn/process stopped or that its terminal result is known. A timeout, lost
connection or changed provider name is not a fence. If it cannot be proved,
preserve work and the uncertain outcome rather than starting competing agents.

A provider's native conversation id is local to that provider/host/project.
A different provider receives a fresh native session with the compact scoped
brief and retrievable visible-history references; it cannot reuse hidden state
or inherit another provider's session id. Same-provider reconnect uses the exact
qualified native id, never a global “last session”.

The transition preserves pending decisions, recovery-cause counts, consumed extra
coding grants and source provenance. No repeated action is authorized merely
because the receiving agent sees its task again.

## All operator providers unavailable

Record the unavailable state and emit one actionable alert for that transition.
The alert names affected operator roles and available deterministic monitoring;
do not suggest that every factory builder stopped if it did not.

D38 permits automatic continuation after a provider becomes qualified and usable.
Use bounded deterministic readiness checks, honoring known provider retry-after
information and existing limits. Do not spend model calls during unchanged
unavailability or repeatedly send the same alert. A changing material condition
may update its existing event identity; honest delivery gaps remain visible.

Before resumption, recheck current authority, exact work generation, old execution
fence and all independent holds. A stopped batch, expired non-admitted work,
paused review, exhausted recovery cause or D36 memory pause remains blocked.
The all-providers-unavailable event does not require an extra operator reply by
itself; it also cannot answer any other pending decision.

## Required proof in the final trio

- Confirmed outage with one eligible fallback: one fenced switch, preserved
  brief/history and exact provider-native session identities.
- Busy exclusive credential owner or unknown billing route: no false outage
  classification, paid fallback or mutation of shared login/configuration.
- Preferred provider returns mid-session: zero automatic switch-back calls.
- Both providers unavailable through many checks: one logical alert, zero model
  probe calls and continued deterministic observations where available.
- Provider recovery before/after host restart: one current authorized resume,
  with no duplicate execution and no reset of another hold or counter.
- Hindsight-pause versus provider-pause: availability clears only the latter.
- Stale availability evidence, mixed host/session identity and lost final result:
  explicit uncertainty rather than an invented usable route or successful stop.

Version provider policy and session records; replay retains the policy already
captured. Real client qualification belongs in 199 after implementation. Neither
this document nor fake protocol fixtures prove actual account entitlement or
native-client steering support.
