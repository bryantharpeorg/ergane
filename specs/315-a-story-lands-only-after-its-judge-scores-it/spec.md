---
state: landed
depends_on_landed: []
---

# A story lands only after its judge scores it

## Scope and authority

On Friday 2026-12-18 the judge never ran on any of the eleven stories of
plate-solver's epic 077, and every story merged as a PASS. Bryan asked for two
fixes that morning, and decided the second in his words: "if a judge doesn't
work ... this is a major failure". He answered the draft's two questions the
same morning: the split with spec 194 below, and a cap on re-scores "so we
don't just burn through tokens forever".

This spec makes exactly two changes:

1. **The judge's key follows the judge the epic resolved.** Key issuance for a
   scoring job uses the same persona (agent, route and models) that scores it,
   never the shared registry file when a target declares its own judge. A
   gateway judge handed an empty key refuses before any request is sent, and
   says why.
2. **A judge that cannot score never passes a story.** An attempt whose judge
   is still UNAVAILABLE after the existing bounded retries, and after a
   declared fallback, does not land. Its row reads FAIL, and on the ladder the
   attempt waits in **pending review** on a **work hold** (CONTEXT.md): one
   operator escalation names the story and the judge's reason. RETRY, pressed
   or applied when nobody answers, re-scores the same diff and spends no
   attempt. Silence re-scores at most three times; after that, it pauses the
   epic and the story stays held until a resume re-scores it. `ergane build
   status` shows the hold.

The second change reverses spec 002's rule that "all gates PASS + output ok +
judge UNAVAILABLE → PASS with `judge_unavailable=true`"
(`specs/002-verification-gating/data-model.md`), restated in
`factory/verify/models.py`'s and `factory/verify/judge.py`'s docstrings and in
`docs/architecture.md` §6. It makes D-100's "no judge's outage yields a PASS"
true of the gateway judge too. The pull request that flips this spec to ready,
not a story, records the decision as D-124 (plan, "The spec's pull request"). No constitution principle states the old rule, so none
is amended.

**Spec 194** (`independent-review-stays-pending-until-it-actually-approves`,
at ready, waiting on 209 and 214) specifies the same pending-review lifecycle
in a fuller form: a quiet fifteen-minute retry before the decision, no
execution slot held while waiting, and the external-completion and
landing-recovery callers (its US4). This spec delivers the ladder's own path
now, in a smaller form, and D-124 records that it supersedes 194's US3 for
that path. 194's US4, its quiet-retry window and its capacity rule stay with
194, which is re-refined against this spec before it dispatches. Bryan chose
that split on 2026-12-18.

Out of scope: the persona registry files (the shared `personas.yaml` and every
`personas.d/*.yaml`), the judge's retry, re-ask and fallback budgets, every
builder route, and the two `_verify` callers other than the ladder (see "Out
of scope").

## What happens today

Read at `8953a413` on `ergane-buildout`, 2026-12-18, the revision the worker
runs:

- **The epic decides subscription judging from its own judge.**
  `EpicWorkflow.run` sets `self._subscription_judging` from the judge the epic
  froze at dispatch (`factory/workgraph/workflow.py:1460`). The CLI froze it
  through `with_target_personas`, so a target's `personas.d/<target>.yaml`
  judge replaces the shared one whole (D-079).
- **The judge's key request drops that judge's route.** `_scoring_job`
  (`factory/workgraph/workflow.py:4286` — `_scoring_job`) sends
  `agent=judge.agent if self._subscription_judging else ""` and the same for
  `route`. A gateway-judged epic sends both blank.
- **Key issuance then reads the shared file.** `_is_subscription_persona`
  (`factory/activities/usage_activities.py:216` — `_is_subscription_persona`)
  falls back to `load_personas()`, the shared registry, when both fields are
  blank. It never consults the target's file. If the shared judge is on the
  subscription route, `issue_attempt_key` returns `key=""`.
- **The gateway judge sends that empty key.** `_complete`
  (`factory/verify/judge.py:1047` — `_complete`) builds the header
  `Authorization: Bearer ` with nothing after it. The HTTP client refuses it
  before the request leaves, the error is a `JudgeUnavailableError`, and the
  `run_judge` activity raises it as a retryable `JUDGE_UNAVAILABLE`. Each
  scoring job fails three times, in about two seconds.
- **The fallback path has no mismatch.** `_judge` falls back only when
  `_subscription_judging` is true, and then `_scoring_job` already sends the
  replacement persona's agent and its route `gateway`, so the fallback's key
  is minted. This spec keeps a test on it.
- **An unreachable judge passes the story.** `compose_result`
  (`factory/verify/models.py:1226` — `compose_result`) counts an UNAVAILABLE
  judge as acceptance unless `require_judge_pass` is set. The workflow sets it
  only for a subscription-judged epic or a complete-input pipeline
  (`factory/workgraph/workflow.py:3916` — `_verify`). So a gateway judge's
  outage lands the story with a `judge_unavailable` flag that only a pull
  request body and the observability bundle mention and nothing acts on, and a
  subscription judge's outage fails the attempt into the ladder, which rebuilds
  the story. That asymmetry is the open finding
  `verify/an-outage-of-the-judge-is-acceptable-degradation-on-one-code-path-and-a-story-failure-on-the-other`.

On 077, the shared registry's judge had been on the subscription route since
2026-12-12, and plate-solver's own file declared a gateway judge. Every judge
key had length 0, every scoring job failed in two seconds, and all eleven
stories merged as PASS with `judge_outcome UNAVAILABLE` (plan, "Measured
facts").

## Assumptions

### Why the workflow sends the route, rather than the activity re-resolving it

The epic's judge is frozen once, at dispatch, through the target-merged
registry, and every scoring decision in the workflow reads that frozen copy.
Key issuance is the one place that re-derived it, from a different source and
at a later moment. Re-deriving it in the activity, even through the
target-merged registry, would read the files when the key is issued, so a seat
switching its judge mid-epic could split the two again. So the workflow sends
the agent and route of the persona it is about to score with, for every
scoring job, fallback included, and the activity decides from those fields.

The activity's file fallback stays only for a payload that carries neither
field. It now reads the registry as the payload's `target` sees it. That is a
best-effort improvement for a payload written before this change and delivered
after it, not a guarantee: it reads the files at delivery, not at freeze.

The workflow change alters only the values of an activity's input. Temporal
replay does not compare activity inputs, and a completed activity's result is
replayed from history, so it needs no patch marker, and a pre-change history
that continues on the new code sends the corrected payload.

### What the hold offers, and what silence does

The hold is an ordinary escalation, raised through the same
`_page_the_operator` every escalation uses, so it is delivered, recorded,
answered, cancelled on a stop and expired by the machinery that exists. It
offers all four choices. RETRY re-scores the same diff and spends nothing from
the ladder. KILL and KILL_EPIC mean what they mean on any page. PAUSE_EPIC
pauses the epic but, unlike on other pages, does not park the story, as
below.

Silence applies RETRY at first, not a choice that ends or parks the story.
An outage is a condition of the judge, not of the story, and a story whose
gates passed should not be swept and rebuilt because nobody answered within
the hour. So the first pages default to RETRY: when one expires, the attempt
is re-scored; if the judge is back it lands, and if not, a new page is
raised. A page that could not be delivered waits the same hour before its
re-score, so an outage of the notifier costs one scoring call an hour, not a
loop.

Silence is capped. A hold re-scores at most three times before its default
changes: the page raised after the hold's third re-score, pressed or applied,
defaults to PAUSE_EPIC. PAUSE_EPIC is already the default of the
authentication and boundary pages (095, 142), for the same reason: a dead
credential or host is repaired, not killed around.

On a hold, PAUSE_EPIC, pressed or applied, pauses the epic and keeps the
story held. It does not park the node as it does on other pages, because a
resume never rebuilds a parked node: the epic would finish without the
story, and only a relaunch, with a new build, would get it back. The held
attempt keeps its worktree, its diff and its slot, and `ergane build resume`
re-scores it, once per resume. The pause stops the epic dispatching new
stories, which would only be held behind the same judge. It does not stop
work already started: stories in flight finish their ladders, and another
held story re-scores up to its own cap. The pause rests on a re-score one
escalation timeout old, so a judge that came back within that hour still
leaves the epic paused until someone resumes it; the resume re-scores at
once, so that costs only the wait. A resume releases new dispatch only once
the held story's re-score has ended its hold: if the judge is still down,
the re-score raises a new page, and the epic starts nothing new during that
page's hour although its status reads RUNNING. A resume sent before the
hold pauses the epic changes nothing. A pressed RETRY re-scores on any page,
before the cap or after it. The cap is a workflow constant, not an
`ergane.yaml` key. It also bounds the history: each scoring carries the
attempt's diff, its gate results and its criteria into the epic's history,
about a megabyte for an unanswered hold, against Temporal's 50 MB limit.

The epic is not paused while a hold re-scores: other stories keep their
places and run within the epic's cap. A held attempt keeps its execution
slot; releasing it is 194's capacity rule.

The expiry notice today always says "applying the default: KILL the node",
and a press on an expired page is answered "the node was killed by
default"; both are already wrong for the authentication pages whose default
is PAUSE_EPIC. The notice is changed to name the default the record carries,
and the stale-press reply to say only that the page had expired and its
default was applied.

Every UNAVAILABLE verdict is held: an outage, a scorer-readiness refusal and a
subscription judge's isolation refusal alike. None of them may pass a story,
and the page carries the judge's own reason, so the operator can tell a judge
that is down from one that refused.

### Record before acting

The workflow's ordering rule 3 says a verification row lands before an
operator is paged about it. The hold keeps that rule: the attempt's row is
written FAIL, with `judge_unavailable` set, before the page is raised. A
re-score writes the attempt's row again under the same key
(`epic_id, node_id, attempt, form, dispatch`), so the attempt still ends with
one row, which never reads PASS while the attempt is held. A re-score that is
still unavailable records the row again before its own page. The row's FAIL
means "not accepted", not a code rejection: there is no third verdict, and
the row's `judge_unavailable` flag says why.

### What a re-score is

A RETRY scores the same attempt's diff, against the same gate results, with
the same judge the epic froze, as a new scoring job with its own key, its own
invocation id and its own journal rows. It does not rerun the gates or the
builder. A re-score that ends UNAVAILABLE raises a new page. A re-score that
answers FAIL goes to the ladder exactly as a first score's FAIL does.

## User Scenarios & Testing

### User Story 1 - The judge's key is issued for the judge the epic resolved (Priority: P1)

As the Operator, I can give a target its own judge on a different route from
the shared registry's judge, and its stories are scored by that judge with a
key that matches it: a gateway judge gets a gateway key, and a subscription
judge gets none. A gateway judge that is handed no key refuses before any
request is sent and says why, so the failure is named rather than reported as
a header error.

**Independent Test**: Point the shared registry at a subscription judge and
give the epic a gateway judge, as plate-solver's override did on 2026-12-17.
Score one node with the real key activity and the real scoring activity
against fake proxies. The key is minted, the judge's request carries it in its
`Authorization` header, and the node passes on the judge's verdict.

**Acceptance Scenarios**:

1. **Given** a shared registry whose `judge` is `agent: claude-code`, `route: subscription`, and an epic whose frozen judge is a gateway judge (`agent: claude-code`, a gateway model, no route), **When** a one-node epic scores its node with the real `issue_attempt_key` against a fake key proxy and the real `run_judge` activity against a fake judge proxy, **Then** the judge's key request carries agent `claude-code`, route `gateway` and exactly the judge's models, the key proxy mints a non-empty key, the judge proxy receives `Authorization: Bearer ` followed by that key, and the node passes on the judge's PASS. **And** the history replays.
2. **Given** a shared registry whose `judge` is a gateway judge, and an epic whose frozen judge is a Codex or Claude Code subscription judge, **When** the node is scored, **Then** the judge's key request carries route `subscription`, the key is empty, the key proxy's key endpoint is never called, and scoring runs that judge's subscription backend.
3. **Given** a subscription judge that declares a gateway `fallback`, both in the shared registry and as the epic's judge, whose first scoring call is an outage, **When** the gateway fallback scores, **Then** the fallback's key request carries route `gateway` and only the fallback alias, the real `issue_attempt_key` mints a non-empty key for it, and the fallback's `RunJudgeInput.virtual_key` is that key.
4. **Given** a key request for persona `judge` carrying neither agent nor route, whose `target` is a directory for which `personas.d/<name>.yaml` declares a gateway judge, while the shared registry's judge is on the subscription route, **When** `issue_attempt_key` runs, **Then** it mints a non-empty key. **And** the same request with an empty `target` returns an empty key, as today.
5. **Given** the gateway backend and an empty or whitespace-only `virtual_key`, **When** `factory.verify.judge.run_judge` is called with a recording transport, **Then** it raises `JudgeUnavailableError` whose message says the gateway judge has no key, the transport records no request, and one evaluation is recorded with status `unavailable`. **And** the `run_judge` activity given the same input raises `ApplicationError` of type `JUDGE_UNAVAILABLE` marked non-retryable.

---

### User Story 2 - A judge that cannot score holds the story and pages the operator (Priority: P1)

As the Operator, I am paged when the judge cannot score a story, with the
story and the judge's reason in the page, and the story does not land until a
judge has scored it. When the judge is back I press RETRY, or let the page
expire, and the same work is scored and lands like any other judged story,
without a second build. If nobody answers through three re-scores, the epic
pauses rather than re-scoring forever, and the story waits, held, until I
resume the epic, which re-scores it. A judge that answers, PASS or FAIL,
works exactly as it does today.

**Independent Test**: In a one-node epic with green gates, make the judge
unavailable. No landing pull request is opened, the attempt's row reads FAIL,
one escalation names the story and the reason, and the status shows the node
waiting. Press RETRY with the judge restored: the node is re-scored once and
merges, with one builder attempt.

**Acceptance Scenarios**:

1. **Given** a gateway judge that stays unavailable through the workflow's own retries, and an attempt whose gates and output check passed, **When** the node is verified, **Then** the attempt's verification row is recorded FAIL with `judge_unavailable` true before exactly one escalation is raised for the node, whose history summary names the node id, the attempt number, the judge's model alias and the judge's unavailable reason, offering `RETRY`, `KILL`, `PAUSE_EPIC` and `KILL_EPIC` with default `RETRY`, no `open_landing_pr` call is made, and while it is open the epic status shows the node `awaiting_operator` with an `attempt_note` that says the attempt is held because the judge could not score it and gives the reason.
2. **Given** that held node, **When** the operator presses `RETRY` and the judge now answers PASS, **Then** the same diff is scored once more on a new judge key whose invocation id ends `:rescore1`, the gates are not run again, the builder is dispatched once in all, the attempt's row is recorded again under the same attempt and dispatch, now PASS with judge outcome PASS and `judge_unavailable` false, and the node reaches `MERGED`. **And** the node's status reads attempt 1 and ladder ordinal 1.
3. **Given** that held node, **When** the operator presses `RETRY` and the judge is still unavailable, **Then** a second escalation is raised for the same node and attempt, the re-score's key request carries invocation id suffix `:rescore1`, and nothing lands.
4. **Given** that held node, **When** the operator presses `KILL`, **Then** the node ends `KILLED`, its row reads FAIL with `judge_unavailable` true, no landing pull request is opened, and no further escalation is raised. **And** when the page is not delivered and the judge recovers, the attempt is re-scored only after the escalation timeout, under `:rescore1`, and merges, while an independent node of the same epic, run at a cap of two, merges before that re-score.
5. **Given** a Codex or Claude Code subscription judge with no fallback, whose scoring is an outage, **When** the node is verified, **Then** the node is held and paged as in scenario 1, and the builder is dispatched once, not again by the ladder.
6. **Given** a judge that answers PASS, or one that answers FAIL, **When** the node is verified, **Then** no hold escalation is raised and the node behaves as today: a PASS lands, and a FAIL goes to the ladder with the same retry and re-ask budget and the same gate-contradiction handling.
7. **Given** an epic stop while the judge is unavailable, while a hold page is open, or while the epic is paused with the node held, **When** the stop lands, **Then** no hold page is raised, or the open one is cancelled, and the node ends `KILLED` with nothing landed, its builder key torn down once, and a note that no longer offers a re-score.
8. **Given** a status document for an epic whose node is held, **When** `render_status` renders it, **Then** the node's note line names the hold and the judge's reason, `nodes_awaiting_operator` lists the node, and no history entry for the held attempt reads PASS. **And** `resolution_notice` for an expired escalation whose record carries default `RETRY` names `RETRY` as the default applied, one with no default still names `KILL`, and the reply to a press on an expired escalation says its default was applied without claiming a kill.
9. **Given** an UNAVAILABLE judge verdict behind green gates and a passing output check, **When** `compose_result` is called with `judge_unavailable_blocks=True`, **Then** the verdict is FAIL with `judge_unavailable` true. **And** with the parameter left at its default, the verdict is PASS with `judge_unavailable` true, as before.
10. **Given** a held node whose judge stays unavailable, with every page delivered and none answered, **When** three pages have expired, **Then** the attempt has been re-scored under `:rescore1`, `:rescore2` and `:rescore3`, and the fourth escalation offers the same four choices with default `PAUSE_EPIC` and a history summary saying the hold has reached its cap; and when that page expires, no `:rescore4` key is requested, the epic reads `PAUSED`, the node's note says the epic is paused and a resume re-scores the attempt, and nothing lands. **And** when the epic is then resumed with the judge restored, the attempt is re-scored under `:rescore4` and the node merges at attempt 1, with the builder dispatched once.
11. **Given** a held node whose judge stays unavailable, **When** the operator presses `RETRY` on a page that defaults to `PAUSE_EPIC`, **Then** the attempt is re-scored at once and the next page also defaults to `PAUSE_EPIC`. **And** when the operator presses `PAUSE_EPIC` on a hold's first page, the epic reads `PAUSED`, no re-score is made, and the epic's resume, with the judge restored, re-scores the attempt under `:rescore1` and the node merges. **And** when an epic paused at the cap is resumed with the judge still down, the attempt is re-scored under `:rescore4`, a fifth page defaulting to `PAUSE_EPIC` is raised, the node is not ended, and its expiry pauses the epic again.

---

## Functional Requirements

- **FR-001**: `_scoring_job` MUST send, in every judge key request, fallback
  included, the `agent` of the persona it scores with and its route as
  `effective_route` derives it. It needs no patch marker, because only an
  activity input's values change.
- **FR-002**: `_is_subscription_persona` MUST decide a request that carries
  neither `agent` nor `route` from `with_target_personas(load_personas(),
  request.target or None)`, not from the shared registry alone. A request
  carrying either field MUST be decided exactly as today.
- **FR-003**: `factory.verify.judge.run_judge` MUST refuse the gateway backend
  with an empty or whitespace-only key before any HTTP client is built, by
  raising `JudgeUnavailableError` with a reason that names the missing gateway
  key, marked `permanent`. It MUST record that evaluation as `unavailable`.
- **FR-004**: The `run_judge` activity MUST raise a `permanent`
  `JudgeUnavailableError` as a non-retryable `JUDGE_UNAVAILABLE`, and its
  docstring MUST say so. Every other `JudgeUnavailableError` MUST stay
  retryable, with its outage detail as today.
- **FR-005**: `compose_result` MUST take `judge_unavailable_blocks: bool =
  False`. When it is true, an UNAVAILABLE judge MUST NOT count as acceptance.
  The default MUST keep today's verdicts.
- **FR-006**: Behind a new patch marker, `judge-outage-holds-the-attempt`, the
  workflow MUST compose every phase verification that consulted the judge with
  `judge_unavailable_blocks=True`.
- **FR-007**: Behind the same marker, when the ladder's own verification of an
  attempt ends with an UNAVAILABLE judge, the epic is not stopping, and the
  epic has no complete-input pipeline, the workflow MUST record the attempt's
  FAIL row and then hold the attempt: write the attempt note, and raise one
  escalation through `_page_the_operator` with cause `judge_unavailable`, the
  choices `offered_choices` gives for `retry_grants_work=True`, the epic's
  escalation timeout, the default FR-014 gives, and a history summary naming
  the node, the attempt, the judge's model alias, its unavailable reason and
  what silence will apply.
- **FR-008**: A `RETRY` on a hold, pressed or applied on expiry, MUST re-score
  the held attempt's diff with the epic's judge, its declared fallback rule
  included, as a new scoring job whose invocation id and scoring job id carry
  the suffix `:rescore<n>`, counting from 1 for that attempt, and MUST NOT
  rerun the gates, dispatch the builder, add to the node's escalations or move
  its ladder ordinal. When the page was not delivered, the re-score MUST wait
  the escalation timeout first. A re-score MUST record the attempt's row again,
  and one that ends UNAVAILABLE MUST hold again.
- **FR-009**: `KILL` or `KILL_EPIC` on a hold, or an answer the hold never
  offered, MUST end the node as the same answer does on a ladder escalation,
  through one helper both sites share: `KILL` ends the node, `KILL_EPIC`
  stops the epic, and an unoffered answer is refused by name with
  `_refuse_unoffered`. `PAUSE_EPIC` on a hold follows FR-014.
- **FR-010**: A hold MUST NOT be raised when the epic is stopping, an open
  hold MUST be cancelled by an epic stop, as every page is, and a hold
  waiting on the epic's resume MUST end on an epic stop, closing its node's
  bracket before the epic finishes.
- **FR-011**: While a hold's page is open, `epic_status` MUST report the node
  `awaiting_operator`. While a node is held, page open or not, its
  `attempt_note` MUST say the attempt is held because the judge could not
  score it, with the latest reason and how many re-scores it has had, written
  once and updated in place rather than appended to each hour.
- **FR-012**: `resolution_notice` MUST name, for an expired escalation, the
  default its record carries, and `KILL` when it carries none. The bridge's
  reply to a press on an expired escalation MUST say its default was applied,
  not that the node was killed.
- **FR-013**: The docstrings and docs that state the old rule MUST state the
  new one: `factory/verify/models.py`'s module docstring and `compose_result`;
  `factory/verify/judge.py`'s module docstring; the `run_judge` activity's
  docstring; `factory/workgraph/workflow.py`'s module docstring item 7 and the
  `_verify` and `_scoring_job` docstrings; `docs/architecture.md` §6
  item 6 and §6.2; and the outage sentences of `docs/subscription-judge.md`.
- **FR-014**: A hold's page MUST default to `RETRY` while the hold has
  re-scored the attempt fewer than `_JUDGE_HOLD_RESCORES` times, a new
  workflow constant equal to 3, counting pressed and applied re-scores alike,
  and to `PAUSE_EPIC` from then on. A `PAUSE_EPIC` on a hold, pressed,
  applied on expiry, or applied at once to an undelivered page, MUST pause the
  epic and keep the attempt held rather than park the node: the epic reads
  `PAUSED`, the node's note says the epic is paused and a resume re-scores
  the attempt, and the epic's resume MUST re-score it at once, as a pressed
  `RETRY` does. A pressed `RETRY` MUST re-score on every page. A hold that
  ends without a score MUST leave a note that says so and offers no
  re-score.

## Open questions

None. Bryan answered both of the draft's questions on 2026-12-18. This spec
supersedes 194's US3 for the ladder's own verification and leaves 194 the
rest ("Scope and authority"), and silence on a hold re-scores a capped number
of times, then pauses the epic with the story still held (FR-014). The cap's
size, three, its counting of pressed re-scores, and the pause that keeps the
story are this draft's reading of that answer, for Bryan to confirm at the
flip.

## Out of scope

- **The registry files.** The shared `personas.yaml` and every
  `personas.d/*.yaml` belong to their operators; plate-solver's seat switched
  its judge to the subscription on 2026-12-18 and owns that file.
- **The two other `_verify` callers.** An operator's external completion and
  a landing recovery's re-verification compose under the new rule, so an
  unavailable judge can no longer pass either. Neither holds: each keeps its
  own failure handling, and 194's US4 owns their pending review. On the
  recovery path an outage still spends a recovery cycle, which is the second
  half of the finding named above, so this spec does not list that finding in
  `fixes:` and it stays open.
- **A complete-input pipeline.** Its scoring invocation is bound to one
  invocation id, so it cannot be re-scored under a new one. It already
  requires judge agreement and keeps failing on an outage.
- **Budgets, timeouts and capacity.** The judge's HTTP retries, the activity
  retry policy (except FR-004's one non-retryable refusal), the bounded
  re-asks, the fallback rule, the escalation timeout and the epic's cap are
  unchanged. A held attempt keeps its slot.
- **Already-landed work.** The eleven stories of plate-solver's epic 077 stay
  merged. Whether to re-judge them is the plate-solver seat's decision.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-013, FR-014]
  consumes:
    US1: [factory/workgraph/workflow.py, factory/verify/judge.py, factory/activities/verify_activities.py]
```
