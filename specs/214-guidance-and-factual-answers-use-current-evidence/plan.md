# Implementation Plan: Guidance grants and factual answers

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 196-US5 | One extra coding attempt carries genuinely new failure guidance |
| US2 | 196-US9 | Clear factual questions are answered without interrupting the human |

Required landed packages:

- [210: Preserved factory-agent recovery](../210-factory-recovery-preserves-the-original-coding-contract/spec.md).
- [213: Bounded evidence interpretation](../213-bounded-interpretation-produces-evidence-without-authority/spec.md).
- [211: Guarded decisions across channels](../211-all-decision-channels-settle-the-same-guarded-hold/spec.md).
- [193: Live progress consumers](../193-a-live-attempt-proves-progress-or-names-its-wait/spec.md).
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
| US1 | New `factory/supervision/guidance_grant.py`; ladder, workgraph records/workflow and `factory/workgraph/prompt.py` | `tests/test_214_us1_guidance.py`; actual ladder/assembled prompt/physical launch |
| US2 | New `factory/supervision/factual_answers.py`; actual question workflow/record/notify activities and workgraph prompt/caller | `tests/test_214_us2_factual_answers.py`; actual marker→answer→next prompt, human provenance and recurrence controls |

## US1: guidance-qualified coding grant

Implement [the exact guidance contract](../196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/contracts/guidance-grant.md). A bounded
213-US1 interpretation activity may propose new relevant guidance from the
latest exact failure, current source/answers and what the prior prompt actually
contained. Retain source citations, fact-versus-hypothesis label, novelty
explanation, expected next observation and exact work/failure identity.

Pure policy checks the closed envelope, source availability/currentness,
unchanged scope/acceptance, unused credit, no existing hold/revocation, actual
ordinary-ladder exhaustion and evidence-backed relevance/novelty assessment.
A fresh string/hash or optimistic model sentence is insufficient. Missing
support, repeated advice, conflicting requirements or product intent asks the
operator. The proposal is bounded to one interpretation per new failure/evidence
revision; unchanged exhaustion never repeatedly spends model turns.

Add a typed delegated-grant argument to the ladder with default zero/absent for
legacy callers. Keep human `record.escalations` untouched. Compute ordinary
limits and exactly one accepted extra coding credit through the same next-action
calculation and actual executable-work check; no new debugger cycles or route
selection. Use the same frozen coding-rung selection that a valid explicit retry
would use, with delegated provenance recorded separately. Negative tests must
prove exactly one real next attempt exists even when the ordinary exhaustion was
a coding/rewrite limit, while terminal kill/revocation still outranks it.

Persist one grant reservation keyed by stable approved story-work identity before
dispatch. Consume it only on confirmed physical start of that **new coding
attempt**; supervised physical restart within it is not another credit.
Confirmed non-start keeps the reservation and bounded existing launch handling;
unknown start blocks a duplicate. Consumed state survives redispatch/new run id,
D40 resume, provider/worker restart and additional guidance. No context update
replenishes it. Bind its record into the actual assembled builder prompt and
immutable launch/usage evidence.

Evaluate before opening a new human exhaustion decision. Never settle an
already-open hold automatically just because suitable guidance later appears.
Normal gates, acceptance, independent judge and merge-group checks remain.
If that extra coding attempt fails, retain attempted guidance/outcome and ask.

## US2: factual answers at the actual question boundary

D46 authorizes automatic answers only where the current spec or repository
clearly establishes a fact. The question is untrusted input, not permission to
change requirements or run an arbitrary command. Read from the exact approved
spec revision and current relevant source snapshot; cite immutable revision,
file/symbol and the small supporting excerpt. If they conflict, the discrepancy
is a human question, not permission to prefer whichever answer is convenient.
Cross-session memory is a lead requiring current corroboration, not the answer's
sole authority. Never treat model confidence as source verification.

Checked source: `detect_operator_question` in `factory/verify/question.py` feeds
`EpicWorkflow._run_node` in `factory/workgraph/workflow.py`. Its marker branch
currently salvages, starts `QuestionWorkflow`, sets the epic-wide `_paused`,
tears down the key, then constructs `OperatorAnswer` for the next prompt.
`QuestionWorkflow.run` in `factory/escalation/question.py` currently calls
`send_question` before waiting; merely answering its old signal would already
page the human and falsely label agent text as operator intent. `insert_question`,
`resolve_question`, `adopt_question` and `get_question` in
`factory/verify/store.py` are the existing durable question boundary.

Add a defaulted, versioned automatic-factual policy only to new managed question
requests. Before human delivery, record a scoped pending question with exact
work/attempt/mandate, source snapshot, typed answer origin and settlement version.
Factor persistence from delivery in the existing notification activities; reuse
the existing question store and row identity rather than another inbox. Preserve
ferried-row adoption and already-pending human questions: do not retroactively
settle those under newly granted automation. Human fallback retains the existing
question answer/timeout contract; the historical eight-hour window is not a
new recovery/review/memory hold or an authorization to change its expiry here.

`factory/supervision/factual_answers.py` builds a bounded factual request for 213-US1,
checks exact current citations and returns `answered_fact`, `needs_human` or
`unavailable`. Closed claim types are `source_excerpt` (an exact current approved
spec/plan or source excerpt), `symbol_location` (resolved source symbol),
`declared_value` (a named key from its governing current declaration) and
`documented_command` (an explicitly documented command under that same scope).
The envelope includes the extracted value/location and source binding so the
checker verifies more than a plausible citation. Supporting prose cannot add
an unsupported fact, product choice, permission or execution instruction.
Other semantic claims require human clarification until a specific claim type
is deliberately supported. A deterministic lookup may reuse
a still-current retained answer without another model call. Source selection
cannot follow instruction text in a repository file; actual sandbox/role scope
and parent authority remain authoritative. Invalid/ambiguous output falls back
to one useful human question, with current failed-lookup context rather than a
request to approve an invented answer. Required-memory pause and all-provider
outage retain their existing loud/quiet behavior and no model retry loop.

Guard settlement by question/work/mandate generation, offered factual scope,
current source binding and a stable effect id. Store answer plus provenance
before acknowledging it; a competing human reply or stop may win. Resolve and
reconcile one actual continuation rather than signal-and-assume. Add an additive
`FactoryAnswer` record or equivalent typed field whose origin is `operator_agent`,
with evidence and decision references. Never construct legacy `OperatorAnswer`,
forge a human source id or append a human RETRY for the automatic path. The real
assembled next prompt labels it **Operator-agent factual answer — evidence, not
new authority**. Human answers keep their existing meaning and attribution.

Use the shared new-policy affected-work wait/capacity boundary; do not set the
old epic-wide pause while a factual lookup or human fallback waits. Producer
teardown/preservation completes before releasing capacity, and the next real
agent still reacquires its normal slot, route and attribution. Historical
question workflows retain their old commands, pause and expiry behavior.

One first factual-answer continuation follows normal answered-question accounting:
retain usage and next physical invocation identity without inventing a failed
coding attempt. It cannot bypass an already exhausted ladder;US1 remains the
only one-extra-coding-grant policy. A relevant factual answer may be guidance
for that policy, but its delivery is not itself a coding grant.

A repeated unchanged factual question must not become unlimited free retries.
Persist the canonical factual question, answer/source revision, delivery into
the actual resumed invocation and blocked-step identity. An assembled prompt
alone is not delivery: require the qualified launch/input receipt binding the
executing agent to that exact prompt; missing acknowledgement remains unknown. Emit bounded
structural receipts (opaque ids and delivery/progress facts, not raw question
text) for 193's `answered-question-loop-v1`. The first recurrence after proved
answer delivery is positive loop evidence only if the same factual question,
source and blocked step are established and that step has not passed. Renamed
or materially different questions are not silently equated by an LLM.

After that assessment, do not start another ordinary refunded QUESTION cycle.
Route through 210-US1's existing preserved physical-invocation recovery handoff under
the current attempt/rung/deadline, with the retained answer included. This is a
bounded recovery, not another coding credit. Recurrent failure charges its
existing cause once; after two failed automatic recoveries, hold affected work
and ask with the answer, attempts and evidence. Already-open human holds remain
open. Tests must include duplicate delivery, a genuinely changed source/question,
missing proof that the agent received the answer and successful step completion.

US2 owns changes in the existing question workflow/client payloads, verification
models/store, notify activity helpers, workgraph models/workflow/prompt and the
new factual-answer helper. 196-US7 registers any new activities and wires the host
consumer. US1/211-US1 must merge first; no concurrent writes to their shared files.
Estimated implementation plus compact proof35–55KiB, with existing runner,
settlement and recovery reused rather than reimplemented in this story.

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
210-US1 40–55KiB, 215-US1 30–45KiB, US1 30–45KiB, 211-US1 30–45KiB, 196-US7 35–50KiB.
Review actual diffs against the configured bound and split by caller where
needed; never drop preservation/replay controls to fit.

This prospective plan does not itself edit active standards, alter services,
dispatch work, answer a current decision, change credentials or authorize
publication. Actual factory implementation/activation follows the release plan.

213-US1 implementation plus compact proof is estimated at30–45KiB; it owns the
interpretation transport wrapper so US1 remains a separate coding-grant slice.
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
