# Plan: Subscription builders run without launch friction

## Reviewed source

Reviewed at `e597fc4b` on `ergane-buildout`. Recheck every anchor by symbol at
the assignment base. The line numbers are hints.

- `factory/workgraph/builder_allowance.py:309` — `reserve_launch` (the only place a slot is spent)
- `factory/workgraph/builder_allowance.py:105` — `_state` (the strict state validator)
- `factory/workgraph/builder_allowance.py:165` — `initialize_allowance` (the policy digest is the token)
- `factory/workgraph/builder_allowance.py:184` — `read_allowance`
- `factory/workgraph/adapter.py:1286` — `_run_attempt` (calls `reserve_launch` just before the spawn)
- `factory/workgraph/models.py:501` — `AttemptContext` (closed field set; one field is added)
- `factory/workgraph/models.py:366` — `NodeRecord` (`launch_ordinal`, `ladder_ordinal` already live here)
- `factory/workgraph/prompt.py:146` — `OperatorAnswer` (question and answer text, no id)
- `factory/workgraph/workflow.py:2469` — `_run_node` (the attempt loop; trap 1)
- `factory/workgraph/workflow.py:746` — `NodeStatus`
- `factory/workgraph/workflow.py:1160` — `epic_status`
- `factory/cli/nouns/build.py:530` — `render_status`
- `tests/test_builder_launch_allowance.py:82` — `test_delivery_retries_questions_and_recovery_spend_the_same_cap` (preserved unedited; trap 4)

`MAX_BYTES` (`factory/workgraph/builder_allowance.py:25`) bounds the state file
at 32 KiB, and resume rows count toward it. The `_run_node` loop:
- sets `record.pending_question_id = question.id` when a node parks on a
  question;
- clears it when the answer arrives;
- stores the exchange as `record.operator_answer`;
- clears that right after the prompt is assembled, before the
  `AttemptContext` is built.

US4, US2 and US5 were reviewed at `bccc9269` on `ergane-buildout`, after
D-077 merged at `b362b6a2` and D-076 at `bccc9269`. `factory/` is unchanged
from `f37725cf` there.
These anchors are hints too. 137, 225, 256 and 258 also write
`factory/workgraph/workflow.py`, so resolve every workflow anchor by its symbol
at your assignment base.

**US4: the resolver and the handback.**

- `factory/workgraph/builder_allowance.py:204` — `resolve_owner` (US4 has landed: its environment and manifest checks now live in `_resolve_declared_owner`, at line 214, shared with `resolve_worker_owner`)
- `factory/workgraph/builder_allowance.py:249` — `resolve_allowance_owner` (the activity to mirror: `GRAPH_INVALID`, non-retryable)
- `factory/workgraph/builder_allowance.py:197` — `AllowanceOwnerRequest` (every field defaulted; reused as the resolver's input)
- `factory/workgraph/builder_allowance.py:287` — `validate_owner_binding` (since US4 landed, binds a Codex/subscription context with an owner admission and no allowance to the worker's owner; still returns at once with neither)
- `factory/workgraph/builder_allowance.py:309` — `reserve_launch` (US1's; unchanged here)
- `factory/workgraph/builder_allowance.py:44` — `_private`
- `factory/workgraph/builder_allowance.py:59` — `_read`
- `factory/workgraph/builder_credentials.py:23` — `BoundedCredentialLifecycle` (its `__init__` validates, then resolves the owner a second time from the allowance)
- `factory/workgraph/adapter.py:1286` — `_run_attempt` (US4 has landed: the binding check and the lifecycle now run when `context.launch_allowance is not None or context.codex_owner is not None`, at line 1341)
- `factory/workgraph/adapter.py:1894` — `_finalize_current` (hands the fenced candidate to the lifecycle, or to an identity function when there is none)
- `factory/workgraph/adapter.py:1929` — `_candidate_path` (falls back to the archive directory for a CLI with no `_credential_candidate`)
- `factory/workgraph/adapter.py:2359` — `_credential` (Codex: seeds from the owner's newest committed generation, or the bootstrap source; refuses a half declaration)
- `factory/workgraph/adapter.py:2430` — `_seed_home` (copies that credential into the node's home on every launch)
- `factory/activities/agent_activities.py:579` — `run_agent_attempt` (US4 has landed: the binding check before readiness runs for an allowance or an owner admission, at line 615)
- `factory/workgraph/codex_credential.py:178` — `admit` (`CredentialOwnerRoots`; creates `owner-manifest.json` on the first admission)
- `factory/workgraph/codex_credential.py:871` — `CodexOwnerDeclaration`
- `factory/workgraph/codex_credential.py:454` — `finalize_intent`
- `factory/workgraph/codex_credential.py:702` — `_commit_locked` (one generation directory per commit, never pruned)
- `factory/supervision/units.py:643` — `codex_owner_credential_path`
- `CODEX_OWNER_PATH_ENV` (`factory/supervision/units.py:158`) and `CODEX_BOOTSTRAP_SOURCE_ENV` (`factory/supervision/units.py:157`)
- `ACTIVITIES` (`factory/worker.py:116`): `resolve_allowance_owner` is registered at line 138.
- `tests/test_builder_launch_allowance.py:37` — `bounded` (the fixture to build on: a real owner, a held lease and both owner variables)
- `tests/test_builder_launch_allowance.py:168` — `test_resolution_refuses_declaration_drift_without_new_owner` (pins `resolve_owner`'s refusals; passes unedited)
- `tests/test_builder_launch_allowance.py:211` — `test_real_activity_refuses_stale_lease_before_readiness_or_child`
- `tests/test_builder_launch_allowance.py:228` — `test_direct_adapter_refuses_stale_lease_before_credential_discovery`
- `tests/test_builder_credential_lifecycle.py:33` — `test_actual_child_refresh_is_committed_after_every_fenced_ending`
- `tests/test_builder_credential_lifecycle.py:60` — `test_redelivery_uses_last_committed_refresh_not_bootstrap`
- `tests/test_builder_credential_lifecycle.py:72` — `test_unproved_current_group_preserves_owner_without_committing`
- `tests/test_builder_credential_lifecycle.py:161` — `test_typed_provider_rejection_quarantines_without_new_generation`
- `tests/stub_codex.py:99` — `write_control` (`refreshed_token=` rotates the child's refresh token)
- `tests/test_temporal_payload_shape.py:842` — `test_every_boundary_field_has_a_default_or_is_allowlisted`

**US2: ordinary dispatch.**

- `factory/workgraph/workflow.py:665` — `EpicInput` (`codex_owner` is never set by `build start`, the roadmap or the legacy CLI)
- `factory/workgraph/workflow.py:1031` — `__init__` (`self._codex_owner` starts `None`)
- `factory/workgraph/workflow.py:1237` — `run` (the allowance tokens and `resolve_allowance_owner` call, lines 1314 to 1331)
- `factory/workgraph/workflow.py:1855` — `_resolve` (fills the persona snapshot, rung personas included)
- `factory/workgraph/workflow.py:2132` — `_is_subscription_node` (route only; a Claude subscription persona answers True)
- `factory/workgraph/workflow.py:2469` — `_run_node` (admission at line 2577; the `AttemptContext` withholds the owner without an allowance at line 2753, while `owner_admission` at line 2755 does not)
- `factory/workgraph/workflow.py:3300` — `_acquire_codex_owner` (returns no admission when the epic has no owner, line 3309)
- `factory/workgraph/workflow.py:3364` — `_close_codex_owner_bracket` (`bounded` is keyed on the allowance, line 3372)
- `factory/workgraph/workflow.py:5602` — `_recovery_attempt` (four fields gated on the allowance, lines 5803 to 5813)
- `factory/workgraph/workflow.py:2368` — `_reap_finished` (turns the bounded `RuntimeError` into KILLED with its reason)
- `factory/workgraph/models.py:501` — `AttemptContext` (`codex_owner` and `owner_admission` already exist, defaulted)
- `factory/workgraph/models.py:312` — `ResolvedPersona` (carries `agent`, `route` and `launch_allowance`)
- `factory/supervision/worker_readiness.py:258` — `_check_builder` (no owner admission on a subscription route reads `unavailable`)
- `factory/supervision/worker_readiness.py:436` — `builder_readiness_refusal` (refuses on `unavailable`)
- `factory/supervision/worker_readiness.py:72` — `set_builder_owner_provider` (never called; out of scope)
- `factory/config.py:376` — `_build_persona` (an allowance is accepted only on a Codex/subscription builder, line 499)
- `factory/mergequeue/models.py:319` — `TargetRepoProfile` (`repo` at line 330 and `visibility` at line 332; it carries no organization-ownership field)
- `factory/mergequeue/models.py:344` — `from_readiness` (builds the profile from the forge's reading)
- `factory/mergequeue/forge.py:48` — `RepositoryDescription` (`is_in_organization`: observed, `None` when unavailable, "never inferred from a slug")
- `factory/mergequeue/governance.py:33` — `account_execution_finding` (D-057's cell: the wording and shape to mirror for the refusal)
- `APPROVED_TARGET` (`factory/mergequeue/governance.py:10`) and `APPROVED_VISIBILITY` (`factory/mergequeue/governance.py:12`): D-057's constants, which stay PaperPelican's.
- `factory/mergequeue/governance.py:81` — `observation_from_reading` (reads `is_in_organization` with `getattr`)
- `factory/workgraph/workflow.py:1783` — `_onboard_target` (the profile `run` already holds at epic start)
- `tests/test_interpreter.py:890` — `ScriptedWorld` (its default `onboard_profile` is a public fixture repository)
- `tests/test_190_us3_governance.py:48` — `test_d057_appends_after_d056_and_keeps_the_private_cell_closed` (D-057's cell stays closed; passes unedited)
- `tests/test_interpreter.py:1313` — `activities` (`ScriptedWorld`'s shared activity set)
- `tests/test_interpreter.py:2045` — `run_epic`
- `tests/test_239_recorded_persona_snapshot.py:28` — `registry_file` (debugger and closer are Codex/subscription with no allowance)
- `tests/test_239_recorded_persona_snapshot.py:47` — `RecordedWorld`
- `tests/test_239_recorded_persona_snapshot.py:300` — `test_recorded_subscription_launch_uses_exact_owned_credential_and_finite_allowance` (the end-to-end harness to clone; it admits then releases a fresh owner at lines 324 and 325)
- `tests/test_builder_reasoning_effort.py:173` — `test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort` (its no-allowance case runs Codex/subscription personas on `ScriptedWorld`)
- `tests/test_builder_reasoning_effort.py:252` — `test_unsettled_bounded_owner_stops_before_further_verification` (the retained-owner pattern for US2-S5)
- `tests/test_180_us2_owner_bracket.py:317` — `test_unproved_fence_retains_lease_for_recovery` (a supplied owner with no allowance keeps today's quiet retain)
- `tests/test_180_us1_stop_before_attempt.py:276` — `test_gateway_continues_while_subscription_owner_is_busy`

**US5: the wait.**

- `factory/workgraph/workflow.py:3300` — `_acquire_codex_owner` (the one-second `workflow.sleep` is at line 3341)
- `factory/workgraph/workflow.py:5037` — `_poll_landing` (the `wait_condition(lambda: self._kill_requested, timeout=...)` pattern to copy)
- `_ISSUE_KEY_RETRIES` (`factory/workgraph/workflow.py:427`): the admission activity's retry policy, unchanged.
- `factory/workgraph/codex_credential.py:837` — `CredentialBusy` (`retry_after_s` 1.0, unchanged)
- `factory/workgraph/codex_credential.py:970` — `admit_codex_owner` (turns `CredentialOwnerBusy` into a BUSY answer)
- `tests/test_180_us1_stop_before_attempt.py:114` — `OwnerScriptedWorld` (the harness: real admission and release, observed)
- `tests/test_180_us1_stop_before_attempt.py:151` — `run_owner_kill`
- `tests/test_180_us1_stop_before_attempt.py:383` — `test_kill_after_busy_redelivery_opens_no_attempt` (passes unedited)
- `tests/test_238_complete_review_input.py:444` — `dispatched_prompt` (forces one patch id off and delegates the rest)

## US1 design

**The context field.** Add one defaulted field to `AttemptContext`:
`resumes_question: str | None = None`. It is the id of the answered question
this launch carries back. It is a payload field, so the default keeps old
histories decoding (`tests/test_temporal_payload_shape.py`).

**The workflow.** In `_run_node`, carry the answered question's id with the
answer:
- add a defaulted `question_id: str = ""` to `OperatorAnswer`, set from the
  `question.id` that was pending when the answer arrived; or
- add a `NodeRecord` field the answer branch sets and the next context
  build consumes.

Either way, keep the answer and its id on the record until a launch that
carries them **starts an agent**. Today `record.operator_answer = None` runs
right after prompt assembly. Move the clearing to after the adapter returns
for a launch that started (trap 1), so that a `_LaunchFailed` pass leaves
both in place for the retry's prompt and context. Pass the id as
`resumes_question` on every launch that carries the answer. The expiry branch never sets it, and neither do launch retries,
recovery launches, nor the recovery path's own `AttemptContext` (trap 2).
The value is pure workflow data, so it replays identically. No
`workflow.patched` is needed because no command changes, only an activity
input's contents.

**The allowance.** Teach `_state` one optional top-level key, `resumes`: a
list of rows `{question_id, invocation_id, session_id, reserved_at}`. It is
absent from every file written before this change, and absence means
empty. Validate the rows as strictly as `launches` rows:
- exact keys;
- non-empty strings, each no longer than 2048;
- no `question_id` with more rows than the policy's `limit`;
- no `(invocation_id, session_id)` repeated across `launches` and `resumes`
  together.

Do not change the policy, its digest or `limit`'s bounds.

In `reserve_launch`, after every existing identity, owner, model, effort and
target check passes:
- **A context with `resumes_question` set:** append a resume row instead of
  a slot. This happens even when the slots are exhausted. It is refused once
  that question already has `limit` rows. Each pre-start retry is a new loop
  pass with a new invocation id (167), so rows are bounded by count, not by
  invocation. Return a distinguishable value, for example `0`, so the caller
  can tell "admitted, uncharged" from slot 1.
- **Every other context:** behaves exactly as today.

The row is written under the same lock, before the spawn, and is never
removed. That is the never-refund rule (trap 3).

**Status.** Add defaulted `launch_ordinal` and `ladder_ordinal` to
`NodeStatus`, filled from the record in `epic_status`. In `render_status`,
print `ladder <n>` beside `attempt <n>` when the two differ, so a node that
asked a question reads, for example, `attempt 4  ladder 3`.

**Tests** in `tests/test_252_us1_answered_resume_is_not_charged.py`:

- **S1, S2 and S4.** Reuse the `bounded` fixture pattern from
  `tests/test_builder_launch_allowance.py`: a real allowance file, the real
  owner lease and `ERGANE_CODEX_OWNER_PATH`. Cover:
  - three charged launches, then an admitted resume;
  - further resumes for the same question admitted up to `limit`, then
    refused;
  - a plain launch refused as exhausted;
  - an old-format file read and rewritten with its digest unchanged;
  - damaged resume rows refused, parametrized.
- **S3.** Use the interpreter harness. Model on
  `tests/test_answered_question_unparks_the_node.py` for the
  answered-question flow, and on
  `test_an_expired_question_still_re_enters_the_ladder_as_a_fail` for the
  expiry. Record every `AttemptContext` the scripted agent activity
  receives, and assert `resumes_question` on each.
- **S5.** `render_status` over the JSON round trip of a status whose
  ordinals differ.

`tests/test_builder_launch_allowance.py`, `tests/test_launch_is_not_an_attempt.py`
and `tests/test_answered_question_unparks_the_node.py` must pass unedited.

**Evidence** in `specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md`:
the failing control on your unchanged base (a fourth launch after an answer
is refused as exhausted), then the passing run.

**Writes**:
- `factory/workgraph/builder_allowance.py`
- `factory/workgraph/models.py`
- `factory/workgraph/prompt.py`
- `factory/workgraph/workflow.py`
- `factory/cli/nouns/build.py`
- `tests/test_252_us1_answered_resume_is_not_charged.py`
- `specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py tests/test_builder_launch_allowance.py tests/test_launch_is_not_an_attempt.py tests/test_answered_question_unparks_the_node.py tests/test_temporal_payload_shape.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One mechanism, the uncharged resume, plus its status reading. Expect about
25 to 35 KB. If it passes 60 KB, stop and ask rather than trimming docstrings
to fit.

## US4 design

US4 changes no workflow code. Nothing in production carries an owner without
an allowance until US2 lands, so on its own this story is inert. Its proof is
at the adapter and activity level.

**The resolver.** In `builder_allowance.py`, move the environment and
manifest checks out of `resolve_owner` (landed in US4 as `_resolve_declared_owner`) into one private
helper that both callers use. Keep every refusal and its wording: the
`resolve_owner` tests pass unedited. `resolve_owner` still reads the
allowance's policy and passes its `owner_directory`, `owner_id` and `host_id`.

Add `resolve_worker_owner`, which reads only the worker's two variables:

- Neither `ERGANE_CODEX_OWNER_PATH` nor `ERGANE_CODEX_BOOTSTRAP_SOURCE` set:
  return `None`. That is today's behaviour, and the Operator kept it: it is
  the spec's known gap (trap 21).
- Exactly one set: refuse, naming both, as `_credential` already does.
- Both set: the owner path and the source must be absolute and canonical. The
  owner id is the owner path's name, the host id its parent's name, and the
  operator state root its grandparent. When `owner-manifest.json` exists,
  apply the same checks as `resolve_owner` and return the manifest's
  generation. When it does not, answer generation 1 at dispatch, because the
  first admission creates it. At a launch, refuse a missing manifest, because
  admission has already run (trap 13).

Add the activity `resolve_worker_codex_owner`. It takes
`AllowanceOwnerRequest` with empty `policy_digests`, refuses a non-empty one,
returns `CodexOwnerDeclaration | None`, and raises `GRAPH_INVALID`,
non-retryable, on any refusal, as `resolve_allowance_owner` does. Register it
in `ACTIVITIES` beside `resolve_allowance_owner`. Nothing calls it in US4.

**The binding.** `validate_owner_binding` returns the declaration it checked:

- With `launch_allowance`: unchanged.
- Without one, with `codex_owner`: require `agent == "codex"` and route
  `subscription`, resolve the worker's owner in launch mode, refuse `None`,
  then run the same lease comparison.
- With neither: return `None`, as today.

`BoundedCredentialLifecycle.__init__` uses the declaration that call returns
instead of resolving the allowance a second time. Rewrite the module
docstring's first line: the handback is for every owner-leased Codex delivery,
not only bounded ones.

**The gates.** In `_run_attempt` and `run_agent_attempt`, run the binding
check, and in the adapter the lifecycle, when the context carries an allowance
**or** an owner admission. `reserve_launch` stays keyed on the allowance alone.
Don't touch `_state` or `reserve_launch`: they are US1's (trap 27).

**Tests** in `tests/test_252_us4_worker_owner_handback.py`:

- A `declared` fixture built on `bounded`, returning its context with
  `launch_allowance=None` and keeping the token for S1's reservation check.
  Import the fixtures as `tests/test_builder_credential_lifecycle.py` does.
- **S1 to S3.** Copy the lifecycle tests named in the anchors, over
  `declared`: every fenced ending, redelivery from the committed generation,
  provider rejection and the unproved fence.
- **S4.** A stale lease, unset variables and a gateway context, through the
  real activity and through the adapter directly, each with the next stage
  monkeypatched to fail the test if it is reached.
- **S5.** The resolver under `ActivityEnvironment`, for each declaration, with
  the owner root's bytes compared before and after.
- **S6.** A context with no owner admission and no variables writes no
  `journal.jsonl`. The allowance and lifecycle files pass unedited.

**Evidence** in `specs/252-subscription-builders-run-without-launch-friction/artifacts/us4-evidence.md`:
the failing control on your base (a no-allowance context with an owner
admission and a rotating child commits nothing, so there is no
`journal.jsonl`), then the passing run.

**Writes**:
- `factory/workgraph/builder_allowance.py`
- `factory/workgraph/builder_credentials.py`
- `factory/workgraph/adapter.py`
- `factory/activities/agent_activities.py`
- `factory/worker.py`
- `tests/test_252_us4_worker_owner_handback.py`
- `specs/252-subscription-builders-run-without-launch-friction/artifacts/us4-evidence.md`

**Development**: `uv run pytest -q tests/test_252_us4_worker_owner_handback.py tests/test_builder_launch_allowance.py tests/test_builder_credential_lifecycle.py tests/test_155_us3_codex_subscription.py tests/test_temporal_payload_shape.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

Expect about 25 to 30 KB, most of it the test file. If it passes 60 KB, stop
and ask rather than trimming docstrings to fit.

## US2 design

US2 lands only after US1 and US4 have merged (trap 9).

**One patch id, one flag.** In `run`, right after the allowance branch, work
out whether the persona snapshot names a Codex/subscription persona:
`agent == "codex"` and `effective_route(route, agent) == ROUTE_SUBSCRIPTION`
over `self._personas.values()`. Only then call
`workflow.patched("codex-owner-from-worker")`. When it answers True:

- With no allowance tokens and no `request.codex_owner`, set
  `self._codex_owner` from `resolve_worker_codex_owner` with
  `AllowanceOwnerRequest((), graph.target_repo)` under `_FAST`. A refusal fails
  the epic here, before any node dispatches.
- Set `self._owner_handback` when the epic now has an owner, from the worker
  or from an allowance, and `request.codex_owner` is `None`. Initialize it to
  `False` in `__init__`.

**Carriage.** Add one helper. It answers True when the routing names an
allowance, or when `_owner_handback` is set and the routing is
Codex/subscription. Use it in three places:

- `_run_node`'s `AttemptContext`, for `codex_owner`.
- `_recovery_attempt`'s four allowance-gated fields: `invocation_id`,
  `readiness_requirements`, `codex_owner` and `owner_admission`.
- `bounded` in `_close_codex_owner_bracket`.

**Admission.** In `_acquire_codex_owner`, change only its head. When
`_owner_handback` is set, admit only Codex agents; otherwise keep
`_is_subscription_node` exactly. Leave the rest of the function alone: its wait
is US5's (trap 26).

**The target.** Add `is_in_organization: bool | None = None` to
`TargetRepoProfile`, filled in `from_readiness` from
`getattr(reading, "is_in_organization", None)`, as `observation_from_reading`
reads it. It is defaulted, so older payloads decode. In `run`, when
`_owner_handback` is set, compute the refusal once from the profile
`_onboard_target` returned. It is `None` only for one of the two admitted
targets (D-080). For `bryantharpeorg/ergane`, all three must hold: `repo` is
exactly that, `is_in_organization is True`, and `visibility` is `private`
ignoring case. For `bryantharpeorg/plate-solver`, two must hold: `repo` is
exactly that and `is_in_organization is True`; its visibility is not read,
because it is public. Otherwise it names each failed fact, in the shape of
`account_execution_finding`. Keep the two targets, and which of them requires
private visibility, as one constant in `workflow.py` (trap 21), and don't
touch D-057's constants. At the head of
`_acquire_codex_owner`, before admission, raise that refusal as a
non-retryable `GRAPH_INVALID` `ApplicationError` for a persona with no
allowance. `_reap_finished` then ends the node KILLED with it, before any key
or child. An allowance-bound launch is not checked here, because its
allowance already binds its `target_repo`. A launch with no owner never
reaches the check.

**The harness.** In `ScriptedWorld.activities`, register a
`resolve_worker_codex_owner` stub that logs its request and returns `None`
(trap 11). Use the real activity only in the new test, with the variables set
by `monkeypatch`.

**Tests** in `tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py`.
Set every epic's `onboard_profile` to the organization-owned private
`bryantharpeorg/ergane`, except in S7's other cases:

- **S1 and S2.** Clone the end-to-end harness of
  `test_recorded_subscription_launch_uses_exact_owned_credential_and_finite_allowance`.
  Make the implementer Codex/subscription, arm no allowance, and override
  `resolve_worker_codex_owner` with the real activity. Read the scheduled
  activity order from the history. us1's control rotates the refresh token
  and us2's does not, so `generations/2` proves us2 was seeded from
  `generations/1`.
- **S3.** `RecordedWorld` with each environment variant and the real
  resolver. Read the scheduled activity names from the history, as
  `test_kill_after_busy_redelivery_opens_no_attempt` does.
- **S4.** The S1 harness with an allowance initialized and pinned on the
  debugger only, and the implementer Codex/subscription without it.
- **S5.** The retained-owner pattern of
  `test_unsettled_bounded_owner_stops_before_further_verification`, with the
  owner coming from the worker instead of an allowance.
- **S6.** `Replayer` over the S1 history, and over a history made with
  `codex-owner-from-worker` forced off as `dispatched_prompt` forces a patch.
  Commit no recorded history.
- **S7.** The S3 harness with four refused profiles (another repository,
  `bryantharpeorg/ergane` public, `bryantharpeorg/ergane` with
  `is_in_organization` `False`, and `bryantharpeorg/plate-solver` with
  `is_in_organization` `False`) and the two admitted ones
  (`bryantharpeorg/ergane` organization-owned and private,
  `bryantharpeorg/plate-solver` organization-owned and public). Read the
  node's reason and the scheduled activity names.

**Evidence** in `specs/252-subscription-builders-run-without-launch-friction/artifacts/us2-evidence.md`:
the failing control on your base (the S1 epic schedules no resolver and its
contexts carry no owner), then the passing run.

**Writes**:
- `factory/workgraph/workflow.py`
- `factory/mergequeue/models.py`
- `tests/test_interpreter.py`
- `tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py`
- `specs/252-subscription-builders-run-without-launch-friction/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_239_recorded_persona_snapshot.py tests/test_builder_reasoning_effort.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_builder_launch_allowance.py tests/test_190_us3_governance.py tests/test_temporal_payload_shape.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

Expect about 34 to 42 KB, most of it the end-to-end test. If it passes 60 KB,
stop and ask.

## US5 design

**The wait.** In `_acquire_codex_owner`, count the BUSY answers of this
acquisition in a local. After a BUSY answer, when
`workflow.patched("codex-owner-busy-backoff")` answers True, wait
`min(result.busy.retry_after_s * 2 ** busy, OWNER_BUSY_WAIT_CAP_S)` seconds with
`workflow.wait_condition(lambda: self._kill_requested, timeout=...)`, catching
`asyncio.TimeoutError`, as `_poll_landing` waits. Otherwise keep today's
`workflow.sleep`. The loop's head already returns `killed_before_attempt` on a
kill. Add the module constant `OWNER_BUSY_WAIT_CAP_S = 60.0` beside
`_ISSUE_KEY_RETRIES`. Don't change `CredentialBusy`, `CredentialOwnerBusy`,
`admit_codex_owner`, or the two test-only workflows in `codex_credential.py`
that carry their own one-second wait.

**Tests** in `tests/test_252_us5_owner_busy_backoff.py`, on
`OwnerScriptedWorld` with `subscription_registry` and a supplied owner, as
`run_owner_kill` builds them. That keeps US5 independent of US2.

- Hold the owner with a lease admitted in the test, as
  `test_gateway_continues_while_subscription_owner_is_busy` does.
- Release that lease from an admission wrapper on the tenth BUSY answer.
- Read the timers from the history's `timer_started_event_attributes`.
- **S2.** Count history events from the first BUSY admission's scheduled
  event to the admitting one's, divided by the sum of the timers between them
  in minutes. Do it once with the patch and once forced off, and paste both
  rates.
- **S3.** Advance with the test environment's `sleep` until the node waits on
  a timer of 32 seconds or longer, then signal `kill_epic` (trap 25).
- **S4.** `Replayer` over both histories.

**Evidence** in `specs/252-subscription-builders-run-without-launch-friction/artifacts/us5-evidence.md`:
the failing control on your base (ten one-second timers and the measured
rate), then the passing run with both rates.

**Writes**:
- `factory/workgraph/workflow.py`
- `tests/test_252_us5_owner_busy_backoff.py`
- `specs/252-subscription-builders-run-without-launch-friction/artifacts/us5-evidence.md`

**Development**: `uv run pytest -q tests/test_252_us5_owner_busy_backoff.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_159_us2_codex_owner.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

Expect about 12 to 16 KB.

## Named traps

1. **The answer is cleared before its launch is known to have started.**
   `_run_node` sets `record.operator_answer = None` right after prompt
   assembly, before the key is issued, the context is built or the adapter
   runs. A launch that fails before the agent starts goes back through the
   loop (`continue` after `_LaunchFailed`), and that pass's prompt has no
   answer. This is the second defect behind 235. The answered question's
   id is also cleared from `pending_question_id` when the node un-parks.
   Keep both until an agent has started. Prove it with a scripted launch
   failure on the answered attempt: assert on the retry's prompt *and* its
   context. A test that checks only the first launch passes against today's
   code.
2. **Only the answer's own launch is uncharged.** D-061 and Principle XI
   bind "three producing attempts… across ordinary retries and recovery".
   - A launch retry after a failed spawn (167's `launch_failures` path) is
     charged, *unless* it re-carries an answer. A retry that re-carries an
     answer keeps `resumes_question`, so the allowance records it uncharged
     under the same question, up to `limit` rows. Otherwise an answered
     launch that fails to spawn on an exhausted allowance would strand the
     answer again, which is 235's failure one level down.
   - Recovery and debugger launches are charged.
   - The attempt after an *expired* question is a new attempt that already
     spent a ladder FAIL, and is charged.

   Set `resumes_question` on the answer's own launch, and on its retries
   and redeliveries, never on any other.
3. **Never refund, never reset.** The module's own contract says a
   reservation is durable before the child launches and is never refunded
   after an uncertain outcome. A resume row follows the same rule. Do not
   delete it if the launch fails, and do not let a damaged file read as
   empty.
4. **The existing "question-restart" assertion stays true.**
   `test_delivery_retries_questions_and_recovery_spend_the_same_cap` reserves
   a fourth launch with a new session and **no** answered question, and
   expects "exhausted". That is the expired-question case, and it must still
   refuse. Do not edit or rename that test. Add the answered case beside it
   in the new file.
5. **The policy digest is the token.** Adding `resumes` to the *state*, not
   the *policy*, keeps every armed token valid. Any change to the policy's
   keys changes the digest and strands every allowance in flight.
6. **An old worker reading a new file fails closed.** Today's `_state`
   refuses unknown top-level keys, so a worker deployed before this change
   refuses an allowance that has a resume row. That is the safe direction.
   It means the change reaches the floor only through a between-epics
   redeploy (`ergane worker deploy`), never under a live epic.
7. **Do not touch the other two problems.** No owner provider, no
   `set_builder_owner_provider` call, no pool, no change to the limit's
   1-to-3 bound and no poll interval. Those are US4's, US2's and US5's, or
   stay under Deferred.
8. **The judge sees only the diff.** Paste the failing control from your
   base, then the passing run, into the evidence file.

Traps 9 to 27 are for US4, US2 and US5.

9. **Do not land carriage before handback.** Today a subscription Codex
   launch without an allowance is refused by readiness, because it carries no
   owner admission. US2 lifts that refusal. If US2 reached the floor without
   US4, those launches would pass readiness, seed from the owner and run with
   no handback. The first refresh-token rotation would then be lost, and the
   next launch would fail authentication. That is why US2 is
   `depends_on_merged: [US1, US4]`. US4 alone is inert: until US2, no context
   carries an owner without an allowance.
10. **Codex only.** `_is_subscription_node` reads the route alone, so a Claude
    subscription persona answers True. If such a persona carried the Codex
    owner, the adapter's handback would take its candidate from
    `_candidate_path`'s archive-directory fallback. `_build_persona` enforced
    "Codex only" for allowances; nothing enforces it for a worker-declared
    owner unless you do. Gate the declaration, the admission predicate, the
    carriage and the binding check on `agent == "codex"`.
11. **The shared-harness stub.** With the patch on, every scripted epic whose
    snapshot names a Codex/subscription persona schedules the resolver at
    start. `registry_file` gives every `RecordedWorld` epic a
    Codex/subscription debugger and closer, and `ScriptedWorld` registers no
    resolver, so those epics would wait forever for a worker that serves it.
    Register a stub that returns `None` in `ScriptedWorld.activities`. Never
    register the real activity there: it reads this process's environment,
    and a test that resolved the real owner would touch the Operator's owner
    directory. The gate scrubs `ERGANE_CODEX_*`, but a developer's shell may
    not.
12. **Only an activity can read the worker's environment.** The workflow
    cannot, because that would not be deterministic. The CLI cannot either:
    it runs in the Operator's shell, and `scripts/ergane-env.sh` exports no
    Codex variable. That is why the declaration is an activity, and why
    `EpicInput.codex_owner` stays unset by every dispatch path.
13. **The manifest exists only after the first admission.** `resolve_owner`
    reads `owner-manifest.json`, but `CredentialOwnerRoots.admit` is what
    writes it. At dispatch, answer generation 1 for a missing manifest. At a
    launch, refuse it. To set up a fresh owner, admit and then release it, as
    `test_recorded_subscription_launch_uses_exact_owned_credential_and_finite_allowance`
    does at lines 324 and 325. The Operator reports that tharpebox's owner was
    initialized on 2026-10-14. The resolver's tolerance covers the worker
    path only. An allowance-bound epic on a fresh host still refuses at start,
    so
    `supervision/a-new-hosts-codex-owner-is-never-declared-so-the-first-allowance-bound-epic-refuses-at-start`
    stays open. Don't add it to `fixes:`.
14. **A half declaration refuses.** One variable without the other is a
    deployment error. `_credential` already refuses it at launch, and the
    resolver must refuse it at epic start. It must never fall back to
    discovery.
15. **A retained owner stops every subscription builder on the host.** When a
    handback cannot be proved, `_close_codex_owner_bracket` raises,
    `_reap_finished` ends the node KILLED, and the lease is not released.
    `release_codex_owner` refuses while `builder-current.json` exists. Under an
    allowance that bit three launches. Now it can follow any launch, including
    a provider refusal, which quarantines the candidate and keeps the owner.
    No CLI verb clears it. The rule is right; don't soften it. Every waiting
    builder then polls the owner, which is US5's reason.
16. **Today's refusal is readiness, not the allowance.** `_check_builder`
    reads the attempt's `owner_admission`, and `builder_readiness_refusal`
    blocks on `unavailable`. Carrying the admission is what satisfies it. Don't
    wire `set_builder_owner_provider`: it is the scorer's seam, and nothing
    here needs it.
17. **A mixed epic is already unsafe today.** When one persona names an
    allowance and another Codex/subscription persona does not, the second is
    admitted and passes readiness, because `_run_node` sets `owner_admission`
    without checking for an allowance. But it is not handed the owner, so it
    runs with no handback. US2's carriage closes this, and US2-S4 proves it.
18. **The patch ids.** US2 uses `codex-owner-from-worker` and US5 uses
    `codex-owner-busy-backoff`. They are distinct, and neither is ever renamed
    or reused. Evaluate US2's only behind the snapshot predicate, so that
    gateway-only epics record no marker. An owner supplied with `EpicInput`,
    which only tests do, keeps today's semantics, and
    `test_unproved_fence_retains_lease_for_recovery` passes unedited.
19. **One owner means one builder at a time.** The owner bracket is held for
    the whole agent run and closed in `_run_node`'s `finally`. Two
    Codex/subscription nodes in flight, in one epic or two, serialize. US5
    makes the waiting cheap, not short. The pool is deferred.
20. **Generations accumulate.** `_commit_locked` writes one directory per
    commit and nothing prunes them. That was one directory per allowance
    launch; it is now one per subscription launch. It is small, and left
    alone here.
21. **Both of the Operator's rulings are fixed; don't reopen them.**
    - **The target is enforced.** It applies to an allowance-free
      Codex/subscription launch that carries the owner. The allowance's own
      `target_repo` check, in `resolve_owner` and `reserve_launch`, stays
      exactly as it is. Read organization ownership from the forge's
      observation, never from the slug's owner part, as `RepositoryDescription`
      requires. The two admitted targets are one new constant: the private
      `bryantharpeorg/ergane`, and `bryantharpeorg/plate-solver` with its
      visibility unread (D-080, constitution 2.19.0). D-057's
      `APPROVED_TARGET` stays PaperPelican's.
    - **The ambient login is kept: it is the spec's known gap.** With
      neither variable set, the resolver answers `None` and a launch still
      discovers a login on the worker host. Don't "fix" that here, and don't
      apply the target check to it.
      `workgraph/a-codex-launch-with-no-declared-owner-falls-back-to-the-operators-own-login`
      tracks it.
22. **Deploy between epics.** A worker older than US4 cannot serve the
    resolver, and a worker older than US2 or US5 replays new histories
    without their patch branches. The changes reach the floor only through
    `ergane worker deploy` at a boundary, never under a live epic.
23. **Other specs write the same workflow.** 137, 225, 256 and 258 also write
    `factory/workgraph/workflow.py`. Re-anchor by symbol at your base, and
    don't merge their work into yours.
24. **The judge sees only the diff.** Paste each story's failing control from
    your base, then its passing run, into its evidence file. US5's two rates
    are numbers you measured; paste them, don't estimate them.
25. **Time skipping only advances while something awaits.** It skips while a
    client awaits a workflow result, or while the test awaits the
    environment's `sleep`. A test that polls a condition pays every timer in
    real seconds. Never pass `timeout=None` or `0` to `wait_condition`: `None`
    creates no timer, and `0` raises at once.
26. **US2 and US5 share `_acquire_codex_owner`.** They are declared
    `concurrent_with` each other. US2 changes only the function's head (the
    admission condition and the target refusal), and US5 only the wait at its
    foot, so the hunks stay apart. Change nothing else there. US1 declares no
    concurrency with US5, and US5 waives that pair from its own side. US1
    never touches `_acquire_codex_owner`.
27. **US1 and US4 share `builder_allowance.py`, and run concurrently.** The
    Operator declared them `concurrent_with` each other. US1 owns `_state` and
    `reserve_launch`. US4 owns `resolve_owner`, `validate_owner_binding` and
    the new resolver. Neither may touch the other's functions, and US4 adds
    its new functions above `validate_owner_binding`, never between it and
    `reserve_launch`. Whichever lands second rebases onto the other's change.
    If the merge queue rejects it for a conflict, that is a broken boundary,
    not a code defect.

## Refinement Record

```yaml
version: 1
reviewed_revision: bccc92699a63e95990eda45f2aa19a0d519a1634
stories:
  US1:
    tests:
    - path: tests/test_252_us1_answered_resume_is_not_charged.py
      status: new
      disposition: add
      assertion: A launch naming an answered question is admitted uncharged once per question even when slots are exhausted, every other launch is charged as before, old allowance files still read with their digest, malformed resume state is refused, the workflow names the question only on the answer's own launch, and status shows ladder beside attempt.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-075
    - path: tests/test_builder_launch_allowance.py
      status: existing
      disposition: preserve
      assertion: Exactly three charged launches across processes; retries, recovery and an unanswered question restart spend the same cap; damaged files never reset or authorize.
      decision: spec.md FR-003
    - path: tests/test_launch_is_not_an_attempt.py
      status: existing
      disposition: preserve
      assertion: A launch failure consumes no ladder attempt and stays bounded.
      decision: spec.md FR-003
    - path: tests/test_answered_question_unparks_the_node.py
      status: existing
      disposition: preserve
      assertion: An answered park re-dispatches with the exchange in the prompt; an expired question re-enters the ladder as a FAIL.
      decision: spec.md FR-004
    preserved_behavior:
    - The allowance policy, its digest, its limit bounds and the never-refund rule are unchanged.
    - Retries, recovery and the attempt after an expired question are charged.
    - No owner-provider, pool or poll change.
    checks:
      development:
      - uv run pytest -q tests/test_252_us1_answered_resume_is_not_charged.py tests/test_builder_launch_allowance.py tests/test_launch_is_not_an_attempt.py tests/test_answered_question_unparks_the_node.py tests/test_temporal_payload_shape.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics, because an older worker fails closed on a file with a resume row'
    writes:
    - factory/workgraph/builder_allowance.py
    - factory/workgraph/models.py
    - factory/workgraph/prompt.py
    - factory/workgraph/workflow.py
    - factory/cli/nouns/build.py
    - tests/test_252_us1_answered_resume_is_not_charged.py
    - specs/252-subscription-builders-run-without-launch-friction/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 252-subscription-builders-run-without-launch-friction
      other_story: US2
      disposition: merge_order
      reason: US2 edits _run_node's AttemptContext call and the owner bracket in the same module, and is declared depends_on_merged on US1.
    - path: factory/workgraph/builder_allowance.py
      other_spec: 252-subscription-builders-run-without-launch-friction
      other_story: US4
      disposition: concurrent
      reason: The Operator runs US1 and US4 together; US1 edits only _state and reserve_launch, and US4 only resolve_owner, validate_owner_binding and new functions above them.
    open_questions: []
  US4:
    tests:
    - path: tests/test_252_us4_worker_owner_handback.py
      status: new
      disposition: add
      assertion: A Codex/subscription launch that carries an owner admission and no allowance commits its rotated credential as the owner's next generation after every fenced ending, the next delivery seeds from it, a rejection or unproved fence keeps the owner, a stale lease, absent declaration or non-Codex context is refused before readiness and discovery, and the resolver answers each worker declaration without writing.
      decision: spec.md FR-007 to FR-010; docs/decisions.md D-077
    - path: tests/test_builder_launch_allowance.py
      status: existing
      disposition: preserve
      assertion: Allowance reservations, owner resolution refusals and stale-lease refusals are unchanged.
      decision: spec.md FR-010
    - path: tests/test_builder_credential_lifecycle.py
      status: existing
      disposition: preserve
      assertion: The allowance-bound handback commits, quarantines and retains exactly as before.
      decision: spec.md FR-007, FR-010
    - path: tests/test_155_us3_codex_subscription.py
      status: existing
      disposition: preserve
      assertion: A subscription Codex launch with no owner admission seeds its home and runs as before.
      decision: spec.md FR-010
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every record the new activity puts on the wire has defaults or an allowlist entry.
      decision: spec.md FR-009
    preserved_behavior:
    - reserve_launch, _state, the allowance policy and its digest are untouched.
    - resolve_owner keeps every refusal and its wording.
    - A launch with no owner admission runs exactly as before, with no handback.
    - No workflow code changes, so nothing in production carries an owner without an allowance until US2.
    checks:
      development:
      - uv run pytest -q tests/test_252_us4_worker_owner_handback.py tests/test_builder_launch_allowance.py tests/test_builder_credential_lifecycle.py tests/test_155_us3_codex_subscription.py tests/test_temporal_payload_shape.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics so the resolver is served before US2 dispatches anything that calls it'
    writes:
    - factory/workgraph/builder_allowance.py
    - factory/workgraph/builder_credentials.py
    - factory/workgraph/adapter.py
    - factory/activities/agent_activities.py
    - factory/worker.py
    - tests/test_252_us4_worker_owner_handback.py
    - specs/252-subscription-builders-run-without-launch-friction/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/builder_allowance.py
      other_spec: 252-subscription-builders-run-without-launch-friction
      other_story: US1
      disposition: concurrent
      reason: The Operator runs US4 and US1 together; US4 edits only resolve_owner, validate_owner_binding and new functions above them, and US1 only _state and reserve_launch.
    open_questions: []
  US2:
    tests:
    - path: tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py
      status: new
      disposition: add
      assertion: An epic with Codex/subscription personas and no allowance resolves the worker's owner once at start, every subscription Codex launch carries and hands back that owner, a half declaration fails the epic before dispatch, an armed allowance still caps only its own persona, a retained owner ends the node KILLED, an allowance-free launch on any target but the organization-owned private bryantharpeorg/ergane or the organization-owned bryantharpeorg/plate-solver is refused before admission, and both patched and forced-off histories replay.
      decision: spec.md FR-011 to FR-015 and FR-019; docs/decisions.md D-077
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Every scripted epic still runs; the shared harness serves a resolver stub that answers None, and no assertion changes.
      decision: spec.md FR-015
    - path: tests/test_239_recorded_persona_snapshot.py
      status: existing
      disposition: preserve
      assertion: Recorded snapshots replay, and the allowance-bound end-to-end launch keeps its exact owner, reservation and replay.
      decision: spec.md FR-014, FR-015
    - path: tests/test_builder_reasoning_effort.py
      status: existing
      disposition: preserve
      assertion: Selected effort reaches ordinary and recovery launches, and an unsettled bounded owner stops further verification.
      decision: spec.md FR-012, FR-013
    - path: tests/test_180_us2_owner_bracket.py
      status: existing
      disposition: preserve
      assertion: An owner supplied with the epic input keeps today's release and quiet-retain semantics.
      decision: spec.md FR-015
    - path: tests/test_180_us1_stop_before_attempt.py
      status: existing
      disposition: preserve
      assertion: A gateway node never carries the owner, and a kill before or during admission opens no attempt.
      decision: spec.md FR-012
    - path: tests/test_builder_launch_allowance.py
      status: existing
      disposition: preserve
      assertion: Allowance reservations and refusals, including its target_repo check, are unchanged.
      decision: spec.md FR-014, FR-019
    - path: tests/test_190_us3_governance.py
      status: existing
      disposition: preserve
      assertion: D-057's PaperPelican cell and the D-077 and D-080 constitution text are unchanged.
      decision: spec.md FR-019
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: No new payload field lacks a default.
      decision: spec.md FR-015
    preserved_behavior:
    - An epic with an allowance resolves its owner from the allowance exactly as before, and reserve_launch charges only the personas that name it.
    - A gateway-only epic records no patch marker and schedules no resolver.
    - An owner supplied with EpicInput keeps today's carriage and retain semantics.
    - Histories recorded before this change replay unchanged.
    - An allowance-bound launch keeps its allowance's target_repo check, and a launch with no owner keeps today's behaviour (the known gap).
    - TargetRepoProfile gains only a defaulted field; D-057's constants and cell are untouched.
    checks:
      development:
      - uv run pytest -q tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_239_recorded_persona_snapshot.py tests/test_builder_reasoning_effort.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_builder_launch_allowance.py tests/test_190_us3_governance.py tests/test_temporal_payload_shape.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics, then remove launch_allowance from the subscription personas and register closer and debugger on gpt-6-astra'
    writes:
    - factory/workgraph/workflow.py
    - factory/mergequeue/models.py
    - tests/test_interpreter.py
    - tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py
    - specs/252-subscription-builders-run-without-launch-friction/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 252-subscription-builders-run-without-launch-friction
      other_story: US5
      disposition: concurrent
      reason: US5 changes only the wait at the foot of _acquire_codex_owner; US2 changes only its first condition and code elsewhere, and both declare concurrent_with.
    open_questions: []
  US5:
    tests:
    - path: tests/test_252_us5_owner_busy_backoff.py
      status: new
      disposition: add
      assertion: A builder finding the owner BUSY waits 1, 2, 4 and so on up to 60 seconds between admissions, records at most a tenth of the forced-off event rate per simulated minute, ends KILLED at attempt 0 with its timer cancelled when killed mid-wait, and both patched and forced-off histories replay.
      decision: spec.md FR-016 to FR-018
    - path: tests/test_180_us1_stop_before_attempt.py
      status: existing
      disposition: preserve
      assertion: A kill after a BUSY answer opens no attempt and schedules exactly one admission; gateway work proceeds while the owner is busy.
      decision: spec.md FR-017
    - path: tests/test_180_us2_owner_bracket.py
      status: existing
      disposition: preserve
      assertion: The owner bracket releases or retains the exact lease as before.
      decision: spec.md FR-018
    - path: tests/test_159_us2_codex_owner.py
      status: existing
      disposition: preserve
      assertion: Admission answers BUSY with retry_after_s 1.0 and admits exactly one concurrent waiter.
      decision: spec.md FR-018
    preserved_behavior:
    - The admission activity, its BUSY answer and its retry_after_s are unchanged.
    - Histories recorded before this change keep their one-second waits on replay.
    - A kill before admission or after a BUSY answer opens no attempt.
    checks:
      development:
      - uv run pytest -q tests/test_252_us5_owner_busy_backoff.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_159_us2_codex_owner.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics for the backoff to reach the floor'
    writes:
    - factory/workgraph/workflow.py
    - tests/test_252_us5_owner_busy_backoff.py
    - specs/252-subscription-builders-run-without-launch-friction/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 252-subscription-builders-run-without-launch-friction
      other_story: US2
      disposition: concurrent
      reason: US5 changes only the wait at the foot of _acquire_codex_owner and adds one module constant; US2 changes only that function's first condition, and both declare concurrent_with.
    open_questions: []
```
