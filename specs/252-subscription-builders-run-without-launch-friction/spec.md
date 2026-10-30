---
state: landed
depends_on_landed: []
fixes:
- ladder/operator-question-consumes-an-attempt
- temporal/codex-owner-busy-poll-floods-history
---

# Subscription builders run without launch friction

## Scope and authority

The Operator logged these limitations on 2026-10-12 as known problems to fix
eventually. On 2026-10-13 the Operator scoped **US1** for 0.8, with
D-075: a launch that resumes a node after an answered operator question is
recorded on the subscription launch allowance but does not spend a slot.

D-075 interprets D-061 and constitution Principle XI; it does not amend
them. A resume after an answered question continues the producing attempt
that asked it. That is how the ladder already counts it (008, 167). Every
other launch stays charged, including recovery launches, the attempt after an
expired question, and launch retries of any launch but the answer's own. The allowance's limit of three is
unchanged.

On 2026-10-14 the Operator approved D-077 (constitution 2.17.0). It amends
Principle XI: Codex/subscription is a standing builder route for the private
`bryantharpeorg/ergane`, through the dedicated credential owner the worker
declares. The verification ladder's dials are the budget, whatever model the
persona registry names. A per-epic launch allowance stays available as an
opt-in cap, and it is never required. D-077 supersedes D-061's trial and its
model pin. D-075, and so US1, still governs an allowance whenever one is armed.

On 2026-10-29 the Operator approved D-080 (constitution 2.19.0). The same
route also covers the organization-owned `bryantharpeorg/plate-solver`, which
is public and stays public. Its visibility is not checked, and its
organization ownership is. US2's target check admits both targets.

The same day the Operator asked for the closer and debugger to run
`gpt-6-astra` while the implementer stays on `gpt-6.1-sol`. Today that cannot
be dispatched. An allowance pins one model and one effort, an epic may name
only one allowance, and without an allowance no subscription builder gets an
owner. **US4** and **US2** remove that requirement. They are the precondition
for that registry change:

- **US4** makes the fenced credential handback bind to the owner the worker
  declares, instead of to an allowance. On its own it changes nothing in
  production, because no launch carries an owner without an allowance until
  US2 lands.
- **US2** makes ordinary dispatch take that owner from the worker, lease it
  per attempt and carry it into every subscription Codex launch. It refuses
  an allowance-free subscription Codex launch unless the epic's target is the
  organization-owned private `bryantharpeorg/ergane` or the
  organization-owned `bryantharpeorg/plate-solver` (D-080).

The Operator settled both questions this refinement raised on 2026-10-14. The
target binding is enforced in US2. The fallback to a login found on the worker
host is kept as it is, and is recorded below under **Known gap**.

The Operator added **US5** on 2026-10-14: a builder waiting for the busy owner
backs off instead of polling every second.

US4, US2 and US5 ride along under D-076, which sets 0.8's scope. Each ships in
0.8 only if it has landed when 0.8 is cut, and none of them holds the release.
A pool of several owners, which D-077 calls 252's US3, is not authorized. It
stays under **Deferred**, with no story heading, so it cannot compile into a
node.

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

**Every ordinary epic needs a hand-armed allowance.** Read from the code on
2026-10-14:

- `build start` and the roadmap never pass the epic an owner. The epic takes
  one only from an allowance pinned on its personas
  (`resolve_allowance_owner`).
- Without an owner, no subscription attempt is admitted to it, so its launch
  context carries no owner admission. The builder readiness check then reports
  the owner unavailable, and the launch is refused before the child starts.
- With an allowance, only launches whose persona names it carry the owner into
  the adapter, and only those run the fenced credential handback. A
  Codex/subscription persona in the same epic without the allowance is leased
  and passes readiness, but runs with no handback. A refresh token its child
  rotates is lost when the next launch re-seeds its home from the owner.
- An allowance pins one model and one effort, and `resolve_owner` refuses an
  epic that names two allowances. So one epic cannot run builders on two
  subscription models.

**A waiting builder floods its history.** Every builder leases the single
owner directory for its whole agent run. A second builder's admission answers
BUSY with a `retry_after_s` of 1.0, and the workflow sleeps exactly that long
before it asks again. Each round adds an activity, a timer and two workflow
tasks to the history. The finding `temporal/codex-owner-busy-poll-floods-history`
measured about 500 events a minute.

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

### User Story 4 - A subscription Codex launch hands back its credential without an allowance (Priority: P2)

As an Operator, every Codex/subscription launch that holds the worker's owner
lease returns its credential to that owner when it ends, whether or not an
allowance is armed. A refresh token the child rotated becomes the owner's next
generation, and the next launch starts from it. The binding is checked against
the owner the worker declares, not against an allowance's policy.

**Independent Test**: Run the real adapter over the stub Codex CLI with a real
owner directory, a real lease and the worker's two owner variables, and a
launch context that carries the owner admission and no allowance. Read the
owner's journal, its generations and the fixture's allowance file. Call the
resolver activity under `ActivityEnvironment` with each worker declaration.

**Acceptance Scenarios**:

1. **Given** a Codex/subscription launch context that carries a leased owner admission and no `launch_allowance`, and a fixture child that rotates its refresh token, **When** the adapter runs it to each fenced ending (completed, timeout, cancelled, agent error), **Then** a committed test asserts that the owner's journal reads `intent, committed`, that `generations/1/auth.json` carries the rotated token, that the owner's active lease is still held, and that the fixture's allowance file records no reservation.
2. **Given** that committed generation, **When** a second delivery of the same context runs with a new session and a fixture child that rotates nothing, **Then** a committed test asserts that the committed generations are `[1, 2]`, that `generations/2/auth.json` carries the first child's rotated token, and that the bootstrap source's bytes are unchanged.
3. **Given** the same context, **When** the fixture child's provider refuses it, or the adapter cannot prove the child's process group dead, **Then** a committed test asserts that the result reports the owner retained, that no new generation is committed, and that the active lease is still held, as for an allowance-bound launch.
4. **Given** a context with no allowance whose owner admission names another lease, whose worker no longer declares the owner, or whose agent is not Codex/subscription, **When** `run_agent_attempt` runs it, **Then** a committed test asserts that it is refused before the readiness check, credential discovery or any child, and that the adapter called directly refuses it before it discovers a credential.
5. **Given** worker environments that declare an admitted owner, an owner never admitted, neither variable, only one variable, and an admitted owner whose manifest names another owner, **When** `resolve_worker_codex_owner` runs under `ActivityEnvironment`, **Then** a committed test asserts, in that order, the owner's declaration at its manifest's generation, a declaration at generation 1, `None`, and a non-retryable `GRAPH_INVALID` error for each of the last two, and that no file under the owner root changed.
6. **Given** a launch context with no owner admission, and an allowance-bound launch context, **When** each runs, **Then** a committed test asserts that the first writes no owner journal, and the pasted run shows `tests/test_builder_launch_allowance.py` and `tests/test_builder_credential_lifecycle.py` passing unedited.

### User Story 2 - Ordinary dispatch takes its Codex owner from the worker (Priority: P2)

As an Operator, I start an epic whose personas route Codex through the
subscription, with `build start` or the roadmap and with no allowance armed,
and its builders run. The epic takes the owner the worker declares. Each
subscription Codex attempt leases it, carries it into its launch and hands its
credential back. Such a launch runs only against the organization-owned
private `bryantharpeorg/ergane` or the organization-owned
`bryantharpeorg/plate-solver`. The ladder's dials are the only budget. An
allowance I arm still caps the launches of the personas that name it.

**Independent Test**: Run scripted epics on the interpreter harness with the
real resolver, owner admission and release activities, and the real Codex
adapter over the stub CLI, as
`test_recorded_subscription_launch_uses_exact_owned_credential_and_finite_allowance`
does, with no allowance on any persona. Read each history, the launch contexts,
the owner directory and the status. Replay each history.

**Acceptance Scenarios**:

1. **Given** a two-node fixture epic whose implementer and debugger are Codex/subscription, with no allowance on any persona, and a worker environment that declares an admitted owner, **When** the epic runs to PASSED, **Then** a committed test asserts that the history schedules `resolve_worker_codex_owner` exactly once and before the first `admit_codex_owner`, that every subscription launch context carries that owner's admission with `owner_admission` `("owned", "admitted")`, its invocation identity and no `launch_allowance`, and that no active lease remains.
2. **Given** the same epic whose first fixture child rotates its refresh token, **When** the epic ends, **Then** a committed test asserts that the owner holds `generations/1` with that token and `generations/2` committed by the second node's launch, which was seeded from it, and that the bootstrap source is byte-identical.
3. **Given** a worker environment that declares only one owner variable, **When** the fixture epic starts, **Then** a committed test asserts that it fails before any `admit_codex_owner`, `issue_attempt_key` or `run_agent_attempt` is scheduled. **Given** a worker that declares neither variable, an epic whose only subscription persona is not Codex, or a gateway-only epic, **Then** the test asserts that no launch context carries an owner, as before, and that the gateway-only history schedules no resolver.
4. **Given** a fixture epic in which one Codex/subscription persona names an allowance and another does not, **When** both run, **Then** a committed test asserts that the history schedules `resolve_allowance_owner` and no `resolve_worker_codex_owner`, that both personas' launch contexts carry the owner, and that the allowance records reservations only for the launches of the persona that names it.
5. **Given** an attempt that carries the worker-declared owner and whose fixture adapter reports the owner retained, **When** the workflow closes its owner bracket, **Then** a committed test asserts that the owner is not released, that the node ends KILLED with `owner and worktree retained` in its reason, and that no further verification runs.
6. **Given** the scenario-1 history and the history of the same epic with the `codex-owner-from-worker` patch forced off, **When** each is replayed by `Replayer` against the changed workflow, **Then** a committed test asserts that both replay with no nondeterminism error, and that the forced-off run scheduled no resolver and its launch contexts carried no owner.
7. **Given** a fixture epic with an allowance-free Codex/subscription implementer and a worker-declared owner, whose onboarding profile names another repository, names `bryantharpeorg/ergane` observed as public or as not organization-owned, or names `bryantharpeorg/plate-solver` observed as not organization-owned, **When** the implementer's attempt is about to launch, **Then** a committed test asserts that the node ends KILLED at attempt 0 with a reason that names the target refusal, and that no `admit_codex_owner`, `issue_attempt_key` or `run_agent_attempt` is scheduled for it. **Given** the same epic whose profile observes the organization-owned private `bryantharpeorg/ergane`, or the organization-owned public `bryantharpeorg/plate-solver`, **Then** the test asserts that the implementer is admitted and runs.

### User Story 5 - A builder waiting for the Codex owner backs off instead of polling every second (Priority: P3)

As an Operator, a subscription builder that finds the owner busy waits longer
between asks, up to a minute, so its history grows by a few events a minute
instead of hundreds. A kill still stops it at once.

**Independent Test**: On the interpreter harness in a time-skipping
environment, with the real owner admission and release activities, hold the
owner's lease for a fixed number of admissions and then release it. Read the
history's timers and event counts, once with the patch and once with it forced
off. Kill one epic while it waits. Replay both histories.

**Acceptance Scenarios**:

1. **Given** a fixture epic whose single subscription node finds the owner BUSY for ten admissions and is admitted on the eleventh, **When** the epic runs, **Then** a committed test asserts that the history's owner-wait timers are, in order, 1, 2, 4, 8, 16, 32, 60, 60, 60 and 60 seconds, that exactly eleven `admit_codex_owner` activities are scheduled, and that the node runs its attempt.
2. **Given** the same fixture epic run once more with the `codex-owner-busy-backoff` patch forced off, **When** the history events recorded from the first BUSY admission to the admitting one are divided by the simulated minutes their timers span, **Then** a committed test asserts that the patched rate is at most a tenth of the forced-off rate, and both rates are pasted into the evidence file.
3. **Given** a fixture epic whose owner stays BUSY, **When** `kill_epic` is signalled while the node waits on a timer of 32 seconds or longer, **Then** a committed test asserts that the timer is cancelled after the signal, that no `admit_codex_owner` is scheduled after it, that no key is issued, and that the node ends KILLED at attempt 0.
4. **Given** the scenario-1 history and the forced-off history, **When** each is replayed by `Replayer` against the changed workflow, **Then** a committed test asserts that both replay with no nondeterminism error, and that every owner-wait timer in the forced-off history is 1 second.

## Functional Requirements

- **FR-001**: A launch whose context names an answered operator question MUST be admitted by `reserve_launch` without spending one of the allowance's slots, even when every slot is spent. It MUST be recorded durably before the child launches, in a resume list beside the charged slots, with the question's id and the launch's invocation and session identity.
- **FR-002**: Each answered question MUST admit at most as many resume launches as the allowance's `limit`. The workflow's existing launch-retry bound is the tighter limit in practice. No `(invocation, session)` identity MAY repeat across charged launches and resumes.
- **FR-003**: Every other launch MUST stay charged exactly as today, including a recovery or debugger launch, the attempt after an expired question, and a launch retry of any launch but the answer's own. The allowance's limit, owner binding, model, effort and target checks, and its never-refund rule, MUST NOT change.
- **FR-004**: The epic workflow MUST name the answered question in the launch context of the attempt that carries the answer, and in that launch's retries, and in no other. The answer, and the question it answers, MUST stay on the node's record until a launch carrying them starts an agent. A launch that fails before the agent starts MUST NOT consume them. Once an agent has started, they MUST be cleared, as today, so that a later question starts from a clean prompt.
- **FR-005**: An allowance file written before this change MUST still read, reserve and rewrite without changing its policy digest. Malformed resume state MUST be refused as damaged, as malformed charged state is today.
- **FR-006**: `epic_status` MUST carry each node's launch and ladder ordinals, with defaults, and the rendered node line MUST show both.
- **FR-007**: Every Codex/subscription launch whose context carries an owner admission MUST run the fenced credential handback, whether or not it names a launch allowance. It records the launch's intent before the child spawns, fences the child's process group when it ends, then commits the rotated credential as the owner's next generation or quarantines it, and keeps the owner on any uncertainty, exactly as an allowance-bound launch does today.
- **FR-008**: Without an allowance, the handback and the agent activity's check before readiness MUST bind to the owner the worker declares in `ERGANE_CODEX_OWNER_PATH` and `ERGANE_CODEX_BOOTSTRAP_SOURCE`. It is checked against that owner's manifest and active lease, as the allowance policy's owner is today. A context whose admission does not hold the owner's current lease, whose worker declares no owner, or that is not Codex/subscription MUST be refused before readiness, credential discovery or any child.
- **FR-009**: A worker-side resolver, registered as an activity, MUST report the worker's declared owner and write nothing. It answers none when the worker declares neither variable, a non-retryable refusal when the worker declares only one or the declared owner's manifest disagrees, and generation 1 when the owner has no manifest yet.
- **FR-010**: A launch whose context carries no owner admission, and every allowance-bound launch, MUST behave exactly as today. The allowance's reservations, its owner, model, effort, target and limit checks, its never-refund rule and the wording of every existing refusal MUST NOT change.
- **FR-011**: An epic whose persona snapshot names a Codex/subscription persona, and that has no launch allowance and no owner supplied with its input, MUST ask the worker for its declared owner exactly once at epic start, through the resolver, and use the answer as the epic's owner. A refusal MUST fail the epic before any node dispatches. An answer of none MUST leave the epic as it is today.
- **FR-012**: With an owner declared by the worker or by an allowance, every Codex/subscription attempt, ordinary or recovery, MUST be admitted to the owner before it is charged and released after it, as today. Its launch context MUST carry the owner admission, the owned/admitted state, its invocation identity and the epic's frozen builder requirements. A persona that is not Codex MUST NOT be admitted to the Codex owner or carry it.
- **FR-013**: An attempt that carries the owner MUST be handled as an allowance-bound attempt is when its handback cannot be proved: the owner and the worktree are kept, and the node ends KILLED with that reason.
- **FR-014**: No allowance is required. An allowance armed on a persona MUST keep working as an opt-in cap exactly as today: the same owner resolution, the same reservations and the same refusals, for the launches of the personas that name it and no others.
- **FR-015**: Workflow histories recorded before this change MUST replay unchanged. Every command it adds MUST be gated on the new `workflow.patched` id `codex-owner-from-worker`, which is evaluated only when the persona snapshot names a Codex/subscription persona.
- **FR-016**: A builder whose owner admission answers BUSY MUST wait `min(retry_after_s × 2^n, 60)` seconds before it asks again. `retry_after_s` is that answer's own value, and n counts the earlier BUSY answers in the same acquisition.
- **FR-017**: A kill that arrives during that wait MUST end the wait at once. No admission may follow it, and the node ends KILLED at attempt 0, as a kill during today's wait does.
- **FR-018**: Histories recorded before this change MUST replay on today's one-second path, and the new wait MUST be gated on the new `workflow.patched` id `codex-owner-busy-backoff`. The admission activity, its BUSY answer and its `retry_after_s` MUST NOT change.
- **FR-019**: An allowance-free Codex/subscription launch that carries the epic's owner MUST be refused before admission, key issuance or any child, with a reason that names the target, unless the epic's onboarding profile observes one of two targets: the organization-owned private `bryantharpeorg/ergane` (that exact repository, organization ownership observed true, and visibility private), or the organization-owned `bryantharpeorg/plate-solver` (that exact repository and organization ownership observed true, whatever its visibility; D-080). Organization ownership MUST be the forge's observation, never inferred from the repository's name. An allowance-bound launch keeps its allowance's `target_repo` check unchanged. A launch with no owner keeps today's behaviour, which is the known gap below.

## Known gap

**A Codex launch with no declared owner still uses a login found on the worker
host.** When the worker declares neither `ERGANE_CODEX_OWNER_PATH` nor
`ERGANE_CODEX_BOOTSTRAP_SOURCE`, the resolver answers none and the epic runs
as it does today. A subscription Codex launch then discovers a login under the
worker host's own home. On a host signed in as the Operator, that is the
operator login D-077 says is never reused.

The Operator decided on 2026-10-14 to keep this behaviour in this spec. Every
deployed worker declares an owner, so it does not happen on the floor, and
refusing it would churn many tests. The finding
`workgraph/a-codex-launch-with-no-declared-owner-falls-back-to-the-operators-own-login`
tracks it. No story here changes it, and FR-019's target check applies only to
launches that carry an owner.

## Deferred

This problem waits on a decision the Operator has not made. It is kept here so
the next refinement starts from it, not from scratch. It has no story heading,
so it cannot compile into a node.

**Subscription builders run one at a time.** Every builder leases the single
owner directory `codex-production` for its whole agent run, so a second
builder waits. US5 makes the wait cheap; it does not make it shorter.
Direction: a pool of owner directories, each its own login of the same account
with its own refresh-token chain, with per-node HOME isolation kept. D-077
calls this 252's US3 and does not authorize it. Open questions: whether
today's owner code accepts more than one directory, whether pool size is a
worker setting or follows from the directories present, and how provisioning
creates an extra login without the Operator's interactive credential entering
it.

## Work Graph

```yaml
US1:
  depends_on: []
  concurrent_with: [US4]
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
US4:
  depends_on: []
  concurrent_with: [US1]
  implements: [FR-007, FR-008, FR-009, FR-010]
US2:
  depends_on: []
  depends_on_merged: [US1, US4]
  concurrent_with: [US5]
  implements: [FR-011, FR-012, FR-013, FR-014, FR-015, FR-019]
US5:
  depends_on: []
  concurrent_with: [US1, US2]
  implements: [FR-016, FR-017, FR-018]
```
