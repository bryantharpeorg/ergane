---
state: draft
depends_on_landed: []
fixes:
- ladder/operator-question-consumes-an-attempt
---

# Subscription builders run without launch friction

## Scope and authority

The Operator logged these limitations on 2026-10-12 as known problems to fix
eventually. On 2026-10-13 the Operator scoped **US1 only** for 0.8, with
D-075: a launch that resumes a node after an answered operator question is
recorded on the subscription launch allowance but does not spend a slot.

D-075 interprets D-061 and constitution Principle XI; it does not amend
them. A resume after an answered question continues the producing attempt
that asked it. That is how the ladder already counts it (008, 167). Every
other launch stays charged, including recovery launches, the attempt after an
expired question, and launch retries of any launch but the answer's own. The allowance's limit of three is
unchanged.

The other two problems the Operator logged are recorded below under
**Deferred**, with no story headings, so they cannot compile into nodes.
Both need a Principle XI amendment first, and amending it is the Operator's.

## What happened

**235-US1, 2026-10-12.** Attempts 1–3 spent all three allowance slots. The
closer then asked a scope question, and the Operator approved it. Delivering
the answer needed a fourth launch. `reserve_launch` refused it twice
("launch allowance exhausted"), so the node ended `AGENT_LAUNCH_FAILED` and
the approved answer never reached an agent. The epic had to be restarted,
with the approval re-landed as a planning PR (#824).

Reading the code on 2026-10-13 showed a second defect behind the first. The
workflow clears the operator's answer as soon as it assembles the prompt
that carries it. A launch that fails before the agent starts is retried by a
new pass of the attempt loop (167), and that pass assembles its prompt
without the answer. So even an admitted retry would have reached the agent
without the Operator's approval.

`build status` showed the attempt number moving 3→5 on 235 and 1→2 on 251.
That is the launch count. The ladder's own count, `ladder_ordinal`, is on
the node's record but not on its status, so the two counters look like one.

The finding `ladder/operator-question-consumes-an-attempt` (2026-09-03) is
the same shape on the attempt number: a node that obeyed a stop-and-ask
moved to attempt 2 with nothing recorded. 167 has since kept the ladder
ordinal still across a question. The allowance is the counter that still
charges it.

## User Scenarios & Testing

### User Story 1 - An answered question does not spend a builder launch (Priority: P1)

As an Operator, when a subscription builder stops to ask me a question and I
answer it, the launch that carries my answer back to the node is recorded
on the allowance but does not use up one of its slots. A node that spent all
three slots and then asked a question can still receive my answer, and
`ergane build status` shows the ladder's count beside the launch count.

**Independent Test**: Reserve launches directly against a real allowance
file: three charged launches, then a resume naming an answered question, then
a redelivery of it, then a different invocation naming the same question,
then a launch naming none. Run a
scripted epic whose builder asks a question, once answered and once expired,
and read the launch contexts the workflow built and the rendered status line.

**Acceptance Scenarios**:

1. **Given** an allowance with all three slots reserved, **When** a launch names an answered operator question, **Then** it is admitted and recorded in the allowance's resume list with that question's id, its invocation and its session, and the three charged slots are unchanged.
2. **Given** that resume already recorded, **When** further launches name the same question, **Then** they are recorded uncharged until the question has as many resume rows as the allowance's `limit`, and refused after that. A launch that names no question is still refused as exhausted, exactly as `test_delivery_retries_questions_and_recovery_spend_the_same_cap` asserts today.
3. **Given** a scripted epic whose subscription builder asks a question that the Operator answers, **When** the next launch's context is built, **Then** it names that question's id. When that launch fails before the agent starts, the retry's prompt still carries the question and answer verbatim, and its context still names the question. **Given** the same epic with the question expiring instead, or a launch retry of any other launch, or a recovery launch, **Then** the context names no question, and the launch is charged.
4. **Given** an allowance file written before this change, **When** it is read, reserved against and rewritten, **Then** it is accepted and keeps its exact policy digest. A resume row with a missing or duplicate identity, one question id under two invocations, or an unknown top-level key is refused as damaged, and never resets or authorizes anything.
5. **Given** a node whose launch count and ladder count differ, **When** `ergane build status` renders it, **Then** the line shows both numbers.

## Functional Requirements

- **FR-001**: A launch whose context names an answered operator question MUST be admitted by `reserve_launch` without spending one of the allowance's slots, even when every slot is spent. It MUST be recorded durably before the child launches, in a resume list beside the charged slots, with the question's id and the launch's invocation and session identity.
- **FR-002**: Each answered question MUST admit at most as many resume launches as the allowance's `limit`. The workflow's existing launch-retry bound is the tighter limit in practice. No `(invocation, session)` identity MAY repeat across charged launches and resumes.
- **FR-003**: Every other launch MUST stay charged exactly as today, including a recovery or debugger launch, the attempt after an expired question, and a launch retry of any launch but the answer's own. The allowance's limit, owner binding, model, effort and target checks, and its never-refund rule, MUST NOT change.
- **FR-004**: The epic workflow MUST name the answered question in the launch context of the attempt that carries the answer, and in that launch's retries, and in no other. The answer, and the question it answers, MUST stay on the node's record until a launch carrying them starts an agent. A launch that fails before the agent starts MUST NOT consume them. Once an agent has started, they MUST be cleared, as today, so that a later question starts from a clean prompt.
- **FR-005**: An allowance file written before this change MUST still read, reserve and rewrite without changing its policy digest. Malformed resume state MUST be refused as damaged, as malformed charged state is today.
- **FR-006**: `epic_status` MUST carry each node's launch and ladder ordinals, with defaults, and the rendered node line MUST show both.

## Deferred

These two problems wait on a Principle XI amendment. They are kept here so
the next refinement starts from them, not from scratch.

**Ordinary dispatch needs a hand-armed per-epic allowance.** A
`route: subscription` Codex builder gets its owner lease only through
`launch_allowance` (`resolve_allowance_owner`). `build start` never sets an
owner, and nothing calls `set_builder_owner_provider`. So every ordinary epic
needs an Operator to issue an allowance and pin its token on the implementer,
closer and debugger personas before dispatch. The limit is capped at 3, and
the token is the policy's sha256, so a running epic's allowance cannot be
extended. Direction: the worker declares its owner from
`ERGANE_CODEX_OWNER_PATH`, ordinary dispatch takes its owner from there, the
ladder's dials become the only budget, and an explicit allowance stays
available as an opt-in cap for trials. Blocked by Principle XI's "Exhaustion
grants no fourth subscription attempt or permanent routing change".

**Subscription builders run one at a time.** Every builder leases the single
owner directory `codex-production`. A second builder gets BUSY and polls
every second, growing its history by about 500 events a minute
(`temporal/codex-owner-busy-poll-floods-history`). Direction: a pool of owner
directories, each its own login of the same account with its own
refresh-token chain; a waiter that backs off instead of polling every
second; and per-node HOME isolation kept. Open questions: whether today's
owner code accepts more than one directory, whether pool size is a worker
setting or follows from the directories present, and how provisioning
creates an extra login without the Operator's interactive credential
entering it.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```
