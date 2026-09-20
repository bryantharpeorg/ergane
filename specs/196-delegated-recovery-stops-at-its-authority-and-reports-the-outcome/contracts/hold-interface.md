> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Proposed shared hold/decision interface for 0.7

Planning contract owned by spec196 and consumed by spec194. This proposes future
code; it is not an installed API or authority to answer a live escalation.
Accepted basis: D08/D09/D20/D21, D25/D26, D28/D29, D35/D36 and D40.
Reconciled with196's US2 and194's consumer plan;162 owns the shared
[batch stop/deadline contract](../../162-away-mode-has-one-owner-and-an-explicit-policy/contracts/batch-stop.md).

## Ownership and identity

Use the existing escalation service/store's guarded settlement boundary and its
delivery routing. Add versioned hold behavior there, preserving legacy choice
and expiry behavior. Do not implement a second decision inbox in review storage.
Temporal remains the authority for workflow continuation; database projections
and notification callbacks cannot directly invoke a recovery or scorer.

A hold key contains canonical target, owning workflow/run, work/node identity,
mandate generation when present, consumer kind, consumer identity/generation and
policy version. A consumer generation is a specific review binding or recovery
incident, never a free-text error label. Evidence is an immutable redacted
reference, not a prompt, credential or arbitrary executable action.

For a live hold generation, repeated creation returns the same hold and pending
decision. Different evidence may append an observation but does not create a
second permission or reset its clock. Concurrent creators use guarded recording.

## Consumer protocol

1. The consumer records its work as waiting, including the exact preserved-work
   reference, whether an old action is in doubt, and the authority generation.
2. It requests a hold with typed reason, bounded evidence references and the
   closed actions that its policy actually permits. Unknown action kinds refuse;
   registered capability does not itself grant permission.
3. The service persists the hold and decision before delivery and returns their
   ids. Delivery failure changes delivery status, not the work's held state.
4. CLI, Telegram and the core LAN surface submit the same decision-bound reply
   envelope: decision id, hold generation, selected offered action and source
   identity. Channel adapters do not execute effects or manufacture authority.
5. Guarded settlement records a reply once. The consumer reconciles any previous
   effect and rechecks current mandate, exact work generation and prerequisites
   before executing the permitted action. A reply is not proof that these still
   hold. Refusal or in-doubt execution leaves work preserved and visible.
6. Report the actual outcome on the same decision history. Redelivery or a lost
   acknowledgement cannot authorize another execution.

## New hold policies

- `recovery-exhausted-v1`: per-cause recovery limit reached; holds affected work,
  preserves unrelated eligibility and does not expire into a kill.
- `recovery-start-unavailable-v1`: five-minute startup window exhausted with
  confirmed non-execution; retains the unspent recovery allowance and requests
  attention. No background fresh window arises from a reconnect.
- `review-paused-v1`: fifteen-minute review outage window exhausted; no further
  review retries before the explicit reply. `resume_review` is a consumer action
  scoped to the exact candidate binding; it is not a builder RETRY or route change.
  `keep_held` records the operator's choice to leave work paused; it does not
  secretly schedule a retry. A later explicit resume must use a current guarded
  decision/action request rather than replay the old reply.
- `operator-memory-paused-v1`:192's existing task-specific pause, with
  `retry_memory`, `proceed_with_local_context` and `keep_paused` only as offered
  by that consumer. It pauses all affected Operator-agent work and descendants;
  independent approved factory batches and deterministic monitoring retain
  their own authority. Memory/provider recovery is not a reply.
- `uncertainty-attention-v1`:193's still-running inconclusive operation, with
  typed attention status. Creating or delivering it does not pause or kill work.
  A newly received explicit stop follows its normal owner and preservation path.

The same review hold kind can carry an immediate-attention reason for a known
nonretryable readiness failure or exhausted semantic-review ambiguity. Report the
actual reason; do not pretend a fifteen-minute outage occurred. No such reason
permits approval without a matching independent PASS. The registered review
consumer defines which continuation its explicit offered resume action permits.

These policies have no elapsed-time default that executes a remedy or discards
work. D28's explicit batch stop revokes affected continuation authority, safely
stops owned execution and preserves the held work. An old decision reply cannot
undo that revocation. D29's optional deadline only stops new story admission:
already-admitted stories may finish, with their existing holds/reply requirements
unchanged. Deadline expiry is neither an automatic reply nor permission to start
another story. Preserve the admitted set, mandate generation and both behaviors
across restart; explicit stop during draining still revokes continuation.

Review state remains in 194's lifecycle; incident/cause counts remain in 196's
recovery lifecycle. This common interface owns the permission/hold decision,
not another copy of either consumer's candidate, verdict or retry counter.

## Fresh batch approval and preserved holds

D40 keeps the logical batch and approved-work identities.162-US10 creates a
new mandate generation after checking the exact remaining scope, old execution
fence and preserved candidate. For a closed epic it creates a linked immutable
continuation, retaining the old run and consumer lineage. Existing pending holds
are explicitly rebound to that continuation with an appended generation change;
their human decision is still pending. Old reply tokens are invalidated and the
current channels expose the same logical hold with its new guarded generation.
A crash midway leaves a visible rebind in progress and permits no effect.

An already settled `keep_held` choice stays held. Resume requires a new explicit
offered action against the current generation; reusing the old answer is invalid.
Fresh batch approval is neither `resume_review` nor an extra recovery/coding grant.
194 rechecks candidate/input freshness before reusing tests; a still-valid actual
PASS may be reconciled under fresh authority, but provider recovery alone cannot
settle an unresolved paused-review decision. No old result or approval is copied
to another candidate or target.

## Required negative evidence

- Same local ids on different targets cannot share a hold or reply.
- Duplicate creation, notification, reply or outcome acknowledgement has one
  logical effect; changed authority/work generation rejects stale replies.
- Historical escalation timeout and undelivered outcomes replay unchanged.
- New holds survive delivery failure, client closure, host restart and a long
  unanswered interval without old expiry-to-kill or automatic retries.
- An authorized reply with uncertain prior execution cannot start a replacement
  until the owning consumer proves its fence or reconciles the outcome.
- A held node is not an epic-wide pause; actual dependencies and resource owners
  still constrain unrelated work. No fictitious capacity is claimed.
- The service never chooses an offered action on the operator's behalf, and a
  notification payload or memory record cannot widen the action registry.
