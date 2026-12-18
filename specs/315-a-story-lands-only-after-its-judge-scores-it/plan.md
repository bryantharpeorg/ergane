# Plan: A story lands only after its judge scores it

## Reviewed source

Every anchor below was read at `8953a413` on `ergane-buildout`, the tip on
2026-12-18 and the revision the worker runs.

- `EpicWorkflow.run` sets `self._subscription_judging` from the frozen judge
  at `factory/workgraph/workflow.py:1460`, behind the existing marker
  `subscription-backed-judge`.
- `factory/workgraph/workflow.py:3916` — `_verify` composes the row. Its
  judge block starts at line 4098 (`if judge_required(...)`) and calls
  `_judge` at line 4119. The tail that composes and records starts at line
  4156 (`gate_names = ...`), calls `compose_result` at line 4160 with
  `require_judge_pass=(self._subscription_judging or request.complete_input is
  not None) and verdict is not None` at line 4168, records through
  `record_verification` at line 4219, observes `"verification", "ended"` at
  line 4231 and returns at line 4237.
- `factory/workgraph/workflow.py:4239` — `_judge` falls back to the gateway
  only on a first-call subscription outage, and calls `_scoring_job` twice
  when it does. `factory/workgraph/workflow.py:4281` — `_judge_note` appends
  to the node's `attempt_note`.
- `factory/workgraph/workflow.py:4286` — `_scoring_job` mints the judge's
  key. Its `IssueKeyInput` sends `agent=judge.agent if
  self._subscription_judging else ""` and `route=judge.route if
  self._subscription_judging else ""` (lines 4350–4351), and builds
  `invocation_id` and `scoring_job_id` from `suffix = ":fallback" if fallback
  else ""` (line 4332). The key is torn down in its `finally`.
- `factory/workgraph/workflow.py:4518` — `_score` turns a `JUDGE_UNAVAILABLE`
  activity error into an UNAVAILABLE verdict whose `feedback` is the scrubbed
  reason.
- `factory/workgraph/workflow.py:4653` — `_escalate` and
  `factory/workgraph/workflow.py:4723` — `_page_the_operator`: the one way a
  page is raised, recorded, cancelled on a stop and answered. It returns
  `None` when the epic is stopping or the node already has an
  `ending_answer`. `factory/workgraph/workflow.py:4793` — `_refuse_unoffered`.
- `factory/workgraph/workflow.py:2426` — `_drain_in_flight` computes its
  set once and skips a node that is `WAITING_OPERATOR` and not done.
  `factory/workgraph/workflow.py:3374` — `_run_node`'s exception handler
  reads `WAITING_OPERATOR` as a question park and releases it.
  `factory/workgraph/workflow.py:1199` — `resume_epic` only clears
  `_paused`. `factory/workgraph/workflow.py:4998` — `_escalate_ref_conflict`
  sets `_epic_state` to `PAUSED` from inside a node when it pauses.
- `factory/escalation/workflow.py:171` — `EscalationOutcome` carries
  `outcome` (`ANSWERED` or `EXPIRED`), `resolution` (the default on expiry,
  when the request declared one) and `delivered`.
  `factory/escalation/workflow.py:128` — `EscalationRequest`, with
  `question`, `history_summary`, `choices`, `timeout_s` and `default_choice`.
- The ladder's verification call is at `factory/workgraph/workflow.py:3111`,
  inside `_run_node`. Its history append follows at line 3137, the ladder
  ordinal moves at line 3162, and the exhausted ladder's answer handling is at
  lines 3230–3257 (refusal, `ending_answer`, `PAUSE_EPIC` → `parked`,
  `KILL_EPIC` → `_kill_requested`).
- `NodeRecord` (`factory/workgraph/models.py:374` — `NodeRecord`) holds
  `ending_answer`, `offered_choices`, `refused_resolutions` and
  `pending_escalation_id`. `epic_status` derives `awaiting_operator` from
  `pending_escalation_id` (`factory/workgraph/workflow.py:1274`).
- `factory/activities/usage_activities.py:216` — `_is_subscription_persona`
  reads `load_personas()` at line 235 when both fields are blank.
- `factory/config.py:372` — `with_target_personas` and
  `factory/config.py:356` — `target_personas_path`: the target file is
  `<registry dir>/personas.d/<target directory name>.yaml`.
- `factory/config.py:216` — `effective_route`: an empty route with agent
  `claude-code` derives `gateway`.
- `factory/verify/judge.py:820` — `run_judge` sends the gateway backend to
  `_complete` at line 913. `factory/verify/judge.py:1047` — `_complete` puts
  `virtual_key` into the `Authorization` header at line 1074. The module
  docstring says at lines 25–27 that whether an outage "becomes a PASS with
  `judge_unavailable` set belongs to the verdict composer".
- `factory/verify/judge_transport.py:10` — `JudgeUnavailableError` carries
  `deliveries` and `outage`.
- `factory/activities/verify_activities.py:660` — `run_judge` (the activity):
  its docstring calls an outage retryable and a gates-only verdict
  `compose_result`'s decision, and it maps `JudgeUnavailableError` to a
  retryable `JUDGE_UNAVAILABLE` at line 747.
- `factory/verify/models.py:1226` — `compose_result` derives `judge_accepts`
  at line 1317 and applies `require_judge_pass` at line 1326. The module
  docstring states the old rule at lines 15–18, and `compose_result`'s
  docstring at lines 1267–1270.
- `factory/verify/store.py:263` is the row's upsert key, `UNIQUE (epic_id,
  node_id, attempt, form, dispatch)`.
- `factory/notify/messages.py:514` — `resolution_notice` says "applying the
  default: KILL the node." for every expiry (line 529), whatever the record's
  `default_choice`. `_CHOICE_EFFECTS` (`factory/notify/messages.py:135`) gives
  RETRY the effect "one more attempt" on every page.
- `_ANSWER_EXPIRED` (`factory/notify/service.py:154`) is the bridge's reply to
  a press on an expired page: "the node was killed by default", whatever the
  default was.
- A timed `workflow.wait_condition` raises `asyncio.TimeoutError` when its
  timeout runs out; every timed wait in `factory/workgraph/workflow.py`
  catches it (for example at line 1566).
- `ScriptedWorld.record_verification` (`tests/test_interpreter.py:1650`)
  appends every call to `records`; no world overrides it.
- `factory/cli/nouns/build.py:532` — `render_status`,
  `factory/cli/nouns/build.py:870` — `_attempt_note_lines` and
  `factory/cli/nouns/build.py:2445` — `nodes_awaiting_operator`.
- `specs/194-independent-review-stays-pending-until-it-actually-approves/spec.md`
  (state ready, waiting on 209 and 214): the fuller pending-review lifecycle
  (spec, "Scope and authority").

## Measured facts

Read on 2026-12-18 between 6:54 and 7:40 AM CST, by observation only.

- `ergane build status --json epic-077-imaging-plan-runs-the-night`: the
  epic COMPLETED at about 6:53 AM; all eleven nodes MERGED; every history row
  reads `verdict PASS, judge_outcome UNAVAILABLE`, `attempt 1`.
- Temporal history of that workflow: `run_judge` failed in about two seconds
  with `JUDGE_UNAVAILABLE` and a header error naming an empty bearer value
  (events 169 and 346). The `issue_attempt_key` results for persona `judge`
  (events 161 and 338) carry a key of length 0; the builders' keys were
  minted normally.
- The registries, fields printed without secrets: the shared `judge` is
  `agent claude-code, route subscription, model claude-opus-5-5, fallback
  ollama-cloud/glm-5.4`. At 6:53 AM, after 077 completed, the plate-solver
  seat changed its own `judge` to `agent claude-code, route subscription,
  model claude-opus-5-5, fallback null`. Its backup from 2026-12-17 7:45 PM
  is the gateway judge 077 ran under. Ergane's own target file,
  `personas.d/target.yaml`, declares no judge, so Ergane's epics use the shared
  one and were never hit.
- The fallback path was checked as asked: it is reached only when
  `_subscription_judging` is true, and then it already sends agent and route
  `gateway`, so its key is minted today (spec, "What happens today").

## The spec's pull request

The decision log is immutable, and no entry has landed in it as proposed, so
the draft carried D-124 only in this plan. Bryan approved the flip on
2026-12-18, with his answers to the draft's two questions folded in, and the
flip appends it to `docs/decisions.md` as `(decided)`, unchanged from the
block below. No story writes `docs/decisions.md` (trap 7).

**Number.** The landed log ends at D-101 (`8953a413`). Open drafts outside
this pull request already claim D-102 (spec 290's worktree) and D-102 to
D-123 (the brownfield drafts), so this entry takes D-124. Re-check the
number against the landed log at the flip.

### Draft decision

```markdown
## D-124 · A story lands only after the judge the epic resolved has scored it (decided)

**Date**: 2026-12-18

**Source**: Bryan, 2026-12-18

**Decision**: Two rules change, and nothing else.
- A scoring job's key is issued for the judge that scores it: the agent and
  route of the persona the epic froze at dispatch, or of its declared gateway
  fallback, sent by the workflow with every judge key request. The key
  activity never re-derives the judge from the shared registry when a target
  declares its own (D-079). A request that carries neither field is answered
  from the registry as that request's target sees it. A gateway judge handed
  an empty key refuses before any request is sent, naming the missing key,
  and that refusal is not retried.
- An unreachable judge no longer passes a story. When the judge is still
  UNAVAILABLE after the judge's own bounded retries and any declared
  fallback, the attempt does not land and its row reads FAIL, meaning not
  accepted rather than rejected, flagged `judge_unavailable`. On the ladder's
  verification the attempt waits in pending review on a work hold: the FAIL
  row is recorded, then one operator escalation names the story, the attempt,
  the judge's model and its reason, and offers RETRY, KILL, PAUSE_EPIC and
  KILL_EPIC. RETRY re-scores the same diff with the same judge and spends no
  attempt. Silence applies RETRY too, after the escalation timeout, so a
  story whose gates passed is not swept for want of one answer, but at most
  three times per hold: the page raised after the hold's third re-score
  defaults to PAUSE_EPIC, as the authentication pages do. On a hold,
  PAUSE_EPIC pauses the epic without parking the story, because a resume
  never rebuilds a parked node: the attempt stays held, and the epic's
  resume re-scores it. So an outage that outlasts the cap stops the epic
  dispatching new work instead of re-scoring forever, and the story's work
  is kept. A pressed RETRY re-scores on any page. A re-score that is still
  unavailable holds again. The epic is not paused while a hold re-scores,
  and the held attempt keeps its execution slot. This supersedes spec 002's
  data-model rule "all gates PASS + output ok + judge UNAVAILABLE → PASS with
  `judge_unavailable=true`"; it replaces, for a subscription judge, the
  ladder retry an outage used to buy with the same hold; and it supersedes
  spec 194's US3 for the ladder's own verification. 194's US4 (external
  completion and landing recovery), its quiet-retry window and its capacity
  rule stay with 194, which is re-refined against this decision before it
  dispatches.

Unchanged:
- a judge that answers decides as before: PASS lands, FAIL and RETRY go to the
  ladder, and gate contradictions are neutralised as 116 decided;
- the judge's HTTP retries, the activity retries (except the one empty-key
  refusal above), re-asks, D-100's fallback rule and the escalation timeout;
- the persona registries, every builder route and target, and the
  complete-input pipeline, which already required agreement;
- an operator's external completion and a landing recovery's re-verification
  compose under the new rule and so cannot pass on an outage, but keep their
  own failure handling; the recovery path still spends a recovery cycle on an
  outage.

**Why**: On 2026-12-18 the judge never scored any of the eleven stories of
plate-solver's epic 077, and all eleven merged as PASS. The shared registry's
judge had moved to the subscription route on 2026-12-12 while plate-solver's
own judge stayed on the gateway; the workflow sent the judge's key request
without its route, the key activity read the shared file and issued no key,
and the gateway judge failed on an empty credential in two seconds per story.
The verdict rule then counted the outage as acceptance, so nothing paged
anyone. Bryan: "if a judge doesn't work ... this is a major failure". D-100
already said no judge's outage yields a PASS; the gateway path did not honour
it. On the draft, Bryan capped the hold's re-scores "so we don't just burn
through tokens forever". Spec 315 lands the code.

**Number**: The landed log ends at D-101, spec 289's, at `8953a413`. Open
drafts already claim D-102 (spec 290) and D-102 to D-123 (the brownfield
specs), so this entry takes D-124 and leaves those numbers to them. The
number was re-checked against the landed log at `8953a413` when this spec
was flipped.
```

## Dispatch

Two stories, in order, both on `factory/workgraph/workflow.py`:

| Story | Writes |
| --- | --- |
| US1 | `factory/workgraph/workflow.py` (`_scoring_job`), `factory/activities/usage_activities.py`, `factory/verify/judge.py`, `factory/verify/judge_transport.py`, `factory/activities/verify_activities.py`, a new test module |
| US2 | `factory/workgraph/workflow.py`, `factory/workgraph/models.py`, `factory/verify/models.py`, `factory/verify/judge.py` and `factory/activities/verify_activities.py` (docstrings only), `factory/notify/messages.py`, `factory/notify/service.py`, two docs, a new test module, four existing test modules (trap 9) |

US2 waits for US1 to merge (`depends_on_merged`), because both edit
`_scoring_job` and two docstrings US1 touches. Estimated diffs: US1 about
22 KB, US2 about 58 KB, both well under the 98,304-byte bound. The dispatch
is by hand on Sol at cap 1, the interim rule of one node per target clone,
after this pull request lands. Flipping to ready and dispatching are Bryan's
to approve.

## US1 design

### The workflow sends the scored judge's route

In `_scoring_job`, replace the two conditional fields, with no patch marker
(spec, "Assumptions"):

```python
agent=judge.agent,
route=effective_route(judge.route, judge.agent),
```

`judge` here is the persona being scored with: the epic's frozen judge, or
the gateway replacement `_judge` builds for a fallback, whose `route` is
already `gateway`. For a subscription-judged epic both values are what it
sends today. Rewrite the comment above them to say the key follows the persona
being scored. Do not change `subscribed`, `scoring_backend`, the suffix or any
other field.

### The key activity's legacy fallback reads the target's registry

In `_is_subscription_persona`, keep the first branch (either field present)
exactly as it is. Replace only the fallback's registry read:

```python
from factory.config import ROUTE_SUBSCRIPTION, load_personas, with_target_personas
...
try:
    registry = with_target_personas(load_personas(), request.target or None)
except Exception:
    return False
```

`with_target_personas` returns the shared registry unchanged for an empty
target and for a target with no file, so every existing payload without a
target is answered as today. Update the docstring's last sentence to say the
fallback reads the registry as the request's target sees it, at delivery.

### A gateway judge refuses an empty key

In `factory/verify/judge_transport.py`, give `JudgeUnavailableError` one more
keyword, `permanent: bool = False`, stored as `self.permanent`, beside
`outage`. In `factory/verify/judge.py`'s `run_judge`, inside the existing
`try` and at the top of the gateway branch, before `_complete` is called:

```python
elif backend == "litellm-chat-completions" and route == "gateway":
    if not virtual_key.strip():
        raise JudgeUnavailableError(
            "the gateway judge has no key: key issuance returned an empty "
            "key for a gateway-routed judge, so no request was sent",
            permanent=True,
        )
    completion = await _complete(...)
```

Raised inside the `try`, it reaches the existing `except JudgeUnavailableError`
and is persisted as an `unavailable` evaluation like any other outage. In the
`run_judge` activity's `except judge.JudgeUnavailableError` (line 747), add
`non_retryable=exc.permanent` to the `ApplicationError`, and change nothing
else there: an outage keeps its `SUBSCRIPTION_OUTAGE` detail and stays
retryable. In the activity's docstring, change "it is retryable" to say an
outage is retryable and a refusal Ergane knows to be permanent, an empty
gateway key, is not.

### The test module, `tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py`

Every test sets `ERGANE_PERSONAS_PATH`, `ERGANE_ATTESTATION_DB` and
`ERGANE_LEDGER_PATH` under `tmp_path` (trap 6). The shared registry is a
`personas.yaml` written under `tmp_path`; a target override is
`tmp_path/personas.d/<target directory name>.yaml`, the name being that of the
graph's `target_repo` directory (`target_personas_path`).

**The world for S1, S2 and S3.** Subclass `SubscriptionWorld`
(`tests/test_subscription_judge_workflow.py`) the way `FallbackWorld` does in
`tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`, replacing
activities through `activities()`:

- `resolve_persona` for `judge` returns the test's frozen `ResolvedPersona`.
- `issue_attempt_key` for the judge runs the real activity, recording each
  request, with `usage_activities.open_client` monkeypatched to
  `LiteLLMClient.from_env(transport=FakeLiteLLM().transport)` and
  `LITELLM_MASTER_KEY` and `LITELLM_PROXY_URL` set to the fake's, as
  `tests/test_subscription_routing.py`'s
  `test_subscription_node_mints_no_virtual_key` does.
- `run_judge` for the judge runs the real activity, with
  `factory.activities.verify_activities.judge_transport` monkeypatched to a
  `FakeJudgeProxy` (`tests/judge_proxy.py`) and
  `factory.activities.verify_activities.JUDGE_RETRY_BACKOFF_S` set to `0.0`,
  as `tests/test_195_us5_scorer_boundary.py`'s
  `test_gateway_readiness_binds_exact_invocation_before_provider` does. The
  proxy answers with a passing verdict for the node's scenarios. For S2 and
  for the subscription first call of S3, score with the stub the 288 modules
  use (`fake_claude`, `fake_codex`, `unavailable_scorer`).

**The scenarios.**

- **US1-S1.** Frozen judge: agent `claude-code`, empty route, one synthetic
  gateway model; shared file: a subscription Claude Code judge. Assert the
  judge key request's agent, route `gateway` and models; a non-empty key;
  the proxy saw `Authorization: Bearer <that key>`; the node `PASSED` under
  `halt_after_pass=True`; and a clean `Replayer` replay.
- **US1-S2.** The files swapped: a gateway shared judge and a frozen Codex
  or Claude Code subscription judge, parametrized. Assert route
  `subscription`, an empty key, no `/key/generate` call on the fake key
  proxy, and the judge's `RunJudgeInput.backend` is that judge's subscription
  backend.
- **US1-S3.** The S1 world with a frozen subscription judge whose models are
  `[sub, FALLBACK]`, the shared file the same, the subscription scorer made
  unavailable with `unavailable_scorer`, and the fake judge proxy passing the
  fallback. Assert the second judge key request's route `gateway`, models
  `[FALLBACK]`, a non-empty minted key, and that key on the fallback's
  `RunJudgeInput`. This passes on the unchanged base: it guards the path the
  owner asked to have checked (spec, "What happens today").
- **US1-S4.** Call `issue_attempt_key` directly with persona `judge`, no
  agent, no route, `target` a directory under `tmp_path` whose
  `personas.d/<name>.yaml` declares a gateway judge, and a shared file
  declaring a subscription judge: a non-empty key. The same request with
  `target=""`: an empty key.
- **US1-S5.** Call `factory.verify.judge.run_judge` with `backend
  "litellm-chat-completions"`, route `gateway`, `virtual_key` `""` and then
  `"  "`, a transport that appends every request to a list, and an
  `evaluation_sink` list. Assert `JudgeUnavailableError` with `permanent` set
  and a message containing `no key`, an empty request list, and one sink
  record with status `unavailable`. Then call the `run_judge` activity with
  the same `RunJudgeInput` and assert an `ApplicationError` of type
  `JUDGE_UNAVAILABLE` with `non_retryable` true. Assert on Ergane's own reason
  text only, never on an HTTP library's message (trap 5).

## US2 design

### The verdict rule

In `compose_result`, add the keyword `judge_unavailable_blocks: bool = False`
after `require_judge_pass`, and change only the `judge_unavailable` term of
`judge_accepts`:

```python
judge_accepts = (
    judge is None
    or judge.outcome == JudgeOutcome.PASS
    or (judge_unavailable and not judge_unavailable_blocks)
    or (bool(contradictions) and not standing)
)
```

An UNAVAILABLE verdict has no findings, so it has no contradictions; the
contradiction term is untouched (scenario 6). Leave `require_judge_pass`
exactly as it is. Rewrite the module docstring's first invariant and the
"An unreachable judge is the other asymmetry" paragraph to say an unreachable
judge's PASS is no longer composed when the caller blocks it, and that the
workflow does (D-124).

### `_verify`: compose, record, then hold

Add `hold: bool = False` as a keyword of `_verify`. Before the judge block,
set `outage_holds = False`; inside it, before `_judge` is called, set
`outage_holds = workflow.patched("judge-outage-holds-the-attempt")`. Hoist
the `tested_revision` value already passed to `_judge`
(`git_evidence.attempted_commit if git_evidence is not None else ""`) into a
local, so the first scoring and every re-score pass the same value.

Turn the tail from `gate_names = ...` through `record_verification` into a
nested `async def settle(final, *, observe=True)` that composes with
`judge=final` and `judge_unavailable_blocks=outage_holds`, records the row,
emits the `"verification", "ended"` observation only when `observe` is true,
and returns `(result with criteria_drift, final)`. Every path calls it once,
except a hold:

```python
if (hold and outage_holds and verdict is not None
        and verdict.outcome == JudgeOutcome.UNAVAILABLE
        and request.complete_input is None and not self._kill_requested):
    await settle(verdict, observe=False)  # the FAIL row lands before the page
    verdict = await self._hold_for_the_judge(
        request, node, criteria, diff_text, attempt, judge, prior_feedback,
        gate_results, tested_revision, spec_revision, verdict,
        record_row=lambda held: settle(held, observe=False),
    )
return await settle(verdict)
```

The second `settle` writes the same row again under the same upsert key, the
same way a retried `record_verification` already lands on the row it wrote.
Only the ladder's call at line 3111 passes `hold=True`. The external
completion call and the landing recovery call keep `hold` false: they
compose under the new rule and fail on an outage, and their own handling
follows (spec, "Out of scope").

### `_hold_for_the_judge`

A new method beside `_judge_note`:

```python
async def _hold_for_the_judge(self, request, node, criteria, diff_text, attempt,
                              judge, prior_feedback, gate_results,
                              tested_revision, spec_revision, verdict, *,
                              record_row):
    record = self._nodes[node.id]
    timeout = request.config.escalation_timeout_s
    before = record.attempt_note  # what the note said before the hold
    rescore = 0

    def end(why):
        # The hold is over without a score: the note must stop offering one.
        gone = f"judge unavailable: attempt {attempt} was held and did not land; {why}"
        record.attempt_note = f"{before}; {gone}" if before else gone
        return verdict

    while verdict.outcome == JudgeOutcome.UNAVAILABLE and not self._kill_requested:
        # Silence re-scores at most _JUDGE_HOLD_RESCORES times; after that the
        # page's default is PAUSE_EPIC (D-124, FR-014). A press always counts.
        default = (EscalationChoice.RETRY if rescore < _JUDGE_HOLD_RESCORES
                   else EscalationChoice.PAUSE_EPIC)
        held = (f"judge unavailable: attempt {attempt} is held and has not landed; "
                f"re-scored {rescore} times; RETRY re-scores it once the judge is "
                f"back, and silence applies {default.value}; {verdict.feedback}")
        record.attempt_note = f"{before}; {held}" if before else held
        workflow.logger.warning("%s", held)
        outcome = await self._page_the_operator(record, EscalationRequest(
            epic_id=request.graph.epic_id,
            node_id=node.id,
            question=f"{node.id}: the judge could not score attempt {attempt}",
            history_summary=_judge_hold_summary(node.id, attempt, verdict, default),
            choices=offered_choices(retry_grants_work=True),
            timeout_s=timeout,
            default_choice=default,
        ), cause="judge_unavailable")
        if outcome is None:
            return end("the epic stopped while it was held")
        if outcome.resolution == EscalationChoice.PAUSE_EPIC.value:
            # A hold's pause keeps the story: a park would lose it, because a
            # resume never rebuilds a parked node (FR-014). The node keeps its
            # state, so the pause's and a kill's drains wait on it (trap 19).
            paused = (f"judge unavailable: attempt {attempt} is held and has not "
                      f"landed; re-scored {rescore} times; the epic is paused, and "
                      f"resuming it re-scores this attempt; {verdict.feedback}")
            record.attempt_note = f"{before}; {paused}" if before else paused
            self._paused = True
            self._epic_state = EpicState.PAUSED
            await workflow.wait_condition(
                lambda: not self._paused or self._kill_requested)
            if self._kill_requested:
                return end("the epic stopped while it was paused")
            self._epic_state = EpicState.RUNNING
        elif outcome.resolution != EscalationChoice.RETRY.value:
            record.judge_hold_answer = outcome.resolution
            return end(f"the hold ended on {outcome.resolution}")
        elif not outcome.delivered:
            # Nobody was paged: wait the page's own hour before re-scoring,
            # so a notifier outage costs one scoring an hour, not a loop. A
            # timed wait raises on expiry (trap 16).
            try:
                await workflow.wait_condition(
                    lambda: self._kill_requested, timeout=timedelta(seconds=timeout))
            except asyncio.TimeoutError:
                pass
            if self._kill_requested:
                return end("the epic stopped while it was held")
        rescore += 1
        current = record.attempt_note
        self._observe("judge", "started", node_id=node.id, attempt=attempt,
                      phase="judge", persona=JUDGE_PERSONA,
                      model_alias=judge.model_alias)
        try:
            verdict = await self._judge(
                request, node, criteria, diff_text, attempt, judge,
                prior_feedback, gate_results, tested_revision, spec_revision,
                rescore=rescore,
            )
        except Exception as error:
            self._observe("judge", "ended", node_id=node.id, attempt=attempt,
                          phase="judge", state="ERROR", persona=JUDGE_PERSONA,
                          model_alias=judge.model_alias,
                          detail=_terminal_reason_class(_failure_detail(error)))
            raise
        self._observe("judge", "ended", node_id=node.id, attempt=attempt,
                      phase="judge", state=verdict.outcome.value,
                      persona=JUDGE_PERSONA, model_alias=judge.model_alias)
        # Keep whatever `_judge` appended during the re-score (a fallback
        # note, D-100), so the next in-place rewrite does not erase it.
        if record.attempt_note and current and record.attempt_note.startswith(current):
            extra = record.attempt_note[len(current):].lstrip("; ")
            if extra:
                before = f"{before}; {extra}" if before else extra
        if verdict.outcome == JudgeOutcome.UNAVAILABLE:
            await record_row(verdict)  # record before the next page
    if verdict.outcome == JudgeOutcome.UNAVAILABLE:
        return end("the epic stopped while it was held")
    done = f"judge re-scored attempt {attempt} after {rescore} hold(s): {verdict.outcome.value}"
    record.attempt_note = f"{before}; {done}" if before else done
    return verdict
```

The hold's clause is written once per hold and rewritten in place on each
page, so an hour of silence does not grow it (FR-011). `_judge`'s own fallback
notes still append through `_judge_note` on a re-score that falls back, and
are carried into `before`, so the node's status keeps showing them (D-100).

`_JUDGE_HOLD_RESCORES = 3` is a module-level constant beside
`_REFUSALS_BEFORE_FAILSAFE`, commented as the number of re-scores a judge
hold makes before silence on its page pauses the epic instead (D-124), the
same guard against paging forever that constant is. The module already
imports `EpicState`.

`_judge_hold_summary(node_id, attempt, verdict, default)` is a module-level
function beside `_refusal_reason` returning
`f"{node_id} attempt {attempt} is held: the judge ({verdict.model_alias}) could not score it, so it has not landed. Reason: {verdict.feedback}. On this page, whatever the button legend below says, RETRY re-scores this attempt's diff and spends no attempt, and PAUSE_EPIC pauses the epic but keeps this attempt held for a resume to re-score. "`
followed, when `default` is RETRY, by
`"If nobody answers, RETRY is applied after the timeout."`
and otherwise by
`f"This hold has reached its cap of {_JUDGE_HOLD_RESCORES} re-scores, so if nobody answers, PAUSE_EPIC is applied after the timeout."`
The page's button legend comes from `_CHOICE_EFFECTS`, shared by every page,
and is left alone; the summary names the difference instead.

`prior_feedback` is the value the first scoring was given, never the outage
reason. Compare the resolution by value, as `_escalate`'s callers do. An
expired page resolves to the request's default with `outcome` `EXPIRED`,
and is handled as a press of that choice. An undelivered page is resolved to
its default at once; the hold waits the timeout only before a re-score, never
before a pause (trap 18). The pause's wait has no timer: only a cleared
pause flag (a resume, or a sibling question's un-park, which clears the same
flag) or a kill ends it, and the scheduler, draining toward its own pause,
waits on the node meanwhile, so nothing re-arms a timer while the epic is
paused.

### The re-score suffix

Add the keyword `rescore: int = 0` to `_judge` and `_scoring_job`. `_judge`
passes it to both of its `_scoring_job` calls. In `_scoring_job`:

```python
suffix = (f":rescore{rescore}" if rescore else "") + (":fallback" if fallback else "")
```

so a re-score's fallback reads `:rescore1:fallback`. The transition reason
becomes `"judge re-scoring job"` for a re-score that is not a fallback, and
stays as today otherwise. Nothing else in `_scoring_job` changes (trap 2).

### One helper for an ending answer

Factor lines 3230–3257's answer handling into one method both sites call:

```python
def _apply_ending_answer(self, record: NodeRecord, answer: str) -> tuple[bool, bool]:
    """Apply an operator's answer; return (refused, parked)."""
    if self._refuse_unoffered(record, answer):
        record.terminal_reason = _refusal_reason(record)
        return True, False
    record.escalations.append(answer)
    if answer != EscalationChoice.RETRY:
        record.ending_answer = answer
    if answer == EscalationChoice.PAUSE_EPIC:
        self._paused = True
        return False, True
    if answer == EscalationChoice.KILL_EPIC:
        self._kill_requested = True
    return False, False
```

The RETRY guard is the ladder site's own (lines 3236–3243): a granted RETRY
is appended without ending the node. So the ladder site calls the helper for
every answer, in place of its refusal, append, ending and epic-level lines,
and keeps its own order of reads around it, including its second
`next_action` and the external-completion chance; it must behave exactly as
today. The hold's consumer below passes only `KILL`, `KILL_EPIC` or an
unoffered answer, never RETRY or PAUSE_EPIC. `NodeRecord` gains `judge_hold_answer: str | None = None`,
with a comment saying it is the answer that ended a hold, read once by
`_run_node`. In `_run_node`, after the history append and the ladder ordinal
(line 3162) and before `_ladder_view`:

```python
answer, record.judge_hold_answer = record.judge_hold_answer, None
if answer is not None:
    self._apply_ending_answer(record, answer)
    action = NextAction.KILLED
    break
```

Neither RETRY nor PAUSE_EPIC reaches this block or `escalations`, so a hold
cannot raise the ladder's budget (trap 3), and a held node that ends here is
closed out `KILLED` by the existing post-loop branch.

### The expiry notice

In `resolution_notice`, replace the fixed footer with one that names the
record's default:

```python
default = record.default_choice.value if record.default_choice is not None else "KILL"
footer = f"\n\nNo answer within the hour ({EXPIRED}) — applying the default: {default}."
```

In `factory/notify/service.py`, change `_ANSWER_EXPIRED` to
`"Stale press: this escalation had already expired and its default was applied; nothing was changed."`,
which is true whatever the default. No test pins either old wording.

### Docstrings and docs

- `factory/workgraph/workflow.py`: item 7 of the module docstring, the
  paragraph of `_verify`'s docstring that says an unreachable judge "becomes
  a PASS carrying `judge_unavailable`", and the outage paragraph of
  `_scoring_job`'s docstring say: an unreachable judge's attempt is recorded
  FAIL and held on the ladder, fails elsewhere, and never passes (D-124).
  Item 3 stays true and is not edited.
- `factory/verify/judge.py` module docstring, lines 25–27: whether an outage
  is held belongs to the workflow, and it never becomes a PASS.
- `factory/activities/verify_activities.py`, the `run_judge` activity
  docstring: replace "falling back to a gates-only verdict is
  `compose_result`'s decision" with the hold.
- `docs/architecture.md` §6 item 6 (line 496): "an unreachable judge behind
  green gates passes with `judge_unavailable` recorded rather than
  fabricated" becomes "an unreachable judge never passes: the attempt is
  recorded FAIL and held on an operator escalation that names the judge's
  reason; RETRY re-scores the same diff, whether pressed or, up to three
  times, applied on silence; after the third re-score, silence pauses the
  epic with the attempt still held, and a resume re-scores it (D-124)". §6.2 (line 568): "Without a fallback an unavailable subscription
  judge stays UNAVAILABLE." gains "and its attempt is held as any judge
  outage is".
- `docs/subscription-judge.md` lines 49–52 and 80–81: an outage holds the
  attempt for the operator instead of failing verification, and with no
  fallback the node is held rather than killed. Line 169's "which kills
  nodes" becomes "which holds nodes".

### The test module, `tests/test_315_us2_an_unjudged_story_is_held.py`

Import `env`, `ScriptedWorld`, `scored_world`, `scored`, `judge_pass`,
`judge_retry`, `judge_unavailable`, `one_node`, `run_epic`, `start_epic`,
`wait_for_status`, `judge_keys` and the gate helpers from
`tests.test_interpreter`, as the precedent modules do (trap 8).

- **A world whose judge recovers.** Subclass `ScriptedWorld` with a
  `recovers_at` count, 1 by default, and replace its `run_judge` through
  `activities()`: a request whose `invocation_id` carries no `:rescore<n>`
  with `n` at least `recovers_at` raises
  `ApplicationError(type=JUDGE_UNAVAILABLE)` as the scripted outage does;
  one that does is answered from the script.
- **A world with a press per page.** `ScriptedWorld.send_escalation` reads
  `script._press` twice per call (`tests/test_interpreter.py:1813` and
  `:1818`), so a popping property would spend two presses on one page.
  Replace `send_escalation` through `activities()` with one that takes the
  next press from a list once per page, then signals it as the original does.
  A `None` entry sends no press, so that page expires.
- **US2-S1.** `start_epic` with the judge unavailable, `delivered=True`,
  `press=None`; `wait_for_status` until the node is `awaiting_operator`.
  Assert one `escalation_requests` entry with exactly the four choices,
  `default_choice == EscalationChoice.RETRY`, and a `history_summary` naming
  `us1`, `attempt 1`, the judge alias and the scripted reason; the
  `attempt_note`; one record, FAIL with `judge_unavailable` true, logged
  before `send_escalation` in the world's call sequence; and no
  `open_landing_pr` call. Then stop the epic.
- **US2-S2.** The recovering world with `press="RETRY"`, `run_epic`: node
  `MERGED`, one agent dispatch, the gate activities called once, the judge's
  key requests' invocation ids ending in score:1 and in score:1:rescore1,
  two records for attempt 1 under one dispatch, FAIL then PASS with judge
  PASS and `judge_unavailable` false, attempt 1 and ladder ordinal 1.
- **US2-S3.** The always-unavailable world, the press-per-page world with
  RETRY then KILL: two escalation requests for `us1`, the second scoring's key
  suffix `:rescore1`, no landing.
- **US2-S4.** `press="KILL"`, `delivered=True`: node `KILLED`, its last
  record FAIL with `judge_unavailable` true, one escalation, no landing. And
  the recovering world with the outage scoped to `us1`, `delivered=False`, a
  graph with an independent `us2`, `max_concurrent_nodes=2`, `run_epic`: both
  nodes `MERGED`; one escalation, for `us1`; `us2`'s landing before `us1`'s
  re-score key request in the call sequence; and, from
  `activity.info().scheduled_time` recorded by the replaced
  `issue_attempt_key`, at least `escalation_timeout_s` between `us1`'s first
  judge key request and its re-score's.
- **US2-S5.** On `SubscriptionWorld` with a Codex subscription judge, no
  fallback, `fake_codex(exit_code=1)`, `delivered=True` and `press="KILL"`:
  one escalation, one agent dispatch, node `KILLED`.
- **US2-S6.** A judge PASS lands with no escalation. A judge FAIL
  (`replace(judge_retry(), outcome=JudgeOutcome.FAIL)`; the module has no
  `judge_fail` helper) with `press="KILL"` reaches the ladder's ordinary
  escalation after the configured attempts, with the same `run_judge` call
  count as today and no hold escalation.
- **US2-S7.** Stop the epic while the hold page is open: the page is
  cancelled, the node `KILLED`, nothing landed. And with the press-per-page
  world pressing `PAUSE_EPIC` and a judge that never recovers, inside
  `start_epic` with the result awaited as US2-S10 does, wait for `PAUSED`,
  signal `kill_epic`, and await the result. In each of the three cases:
  the node `KILLED`, nothing landed, the builder key torn down once, and the
  node's `attempt_note` containing "did not land" and not "re-scores". And replace `run_judge`
  through `activities()` with one that signals `EpicWorkflow.kill_epic` and
  then raises `JUDGE_UNAVAILABLE`: `escalation_requests` stays empty and the
  node ends `KILLED`. (`signal_during` fires during the agent run, not during
  judging.)
- **US2-S8.** Take the status document from the held epic in US2-S1 (the
  `epic_status` query as the CLI serializes it) and call `render_status`:
  the note line names the hold and the reason; `nodes_awaiting_operator`
  returns `("us1",)`; no history entry for attempt 1 reads PASS. Then call
  `resolution_notice` with an `EscalationRecord` carrying `default_choice`
  RETRY and resolution `EXPIRED`, and one with no default: the footers name
  RETRY and KILL. And `factory.notify.service._ANSWER_EXPIRED` starts with
  `Stale press`, says the default was applied, and does not contain
  `killed`.
- **US2-S9.** `compose_result` directly with green gates, a passing output
  check and `judge_unavailable()`: FAIL with `judge_unavailable` true under
  `judge_unavailable_blocks=True`, PASS with it true by default.
- **US2-S10.** The recovering world with `recovers_at=4`, `delivered=True`
  and `press=None`, inside `start_epic`. A query loop advances no workflow
  time, so first start `asyncio.create_task(handle.result())`, as
  `test_pause_parks_without_locking_out_merge_gated_dependents`
  (`tests/test_256_us1_landing_rides_out_a_forge_outage.py:315`) does, which
  lets the four page timers expire while the test watches; await that task
  only through `bounded(...)`, imported from
  `tests.test_landing_poller_failure_is_visible` as that test does, and
  cancel it in a `finally`; then
  `wait_for_status` until the epic reads `PAUSED`. Assert four escalation
  requests for `us1`, defaults RETRY, RETRY, RETRY and PAUSE_EPIC, the
  fourth's `history_summary` naming the cap; judge key requests ending
  `:rescore1`, `:rescore2` and `:rescore3` and none ending `:rescore4`; the
  pause note; no `open_landing_pr` call. Then signal `resume_epic` and await
  the task: the node `MERGED` at attempt 1, one agent dispatch, and a key
  request ending `:rescore4`.
- **US2-S11.** The always-unavailable press-per-page world with presses
  `[None, None, None, "RETRY", "KILL"]` and `run_epic`: five escalation
  requests, defaults RETRY, RETRY, RETRY, PAUSE_EPIC and PAUSE_EPIC, a key
  request ending `:rescore4`, and the node `KILLED`. And the recovering
  press-per-page world with presses `["PAUSE_EPIC"]`, inside `start_epic`
  with the result awaited as in US2-S10: wait for `PAUSED`, assert one
  escalation request and no key request carrying `:rescore`, signal
  `resume_epic`, and await the task: the node `MERGED`, with a key request
  ending `:rescore1`. And the recovering world with `recovers_at=5` and
  `press=None`, driven as in US2-S10: wait for `PAUSED`, signal
  `resume_epic`, wait for a fifth escalation request, defaulting to
  PAUSE_EPIC, and for `PAUSED` again, with a key request ending
  `:rescore4` and the node not ended; signal `resume_epic` again and await
  the task: the node `MERGED`, with a key request ending `:rescore5`.

Do not change `ScriptedWorld` itself (trap 8).

### The tests this story replaces

Each keeps its function name (trap 4) and replaces only what D-124 changes.
Every one gets `delivered=True, press="KILL"` for its outage case; a
`delivered=False` world with an undelivered hold re-scores three times and
then waits on a resume that never comes (trap 9). A held attempt that ends on KILL is
recorded twice, FAIL before the page and FAIL after it, and the worlds'
`record_verification` appends both (trap 17). So wherever a replaced test
unpacks one record (`result, = world.records` or `record, = world.records`),
replace that line with `*_, result = world.records` (or `record`), plus
`assert len(world.records) == 2` and
`assert world.records[0].verdict == OverallVerdict.FAIL`.

- `tests/test_interpreter.py:4842` —
  `test_an_unavailable_judge_passes_a_green_node_and_records_that_it_did`:
  build the world with `press="KILL"`; assert the node `KILLED`, three
  `run_judge` calls, one judge key and one judge teardown as before, one
  escalation, and its last record FAIL with `judge_unavailable` true and the
  judge alias. Rewrite its docstring to D-124's rule, saying the name states
  the superseded rule and stays so its hosted timing still matches.
- `tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`: give
  `world_for` (line 95) two keyword arguments, `delivered=False` and
  `press=None`, passed through to `FallbackWorld`, and pass `delivered=True,
  press="KILL"` from these four tests, changing nothing else in them except
  as stated:
  - `test_a_failing_or_unavailable_fallback_does_not_pass` (line 172), for
    its `unavailable` case only; plus one escalation and the two-record
    unpacking for that case (its `retry` case still has one record).
  - `test_without_a_fallback_an_unavailable_judge_still_kills_the_node`
    (line 191): replace `assert not status.nodes["us1"].attempt_note` with an
    assertion that the note starts with `judge unavailable: attempt 1 is
    held`, and its record unpacking (line 203) as above.
  - `test_an_outage_on_a_re_ask_keeps_the_answer_already_given` (line 261):
    replace `assert not status.nodes["us1"].attempt_note` the same way, and
    its record unpacking (line 287) as above.
  - `test_an_isolation_refusal_never_falls_back_and_says_so` (line 294), both
    cases: keep `note.startswith("judge fallback refused: attempt 1; ")`;
    the hold note is appended after it and ends with the same feedback, so
    `note.endswith(refusal)` still holds and stays. Replace its record
    unpacking (line 317) as above, and in its log assertion (line 323) replace
    `record.getMessage().startswith(note)` with
    `record.getMessage().startswith("judge fallback refused: attempt 1; ")`,
    because the note now joins two clauses that were logged separately.
- `tests/test_subscription_judge_workflow.py:68` —
  `test_native_workflow_scores_without_a_gateway_key`: for exit code 1 build
  the world with `delivered=True, press="KILL"`, and replace its record
  unpacking (line 95) as above; every other assertion stands.
- `tests/test_195_us5_scorer_boundary.py:482` —
  `test_workflow_refusal_returns_unavailable_and_teardown`: build its world
  with `delivered=True, press="KILL"`; every assertion stands, `KILLED` within
  five seconds included (it unpacks no record).

These are every epic-level test whose judge ends UNAVAILABLE on the ladder.
The sweep rule, which a builder can repeat: every `run_epic` or `start_epic`
in a module whose judge can end UNAVAILABLE (a scripted `JUDGE_UNAVAILABLE`,
`judge_unavailable()`, `unavailable_scorer`, `fake_codex` with a nonzero
exit, a `fake_claude` failure or refusal, or a readiness refusal), in a world
with `delivered=False` or `press=None`. `tests/test_195_us5_scorer_boundary.py:330`
— `test_epic_kill_cancels_provider_and_retains_one_owner_fence` stops the
epic before any hold, and `tests/test_238_complete_review_input.py` calls
`_verify` directly with a complete-input pipeline, which is never held
(trap 10); neither changes. Do not run the whole suite to look for more; the
factory runs the declared gate after you stop (trap 9).

## Deliberately unchanged

- `require_judge_pass` and the subscription-judging flag.
- The judge's HTTP retries (`MAX_HTTP_ATTEMPTS`), the activity retry policy
  `_RETRIES`, `max_judge_retries`, the re-ask rule and D-100's fallback rule.
- `EscalationWorkflow`, `offered_choices`, `_CHOICE_EFFECTS`, the escalation
  store and the notification path, apart from the expiry footer: the hold is
  one more caller.
- The external completion and landing recovery paths, apart from composing
  under the new rule.
- Every persona registry file, and the epic's cap.
- The row's `finished_at` is taken when the row is composed, so a held
  attempt's final row spans the hold. Accepted: the duration is real wall
  time, and the hold's start is in the escalation's own record.
- The builder's key stays issued through the hold, a pause included, which
  has no time limit of its own; today's ladder escalation holds it for an
  hour at most. A gateway builder's key can spend nothing while no agent
  runs, and it expires at its one-day time to live. A hold or pause longer
  than that meets an expired key at teardown, which teardown tolerates, and
  the attempt's spend then reads as unknown, flagged rather than zeroed
  (constitution V). A subscription builder holds no key. Tearing the key
  down before the pause would split the attempt's one-mint, one-teardown
  bracket, so it is not done. Accepted.
- Each `settle` recomputes criteria drift from its own `record_verification`.
  Accepted: the final row reports the drift as of the final scoring.

## Release

1. Land this pull request, which carries D-124 only in this plan. The flip's
   pull request appends D-124 to `docs/decisions.md` as `(decided)`; Bryan's
   answers to the draft's two questions are already in it.
2. After US2 merges, mark the spec landed under `mark_spec_landed`.
3. **Bryan's go:** deploy the worker at the landed tip with
   `ergane worker deploy <full sha>`, with no attempt in flight on any
   target. The deploy is rolling; a running epic stays on its pinned build.
4. Check, by observation, the first epic on the new worker: its judge key
   requests carry a route, every judge history row reads PASS or FAIL, and no
   row reads PASS with judge outcome UNAVAILABLE.

## Named traps

1. **Replay.** Add exactly one marker, `judge-outage-holds-the-attempt`, and
   touch no existing one (`subscription-backed-judge`,
   `judge-scoring-boundary`). `EpicWorkflow` is pinned, so a running epic
   stays on its build, but a history recorded by the old build must still
   replay under the new one: 077's rows are PASS with UNAVAILABLE, and without
   the marker the new rule would compose FAIL and change whether `_land`
   runs. US1 changes only activity input values and needs no marker.
2. **A re-score is a new scoring job.** The first job's key is torn down
   before the hold, so the proxy sees no live duplicate alias, but the ledger
   upserts on the alias, which carries the invocation id, and the evaluation
   journal keys an evaluation on `scoring_job_id`, status and judge attempt.
   Reusing the first job's ids overwrites both. Use the `:rescore<n>` suffix
   on the invocation id and the scoring job id.
3. **A hold's RETRY is not the ladder's.** Appending it to
   `record.escalations` raises the ladder's budget and buys a second builder
   attempt. Only an ending answer is appended, and only through
   `_apply_ending_answer`.
4. **Rename no test.** Hosted timing hints are keyed by node id. A replaced
   test keeps its name; new tests go in the two new modules. A hosted
   coverage warning from `tests/test_251_balanced_shards.py` is a warning
   (D-091); do not edit it or `scripts/ci_evidence/hosted-timings.json`.
5. **Match no third-party message text (D-098).** Never assert on the HTTP
   library's header error. Assert Ergane's own reason.
6. **Tests write live state unless told not to.** Every test that loads
   personas, mints a key, scores or records sets `ERGANE_PERSONAS_PATH`,
   `ERGANE_ATTESTATION_DB` and `ERGANE_LEDGER_PATH` under `tmp_path`. A
   target override goes under that same `tmp_path`, never under the
   operator's own configuration directory.
7. **Not a story's writes:** `docs/decisions.md`,
   `.specify/memory/constitution.md` and `tests/test_190_us3_governance.py`.
8. **Import fixtures as the precedent does,** from `tests.test_interpreter`
   and `tests.test_subscription_judge_workflow`. Subclass worlds and replace
   activities through `activities()`; do not change `ScriptedWorld`,
   `SubscriptionWorld` or `FallbackWorld`. `world_for` gains only the two
   pass-through keywords.
9. **A reversed rule turns its pinning tests red, and they hang rather than
   fail.** An undelivered or unanswered hold re-scores three times and then
   pauses the epic, and `run_epic` waits for a result a paused epic never
   returns. Give every outage case `delivered=True, press="KILL"`. Drive a
   case that reaches the pause inside `start_epic`, with the result awaited
   in a task so skipped time advances, and end it with a resume or a stop. Run the development command, not the whole
   suite: a builder that ran the 20-minute gate itself has run it twice.
10. **A complete-input pipeline is never held.** Its review binding names
    one scoring invocation, and `run_judge` refuses another.
11. **Never run the real thing.** No test runs `ergane`, `claude` or
    `codex`, even `--help`, and no test reaches a real proxy.
12. **Run pytest with the temp-folder recipe.** Every development command
    sets `TMPDIR` and `--basetemp` under `.factory-tmp/pytest`.
13. **Keep the evidence short:** the red run with `--tb=line`, the green
    run's `pytest -q` summary and `git status --short`, about 4 KB.
14. **The judge sees only the diff and the gate results (D-037).** Every
    scenario is proved by a test in the diff that the declared `test` gate
    runs.
15. **Add no runtime skip.** A test skipped at run time fails CI's lane
    check unless declared; these tests need no skip.
16. **A timed `wait_condition` raises on expiry.** It raises
    `asyncio.TimeoutError` rather than returning, and every timed wait in
    `factory/workgraph/workflow.py` catches it. Uncaught in the hold, it
    reaches `_reap_finished` and kills the node an hour after an undelivered
    page.
17. **Two settles mean two records in a test world.** The real store upserts
    the row; `ScriptedWorld.record_verification` appends every call. A held
    attempt therefore leaves two entries in `world.records`. Assert on the
    last one, and on the count.
18. **The cap counts every re-score, and only the re-score waits.** The
    default is chosen per page from the one `rescore` counter, pressed and
    applied re-scores alike. A pressed RETRY past the cap still re-scores.
    The undelivered page's wait belongs before a re-score; a PAUSE_EPIC
    resolution, delivered or not, pauses at once.
19. **A hold's pause keeps the node's state.** Do not set
    `WAITING_OPERATOR` for the wait on a resume. `_drain_in_flight` skips a
    `WAITING_OPERATOR` node, so a kill would finish the epic while the held
    node's bracket is still open (constitution VI), and `_run_node`'s
    exception handler reads that state as a question park. Leave the state
    alone: the pause's drain and a kill's drain then wait on the node, and
    the hold sets `_epic_state` itself, as the ref-conflict path's pause
    does. Do not route a hold's PAUSE_EPIC through `_apply_ending_answer`:
    that parks the node, and a resume never rebuilds a parked node. Do not
    set `ending_answer` or append to `escalations` there either: a pause
    ends nothing, and `_page_the_operator` returns `None` for a node with an
    `ending_answer`, which would end the hold silently at the next page.

## Refinement Record

```yaml
version: 1
reviewed_revision: 8953a413081c03d282c033f2f3c2fcdab5d18718
stories:
  US1:
    tests:
    - path: tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py
      status: new
      disposition: add
      assertion: With a subscription judge in the shared registry and a gateway judge frozen for the epic, the real issue_attempt_key mints a non-empty key from a fake key proxy for a judge request carrying agent claude-code, route gateway and the judge's models, the real run_judge activity sends that key to a fake judge proxy in its Authorization header, the node passes and the history replays; with the files swapped the request carries route subscription, no key is minted and the subscription backend scores; a subscription judge's gateway fallback request carries route gateway and only the fallback alias and gets a non-empty key; a judge request with no agent or route is answered from the target's personas.d file when it names a target and from the shared file when it does not; the gateway backend with an empty or blank key raises a permanent JudgeUnavailableError naming the missing key with no request sent and one unavailable evaluation, and the activity raises a non-retryable JUDGE_UNAVAILABLE.
      decision: spec.md FR-001 to FR-004; D-124 in the spec's pull request
    - path: tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
      status: existing
      disposition: preserve
      assertion: test_an_unavailable_subscription_judge_falls_back_to_the_gateway_and_says_so still sees the fallback's key request with route gateway, models exactly the fallback alias, invocation and scoring job ids ending :fallback, and a non-empty key on the gateway scoring input.
      decision: spec.md FR-001
    - path: tests/test_subscription_routing.py
      status: existing
      disposition: preserve
      assertion: A subscription builder still mints no key and calls no key endpoint, and a gateway builder still gets both variables.
      decision: spec.md FR-002
    - path: tests/test_verify_activities.py
      status: existing
      disposition: preserve
      assertion: An unreachable proxy still raises a retryable JUDGE_UNAVAILABLE from the run_judge activity, with the key scrubbed from every message.
      decision: spec.md FR-004
    preserved_behavior:
    - A subscription-judged epic still sends its frozen judge's agent and route and mints no key, and a builder's key request is unchanged.
    - An outage of a reachable but failing gateway stays a retryable JUDGE_UNAVAILABLE carrying the subscription outage detail where it had one.
    - Until US2, an unavailable judge still composes as today.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py tests/test_288_us3_a_subscription_judge_falls_back_loudly.py tests/test_subscription_judge_workflow.py tests/test_subscription_routing.py tests/test_verify_activities.py tests/test_judge.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s yes for the deploy. One worker deploy after US2 merges serves both stories, with no attempt in flight. The first epic on the new worker whose target declares its own judge is the live proof: its judge key requests carry a route and its judge rows read PASS or FAIL.'
    writes:
    - factory/workgraph/workflow.py
    - factory/activities/usage_activities.py
    - factory/verify/judge.py
    - factory/verify/judge_transport.py
    - factory/activities/verify_activities.py
    - tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py
    - specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 315-a-story-lands-only-after-its-judge-scores-it
      other_story: US2
      disposition: merge_order
      reason: US2 adds the re-score suffix to the _scoring_job US1 changes, after US1 is merged.
    - path: factory/verify/judge.py
      other_spec: 315-a-story-lands-only-after-its-judge-scores-it
      other_story: US2
      disposition: merge_order
      reason: US2 rewrites the module docstring of the file whose gateway branch US1 changes, after US1 is merged.
    - path: factory/activities/verify_activities.py
      other_spec: 315-a-story-lands-only-after-its-judge-scores-it
      other_story: US2
      disposition: merge_order
      reason: US2 rewrites the gates-only clause of the run_judge docstring whose retry sentence US1 changes, after US1 is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_315_us2_an_unjudged_story_is_held.py
      status: new
      disposition: add
      assertion: An unavailable judge behind green gates records a FAIL row flagged judge_unavailable before raising one escalation naming the node, the attempt, the judge alias and its reason, offering RETRY, KILL, PAUSE_EPIC and KILL_EPIC with default RETRY, opens no landing pull request, and shows the node awaiting the operator with the hold note; RETRY with the judge restored re-scores the same diff once under :rescore1 with no second gate run or builder dispatch, records the attempt's row again as PASS and merges at attempt 1 and ladder ordinal 1; RETRY with the judge still down raises a second escalation; KILL ends the node KILLED; an undelivered page re-scores no sooner than the escalation timeout and merges, while an independent node at a cap of two merges before that re-score; a subscription judge with no fallback is held with one builder dispatch; a judge PASS or FAIL raises no hold and behaves as today; an epic stop during scoring raises no hold and one during the page cancels it; render_status shows the hold note and nodes_awaiting_operator lists the node; an expired escalation's notice names the record's default and the stale-press reply claims no kill; compose_result fails an unavailable judge only when judge_unavailable_blocks is true; a hold that ends without a score leaves a note offering none; a hold left unanswered re-scores under :rescore1 to :rescore3, then raises a page defaulting to PAUSE_EPIC whose expiry pauses the epic with the node still held and no fourth re-score, and the epic's resume re-scores it under :rescore4 and it merges; a RETRY pressed on a page defaulting to PAUSE_EPIC still re-scores, and a PAUSE_EPIC pressed on a hold pauses the epic with the node held until a resume re-scores it; a resume with the judge still down re-scores under :rescore4 and pages again without ending the node; an epic stop while paused with the node held kills the node and tears its key down once.
      decision: spec.md FR-005 to FR-014; Bryan 2026-12-18; D-124 in the spec's pull request
    - path: tests/test_interpreter.py
      status: existing
      disposition: replace
      assertion: test_an_unavailable_judge_passes_a_green_node_and_records_that_it_did keeps its name and, delivered with a KILL press, asserts the node KILLED, three run_judge calls, one judge key and one judge teardown, one escalation and a last record FAIL flagged judge_unavailable with the judge alias.
      decision: spec.md FR-005 to FR-009; D-124 in the spec's pull request
    - path: tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
      status: existing
      disposition: replace
      assertion: world_for gains pass-through delivered and press keywords; the unavailable case of test_a_failing_or_unavailable_fallback_does_not_pass, test_without_a_fallback_an_unavailable_judge_still_kills_the_node, test_an_outage_on_a_re_ask_keeps_the_answer_already_given and both cases of test_an_isolation_refusal_never_falls_back_and_says_so run delivered with a KILL press and keep every assertion, except that each held case reads its last of two records and asserts the count and the first record's FAIL, the two which asserted an empty attempt note now assert the hold note, the isolation test's log assertion matches the refusal clause, and the first gains one escalation for its unavailable case.
      decision: spec.md FR-007 and FR-011; D-124 in the spec's pull request
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: replace
      assertion: test_native_workflow_scores_without_a_gateway_key builds its exit-code-1 world delivered with a KILL press, reads its last of two records with the count and the first record's FAIL asserted, and keeps every other assertion.
      decision: spec.md FR-007; D-124 in the spec's pull request
    - path: tests/test_195_us5_scorer_boundary.py
      status: existing
      disposition: replace
      assertion: test_workflow_refusal_returns_unavailable_and_teardown builds its world delivered with a KILL press and keeps every assertion, KILLED within five seconds included.
      decision: spec.md FR-007; D-124 in the spec's pull request
    - path: tests/test_pr_messages.py
      status: existing
      disposition: preserve
      assertion: A stored row flagged judge_unavailable still renders its flag in a pull request body.
      decision: spec.md FR-005
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: A complete-input pipeline's unavailable judge still composes FAIL from a direct _verify call, with its provenance naming the outage, and raises no hold.
      decision: spec.md FR-007
    - path: tests/test_notify.py
      status: existing
      disposition: preserve
      assertion: Every escalation and resolution message other than the expiry footer, and every bridge reply other than the stale-press one, renders as before.
      decision: spec.md FR-012
    - path: tests/test_pressed_button_reaches_the_store.py
      status: existing
      disposition: preserve
      assertion: A press on an expired escalation is still refused as BridgeOutcome.EXPIRED and changes nothing in the store.
      decision: spec.md FR-012
    - path: tests/test_pause_is_not_a_kill.py
      status: existing
      disposition: preserve
      assertion: A PAUSE_EPIC pressed on a ladder escalation still parks its node, and a resume still leaves it parked while the undispatched nodes run.
      decision: spec.md FR-009 and FR-014
    - path: tests/test_142_us2_append_sites.py
      status: existing
      disposition: preserve
      assertion: A boundary that never starts a gate still escalates with the PAUSE_EPIC default.
      decision: spec.md FR-014
    preserved_behavior:
    - A judge PASS lands and a judge FAIL or RETRY goes to the ladder with the same budget, re-asks and gate-contradiction handling as today.
    - The exhausted ladder's answer handling behaves exactly as today through the shared helper.
    - US1's test module passes unedited.
    - A history recorded before the marker replays with the old verdict rule.
    - The external completion and landing recovery paths keep their own failure handling and raise no hold.
    - The boundary page keeps its PAUSE_EPIC default, and PAUSE_EPIC on any page but the judge hold still parks its node, which a resume leaves parked.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_315_us2_an_unjudged_story_is_held.py tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py tests/test_interpreter.py tests/test_288_us3_a_subscription_judge_falls_back_loudly.py tests/test_subscription_judge_workflow.py tests/test_195_us5_scorer_boundary.py tests/test_verify_activities.py tests/test_pr_messages.py tests/test_238_complete_review_input.py tests/test_notify.py tests/test_pressed_button_reaches_the_store.py tests/test_pause_is_not_a_kill.py tests/test_142_us2_append_sites.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, on Bryan''s yes for the deploy. The same single deploy as US1''s release serves this story. Until a judge outage happens on the new worker, the hold is proved by its tests alone, and the release reports it as not yet observed live.'
    writes:
    - factory/workgraph/workflow.py
    - factory/workgraph/models.py
    - factory/verify/models.py
    - factory/verify/judge.py
    - factory/activities/verify_activities.py
    - factory/notify/messages.py
    - factory/notify/service.py
    - docs/architecture.md
    - docs/subscription-judge.md
    - tests/test_315_us2_an_unjudged_story_is_held.py
    - tests/test_interpreter.py
    - tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
    - tests/test_subscription_judge_workflow.py
    - tests/test_195_us5_scorer_boundary.py
    - specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
