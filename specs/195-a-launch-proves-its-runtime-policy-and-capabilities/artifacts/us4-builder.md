# US4 builder readiness evidence

## Source

- Base revision: `7fbb9502bf3aa018876fb335377f6e95b7ee3562`.
- Branch: `factory/195-a-launch-proves-its-runtime-policy-and-capabilities/us4`.

## Checks

### Focused builder and caller boundary

Command: `uv run pytest tests/test_workgraph_models.py::test_the_attempt_context_carries_exactly_the_adapters_inputs tests/test_195_us4_builder_boundary.py -q`

Result: **10 passed in 0.61s**. The focused suite covers shared direct/roadmap
requirement freezing, retained 198 preflight enforcement, config/runner/owner
drift refusal, a valid host reaching the fake adapter once, legacy omission, and
the real workflow refusal path. It also proves a later delivery observes a
different host independently and that missing boot evidence refuses without an
adapter.

### Existing caller and replay compatibility

Command: `uv run pytest tests/test_156_us1_build_start_refuses_skewed_worker.py tests/test_156_us3_the_skew_record_is_visible_after_the_fact.py tests/test_attestation_policy.py tests/test_declared_control_plane.py tests/test_workgraph_models.py -q`

Result: **87 passed, 1 failed** before updating the closed `AttemptContext`
field assertion; the failed assertion was the field-set control for the additive
195-US4 payload fields. After that test-only update, the focused rerun of the
new test and `tests/test_workgraph_models.py::test_the_attempt_context_carries_exactly_the_adapters_inputs`
passed with the command above.

### Declared handoff gate

Command: `uv run pytest -q`

Result: **7267 passed, 58 skipped, 21 warnings in 843.67s (0:14:03)**. The
skips are the suite's declared live tiers and absent optional integrations; no
deterministic test failed.

Negative controls exercised:

- changed target manifest after dispatch,
- changed runner after dispatch,
- unavailable or changed credential-owner state after admission,
- unavailable boot identity,
- different hosts and delivery ids producing distinct execution receipts,
- legacy payload with absent requirements,
- real workflow exception path closing key/owner brackets, salvaging, removing
  the worktree, archiving, and recording no ordinary failed-attempt or recovery
  charge.

## Replay and caller evidence

The deterministic replay fixture drives `EpicWorkflow` through the interpreter
harness rather than replacing the workflow caller. Its fake activity raises
Temporal's non-retryable application error with
`BUILDER_READINESS_REFUSAL` after the workflow has issued the key and owner
admission, proving the actual `ActivityError` handling path closes the key and
owner brackets, performs salvage/removal/archive duties, and leaves the node
killed without recording ordinary launch consumption or a recovery cycle.

New executions freeze the target manifest, standards fingerprint, required
tools, selected runners, and diff bound. Legacy `EpicInput` payloads omit
`builder_requirements`; legacy `AttemptContext` payloads omit readiness and
owner fields and retain their former adapter behavior. Redelivery observes the
boot identity and host facts again, with receipt identity including delivery and
host so a prior delivery's receipt cannot satisfy a new effect.

## Unavailable qualification

The fixtures use local fakes and do not qualify a deployed worker, real adapter,
or real credential-owner service. That deployment qualification remains with
199 and the authorized release rollout, as required by the epic plan.
