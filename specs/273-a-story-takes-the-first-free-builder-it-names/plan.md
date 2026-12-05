# Plan: A story takes the first free builder it names

## Reviewed source

Reviewed at `a291a655b76ab32d151971b064ab8bd75952acfa` on `ergane-buildout`
(272 and #938 landed, the live worker's revision). This spec's own pull
request adds D-087. Recheck every anchor by symbol at your assignment base.
The line numbers are hints.

**Grammar and compile (US1)**
- `_OPTIONAL_KEYS` (`factory/workgraph/derive.py:90`): the keys a Work Graph entry may carry
- `factory/workgraph/derive.py:498` — `_declaration` (parses `persona` at `factory/workgraph/derive.py:563` and builds the `WorkGraphDeclaration` at `factory/workgraph/derive.py:641`)
- `factory/workgraph/derive.py:290` — `_node` (compiles `persona` at `factory/workgraph/derive.py:304`)
- `factory/workgraph/models.py:179` — `WorkGraphDeclaration` (its `persona` at `factory/workgraph/models.py:192`)
- `factory/workgraph/models.py:208` — `WorkNode` (its `persona` at `factory/workgraph/models.py:221`, its last field `kind` at `factory/workgraph/models.py:234`)
- `factory/workgraph/models.py:704` — `validate_workgraph` (its persona loop at `factory/workgraph/models.py:767`)
- `factory/activities/agent_activities.py:274` — `resolve_graph` (unchanged; it resolves `persona`, the first candidate)
- `factory/spec/layers.py:68` — `_vacuous_registry`; `factory/spec/layers.py:219` — `_check_personas`
- `factory/cli/nouns/build.py:352` — `_persona_registry`; `factory/workgraph/cli.py:847` — `_persona_registry`
- `factory/cli/nouns/build.py:1362` — `ship_command` (the dispatch summary at `factory/cli/nouns/build.py:1414`)
- `factory/workgraph/preflight.py:879` — `first_attempt_aliases`; `factory/workgraph/preflight.py:894` — `aliases_to_check`
- `factory/supervision/worker_readiness.py:125` — `freeze_builder_requirements` (`runners` at `factory/supervision/worker_readiness.py:168`, `rung_runners` at `factory/supervision/worker_readiness.py:183`)
- `factory/supervision/worker_readiness.py:275` — `_check_builder` (the runner check at `factory/supervision/worker_readiness.py:329`)
- `factory/workgraph/delta.py:74` — `derive_delta` (the kept node at `factory/workgraph/delta.py:228`)

**Manifest and limit (US2)**
- `_V2_TOP_LEVEL_KEYS` (`factory/verify/factory_yaml.py:155`): v2-only top-level keys; `factory/cli/init.py` carries the same object forward
- `factory/verify/factory_yaml.py:238` — `parse_factory_config`, the manifest assembly (`slice_contention` at `factory/verify/factory_yaml.py:292`)
- `factory/verify/factory_yaml.py:728` — `_read_slice_contention` (the pattern for a v2-only key)
- `factory/verify/factory_yaml.py:1536` — `load_packet_policy` (the pattern for `load_persona_concurrency`)
- `factory/verify/models.py:410` — `FactoryConfig`
- `factory/cli/nouns/build.py:930` — `start_command` (its `load_loop_config` and `load_packet_policy` at `factory/cli/nouns/build.py:977`); `factory/cli/nouns/build.py:1038` — `_start_epic` (its `EpicInput` at `factory/cli/nouns/build.py:1123`)
- `factory/activities/roadmap_activities.py:903` — `ReadLoopConfigResult`; `factory/activities/roadmap_activities.py:928` — `read_loop_config`
- `factory/roadmap/workflow.py:1478` — the child `EpicInput`
- `factory/workgraph/workflow.py:680` — `EpicInput` (`max_concurrent_subscription_nodes` at `factory/workgraph/workflow.py:723`)
- `factory/workgraph/workflow.py:1263` — `EpicWorkflow.run` (its `max_concurrent_nodes` refusal at `factory/workgraph/workflow.py:1311`)
- `factory/workgraph/workflow.py:1476` — the scheduler's in-flight map, a local in `run`; `factory/workgraph/workflow.py:1554` — the dispatch loop over `_ready_set` (the subscription skip at `factory/workgraph/workflow.py:1570`, the `dispatched` event at `factory/workgraph/workflow.py:1579`)
- `factory/workgraph/workflow.py:1662` — `_observe` (it takes `persona` and `detail`)
- `factory/workgraph/workflow.py:2179` — `_is_subscription_node`; `factory/workgraph/workflow.py:2196` — `_subscription_nodes_in_flight`
- `factory/workgraph/workflow.py:2221` — `_ready_set` (recoveries first, then declaration order)
- `factory/workgraph/workflow.py:2415` — `_reap_finished`
- `factory/workgraph/workflow.py:761` — `NodeStatus`; `factory/workgraph/workflow.py:858` — `EpicStatus`; `factory/workgraph/workflow.py:1183` — `epic_status`
- `factory/cli/nouns/build.py:532` — `render_status` (the ladder block at `factory/cli/nouns/build.py:563`); `factory/cli/nouns/build.py:745` — `_ladder_dial_lines` (the pattern)

**Choice (US3)**
- `factory/workgraph/workflow.py:1390` — the node-to-persona map the scheduler counts by, and the account-execution route check (`account_execution_route_refusal` at `factory/workgraph/workflow.py:1400`, defined at `factory/workgraph/governance.py:27`)
- `factory/workgraph/workflow.py:2044` — the set of personas the epic keeps from its snapshot
- `factory/workgraph/workflow.py:2091` — `_rung_selection` (returns `node.persona` as "node's own routing"); `factory/workgraph/workflow.py:2113` — `_routing_for`
- `factory/workgraph/workflow.py:2050` — `_attempt_limits`; `factory/workgraph/workflow.py:2062` — `_attempt_scope` (both read the routing, not the `ResolvedNode`, under recorded routing)
- `factory/workgraph/workflow.py:2523` — `_run_node` (`persona = node.persona` at `factory/workgraph/workflow.py:2593`)
- `factory/workgraph/workflow.py:5558` — `_run_recovery` (the clean re-sync's `persona = resolved.node.persona` at `factory/workgraph/workflow.py:5748`; `collision-rerun-v1` at `factory/workgraph/workflow.py:5458`)
- `factory/workgraph/workflow.py:4267` — the operator hand-back's `record.persona`
- `factory/workgraph/models.py:374` — `NodeRecord` (`persona` at `factory/workgraph/models.py:495`, the current attempt's)
- `factory/workgraph/models.py:292` — `ResolvedNode`; `factory/workgraph/models.py:320` — `ResolvedPersona`
- `factory/attestation/models.py:9` — `RungSelection`; `factory/attestation/models.py:20` — `LaunchRecord`
- `factory/cli/nouns/build.py:889` — `_routing_token`
- `docs/architecture.md:322` — "## 4. Personas (`personas.yaml`)"

**Tests**
- `tests/test_interpreter.py:413` — `make_node`, `tests/test_interpreter.py:436` — `make_graph`, `PERSONAS` (`tests/test_interpreter.py:448`), `tests/test_interpreter.py:890` — `ScriptedWorld` (`running_sets` at `tests/test_interpreter.py:1129`, `node_calls` from `_log` at `tests/test_interpreter.py:1155`, the `issue_attempt_key:<persona>` log at `tests/test_interpreter.py:1430`), `tests/test_interpreter.py:2064` — `run_epic`
- `tests/test_subscription_accounting.py:242` — `test_subscription_concurrency_is_bounded_by_declared_limit` (the harness US2 follows)
- `tests/test_120_rewrite_carries_forward.py:301` — `test_the_interview_gains_no_question_for_a_carried_key` (pins the v2 key list)
- `tests/test_temporal_payload_shape.py:842` — `test_every_boundary_field_has_a_default_or_is_allowlisted`
- `tests/test_a_rung_on_another_runner_passes_builder_readiness.py` — #938's readiness tests (the pattern for US1-S6)
- `ENFORCEMENT_WORDS` (`tests/test_final_sweep.py:470`): words no module under `factory/` may spell outside docstrings

## US1 design

**Grammar.** Add `"personas"` to `_OPTIONAL_KEYS`. In `_declaration`, read
`personas` beside `persona`:
- Declaring both keys is refused: "declare one of 'persona' or 'personas'".
- `personas` must be a non-empty list of non-blank strings with no repeats.
  Anything else is refused with "'personas' must be a non-empty list of
  distinct persona names, got {value!r}".
- A one-entry list sets `persona` to that entry and leaves `personas` unset,
  so it derives exactly what `persona:` derives (S2).

Give `WorkGraphDeclaration` a field `personas: list[str] | None = None`. Every
rejection uses the key `personas` and the story id, through the
`rejections.add(...)` the `persona` check uses.

**Compile.** In `_node`, when the declaration lists two or more, set
`persona=declaration.personas[0]` and `personas=list(declaration.personas)`.
Otherwise leave `persona` as today and `personas` empty.

Add `personas: list[str] = field(default_factory=list)` as the last field of
`WorkNode`, after `kind`. Give it a comment saying three things: it is empty
unless the story names more than one builder, `persona` is its first entry,
and D-087 governs it.

**Validation.** In `validate_workgraph`:
- **The invariant.** A node whose `personas` is non-empty must have
  `persona == personas[0]`, at least two entries and no repeats. Refuse
  otherwise, naming the node.
- **Every candidate, checked as `persona` is checked today.** Run today's
  registry and timeout checks over every candidate, keeping today's message
  wording with the candidate's name in place of the persona's. A node with no
  `personas` checks `persona` exactly as today.
- **No deterministic candidate in a list.** A node that lists candidates
  refuses a candidate whose registry entry has `agent == "none"`, with "node
  '{id}': persona '{name}' runs no agent, so it cannot be one of several
  builders". A deterministic persona has no builder to choose.

In `_check_personas` (`factory/spec/layers.py`), report one finding for each
missing candidate, with today's wording.

The three structural registries are `layers._vacuous_registry`,
`build._persona_registry` and `workgraph.cli._persona_registry`. Each must key
an entry for every candidate of every node, not only `node.persona`.
`validate_workgraph` now checks every candidate, so a registry missing one
would fail a graph structurally.

**Preflight.** `first_attempt_aliases` adds
`key_alias_for(graph.epic_id, node.id, 1, name)` for every candidate. Any
candidate can be the one that runs attempt 1. `aliases_to_check` adds every
candidate to `persona_names`.

**Readiness.** In `freeze_builder_requirements`, after `runners`:
- Build `candidate_runners: dict[str, list[str]]` for every node whose
  `getattr(node, "personas", ())` has two or more entries. It maps the node id
  to the sorted set of `registry[name].agent` over the listed names that are
  in the registry, skipped as `rung_runners` skips them.
- Add those runners to `required_tools`.
- Put `"candidate_runners"` in the returned mapping only when the mapping is
  non-empty. A graph with no candidates returns today's mapping key for key,
  which is S7 and FR-005.

In `_check_builder`, read `requirements.get("candidate_runners", {})` and
accept `agent in candidate_runners.get(node_id, ())` beside today's two
conditions. Requirements frozen without the key keep today's comparison.
`BUILDER_REQUIREMENTS_VERSION` does not change, as it did not in #938.

**Delta and summary.**
- `derive_delta`'s kept `WorkNode` passes `personas=node.personas`. Do not
  add `consumes` or `kind` there (trap 9).
- `ship_command`'s summary prints `personas a, b` for a node with candidates,
  and `persona <name>` otherwise. For the model column it uses the first
  candidate's alias, as today.

**Tests** in `tests/test_273_us1_a_story_names_its_builders.py`:
- **S1 and S2** through `derive_workgraph` over a minimal spec and tasks pair,
  modelled on `tests/test_derive.py`'s fixtures, imported rather than edited.
- **S3** as a parametrized table of six bad entries.
- **S4** through `validate_workgraph` with a registry built from
  `tests.test_interpreter.PERSONAS` plus a deterministic persona. The layer
  half calls `_check_personas` with `load_personas` monkeypatched.
- **S5** over a one-node graph.
- **S6 and S7** follow `tests/test_a_rung_on_another_runner_passes_builder_readiness.py`:
  freeze over a `SimpleNamespace` graph, then call
  `check_builder_requirements` with the runner as `context.agent`. S7 asserts
  `freeze_builder_requirements` over a graph with no candidates returns the
  same mapping, with no `candidate_runners` key.
- **S8** calls `derive_delta` over a two-node graph whose kept node lists
  candidates.
- **S9** captures `ship_command`'s summary for a two-node graph, and asserts
  the three structural registries key every candidate.

**Evidence** in `specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us1-evidence.md`:
the new module failing on your unchanged base, then the passing development
run, pasted.

**Writes**:
- `factory/workgraph/derive.py`
- `factory/workgraph/models.py`
- `factory/spec/layers.py`
- `factory/workgraph/preflight.py`
- `factory/supervision/worker_readiness.py`
- `factory/workgraph/delta.py`
- `factory/workgraph/cli.py`
- `factory/cli/nouns/build.py`
- `tests/test_273_us1_a_story_names_its_builders.py`
- `specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_273_us1_a_story_names_its_builders.py tests/test_derive.py tests/test_workgraph_models.py tests/test_delta.py tests/test_subscription_routing.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_claude_subscription_builder_readiness.py tests/test_272_us1_edges_name_what_they_carry.py tests/test_062_us3_skills.py tests/test_133_us5_layer_relocation.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

About 150 lines across eight modules, plus one test module and the evidence.
Expect 30 to 45 KB. If it passes 60 KB, stop and ask rather than trimming.

## US2 design

**Manifest.**
- Add `"persona_concurrency"` to the end of `_V2_TOP_LEVEL_KEYS`, after
  `slice_contention`.
- Add `_read_persona_concurrency(document, source) -> dict[str, int]`,
  modelled on `_read_slice_contention`:
  - absent: `{}`;
  - otherwise a mapping whose keys are non-blank strings and whose values are
    `int`, not `bool`, and at least 1.
  - Any other value raises
    `FactoryConfigError("persona_concurrency", message, source=source)`, as
    `_read_slice_contention` raises, with the message naming the offending
    key or value. A v1 manifest refuses the key as unknown with no new code,
    because the key is only in the v2 tuple.
- Give `FactoryConfig` a field
  `persona_concurrency: dict[str, int] = field(default_factory=dict)`, and
  assign it in the manifest assembly.
- Add `load_persona_concurrency(repo_root) -> dict[str, int]` beside
  `load_packet_policy`, reading the same way. Return a fresh `dict`.

Add the key to the list
`test_the_interview_gains_no_question_for_a_carried_key` pins. That is this
story's one edit to an existing test (trap 2).

**Dispatch.** Do not change `load_loop_config`'s three-value return (trap 3).
- **`build start`.** Read `load_persona_concurrency(graph.target_repo)` beside
  `load_packet_policy` (`factory/cli/nouns/build.py:978`), inside the same
  `FactoryConfigError` handling. Pass it to `_start_epic` as a new keyword,
  `persona_concurrency: Mapping[str, int] | None = None`, which sets
  `EpicInput(persona_concurrency=dict(persona_concurrency or {}))`.
- **The roadmap.** Give `ReadLoopConfigResult` a field
  `persona_concurrency: dict[str, int] = field(default_factory=dict)`.
  `read_loop_config` reads it beside `load_packet_policy` and sets it. In
  `factory/roadmap/workflow.py`, the child `EpicInput` passes
  `persona_concurrency=loop_config.persona_concurrency`.
- `factory/workgraph/cli.py`'s own `EpicInput` stays as it is (out of scope).

**The workflow.** Give `EpicInput` a field
`persona_concurrency: dict[str, int] = field(default_factory=dict)`, placed
after `max_concurrent_subscription_nodes`. Its comment says it is pinned from
the target's manifest, applies within this epic, and is D-087's.

In `run`, beside the `max_concurrent_nodes` refusal, refuse a value that is
not a `dict` of non-blank `str` to `int` at least 1, excluding `bool`, with
"persona_concurrency must map persona names to positive integers, got
{value!r}". Then:

```python
self._persona_limits_live = bool(request.persona_concurrency) and workflow.patched(
    "persona-concurrency-v1"
)
```

Call it once, before the scheduler loop. With no declaration it is never
called (FR-010).

New state on the workflow, set in `__init__`:
- `self._persona_waiting: dict[str, tuple[str, datetime]]`: node id to the
  persona it waits for and the workflow time it began waiting;
- `self._in_flight_ids: tuple[str, ...]`: the scheduler's in-flight node ids,
  copied after every dispatch pass and every reap, for the query to read
  (trap 6).

In the dispatch loop, after the subscription skip and before the
`dispatched` event:

```python
persona = self._persona_by_node_id.get(item.node.id, item.node.persona)
if self._persona_limits_live and not self._persona_has_slot(persona, in_flight):
    self._persona_waiting.setdefault(item.node.id, (persona, workflow.now()))
    continue
```

`_persona_has_slot(persona, in_flight)` is true when `persona` has no
declared number, or when fewer in-flight node ids map to it in
`_persona_by_node_id` than its number. It counts every in-flight task, fresh
or recovery. `_ready_set` already puts recoveries first, which is S6.

When a node is dispatched, pop its `_persona_waiting` entry. The `dispatched`
event gains `persona=persona`. A node that waited also gets
`detail=f"waited {seconds}s for a {persona} slot"`, with the seconds from
`workflow.now()` minus its start.

**Status.** Add these defaulted fields:
- `EpicStatus.persona_concurrency: dict[str, PersonaSlots] = field(default_factory=dict)`;
- a new frozen dataclass `PersonaSlots` with `limit: int = 0`,
  `in_flight: tuple[str, ...] = ()` and
  `waiting: dict[str, str] = field(default_factory=dict)`. `waiting` maps a
  node id to the ISO time it began waiting.

`epic_status` fills one `PersonaSlots` per declared persona from
`_in_flight_ids`, `_persona_by_node_id` and `_persona_waiting`.

In `factory/cli/nouns/build.py`, add `_persona_concurrency_lines(document)`
after `_ladder_dial_lines` in `render_status`. Model it on that function:
- With no `persona_concurrency` key, or an empty one, return `[]`.
- Otherwise print the header `persona concurrency`, then one line per persona
  in sorted order:
  `  <persona>  <n>/<limit> in flight[  waiting <id> (<age>), ...]`.
  Each age is the waiting time in whole minutes as `<m>m`, measured
  from the ISO start to the CLI's clock.
- A malformed entry costs only its own block: return
  `["persona concurrency  unavailable"]`, as `_ladder_dial_lines` does.

**Tests** in `tests/test_273_us2_a_persona_limits_its_nodes.py`:
- **S1 and S2** write manifests to `tmp_path`, modelled on
  `tests/test_092_manifest_threshold.py`.
- **S3** spies on the `EpicInput` that `_start_epic` builds, as #938's direct
  dispatch test does. It calls `read_loop_config` with
  `_read_loop_config_runner` set to `None` with `raising=False` (trap 7), and
  checks the child `EpicInput` through `tests/test_roadmap_scheduler.py`'s
  harness, or through a source read of the constructor if no scripted child
  run carries it.
- **S4 and S5** run real epics with `run_epic`, `ScriptedWorld(...,
  agent_sleep_s=0.5)` and a registry adding `ergo-implementer` to
  `tests.test_interpreter.PERSONAS`, patched in the way
  `test_subscription_concurrency_is_bounded_by_declared_limit` does. They
  assert over `script.running_sets`.
- **S6** drives one REJECTED landing the way
  `tests/test_interpreter.py:5738`'s
  `test_a_rejected_landing_recovers_without_stalling_the_others` does. It
  asserts the recovery dispatches before a fresh node of its persona.
- **S7** answers `persona-concurrency-v1` false the way
  `tests/test_272_us4_collision_reruns_the_node.py:251`'s
  `test_both_triggers_replay_with_and_without_the_marker` answers its own
  marker. It patches `factory.workgraph.workflow.workflow.patched` with a
  wrapper that records every name, then asserts S7's three cases.
- **S8** starts an epic with `{"ergo-implementer": 0}` and with `True`.
- **S9** queries `epic_status` while two nodes wait, and renders a captured
  document through `render_status`.
- **S10** reads the observability events.

**Writes**:
- `factory/verify/factory_yaml.py`
- `factory/verify/models.py`
- `factory/cli/nouns/build.py`
- `factory/activities/roadmap_activities.py`
- `factory/roadmap/workflow.py`
- `factory/workgraph/workflow.py`
- `tests/test_120_rewrite_carries_forward.py`
- `tests/test_273_us2_a_persona_limits_its_nodes.py`
- `specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_273_us2_a_persona_limits_its_nodes.py tests/test_subscription_accounting.py tests/test_120_rewrite_carries_forward.py tests/test_092_manifest_threshold.py tests/test_095_the_ladder_names_its_bound.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_272_us2_width_is_stated.py tests/test_roadmap_scheduler.py tests/test_scheduled_epics_carry_the_dials.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_final_sweep.py`, then `uv run pytest -q tests/test_interpreter.py -k "concurrent or fan or cap"`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

About 200 lines across six modules, plus one test module and the evidence.
Expect 40 to 55 KB. If it passes 70 KB, stop and ask.

## US3 design

**Epic start.** In `run`, where the snapshot is applied:
- `applicable` (`factory/workgraph/workflow.py:2044`) adds every candidate of
  every node.
- A node whose `personas` lists a name absent from `snapshot.personas` is
  refused, through the same `refuse(...)` the persona check beside it uses:
  "node '{id}' persona '{name}' is missing". That is FR-015.
- After the snapshot is applied, if any node lists candidates and
  `self._recorded_routing` is false, fail with a non-retryable
  `ApplicationError` of type `GRAPH_INVALID`: "node '{id}' names more than one
  builder, and this epic has no recorded routing to choose among them".

At `factory/workgraph/workflow.py:1390`, the account-execution `routes`
mapping adds one entry per candidate, keyed `f"{node_id} ({name})"`, so a
refusal names the candidate (FR-016). For a node with no candidates the key
is the bare node id, so today's message is unchanged.

Then:

```python
self._choosing = any(item.node.personas for item in resolved) and workflow.patched(
    "persona-choice-v1"
)
```

Call it once, before the scheduler loop. With no candidates it is never
called (FR-018). New state: `self._builders: dict[str, str]`, node id to
chosen persona.

**The choice.** In the dispatch loop, after the subscription skip, replace
US2's limit check with a single call, `chosen = self._admit(item, in_flight)`:
- **A node that does not choose.** If `self._choosing` is false, the node
  lists no candidates, or `self._builders` already has the node, the persona
  is `_persona_by_node_id[node.id]`. The node gets US2's slot check and
  nothing else, so a chosen node waits for its own persona and never
  re-chooses (FR-014).
- **A node that chooses.** Otherwise, walk `item.node.personas` in order and
  take the first candidate with `_persona_has_slot`. With none free, record
  the node in `_persona_waiting` under its first candidate, and keep the full
  list for status (S4).

`_admit` returns `None` to wait, or the `ResolvedNode` to dispatch. On a
choice it does five things:
1. Sets `self._builders[node.id] = name`.
2. Sets `self._persona_by_node_id[node.id] = name`.
3. Sets `self._nodes[node.id].builder = name`.
4. Builds `chosen = replace(item, node=replace(item.node, persona=name), ...)`,
   with `model_alias`, `models`, `write_scope`, `timeout_s`,
   `context_window`, `reasoning_effort` and `launch_allowance` taken from
   `self._personas[name]`. `timeout_s` is
   `item.node.timeout_override_s or entry.timeout_s`, as `_attempt_limits`
   computes it.
5. Writes `chosen` back into `resolved` at the entry with the same node id
   (trap 5).

The scheduler then dispatches `chosen` in place of `item`.

`personas` stays on the node, so status can print the candidates. Every
later reader of `resolved.node.persona` reads the chosen persona, with no
edit at those sites:
- `_run_node`'s `persona = node.persona`;
- `_rung_selection`'s "node's own routing";
- `_run_recovery`'s clean re-sync;
- the collision rerun, which `_run_recovery` reaches with the same item;
- the hand-back record.

That is the sticky rule (FR-014).

**The subscription limit for a choosing node.** The loop's existing
subscription skip reads `item.node.persona`, which for a choosing node is
only its first candidate. A full subscription limit would then hold the node
back even when a later candidate is free. So:
- for a node that chooses, bypass that skip and apply the limit inside
  `_admit`, per candidate: a subscription-routed candidate is not free while
  the declared subscription limit is full;
- for every other node, the existing skip runs unchanged before `_admit`.

**The reason.** In `_run_node`, when `self._builders` holds the node and the
attempt is its first, set the initial `rung` to
`f"first free of {', '.join(node.personas)}"`, in place of "node's own
routing". It travels into `RungSelection.reason`, the launch journal and the
observability `rung` with no other edit (FR-017). Retries keep
`_rung_selection`'s "node's own routing".

**Status.** Add these defaulted fields:
- `NodeRecord.builder: str = ""`, as the last field;
- `NodeStatus.builder: str = ""` and `NodeStatus.candidates: tuple[str, ...] = ()`.

`epic_status` fills `builder` from the record and `candidates` from
`self._candidates`: a map from node id to `tuple(node.personas)`, filled from
`resolved` at epic start beside `_persona_by_node_id`. The workflow keeps no
compiled-node map a query can read.

`_routing_token`'s line in `factory/cli/nouns/build.py` gains
`  builder <b> of <a>, <c>` when `candidates` is non-empty and `builder` is
set. In US2's block, a waiting node with candidates is listed under each
candidate.

**Docs.** In `docs/architecture.md` § 4, add a paragraph covering:
- `personas:` and its ordering;
- `persona_concurrency` and its per-epic scope;
- the sticky choice, and how it relates to the promotion and debugger rungs.

Name D-087, and add `personas` to the node-fields sentence at line 150.

**Tests** in `tests/test_273_us3_a_node_takes_the_first_free_builder.py`:
real epics through `run_epic` with a registry adding `ergo-implementer`. Read
each node's personas from `script.node_calls` entries named
`issue_attempt_key:<persona>`.
- **S1:** two two-candidate nodes and `{"implementer": 1}`.
- **S2:** script attempt 1 of the `ergo-implementer` node to fail its gates,
  so the retry falls after `implementer` frees. Then exhaust the ladder to
  its debugger rung.
- **S3:** a clean-sync recovery and a collision rerun, with the harnesses
  `tests/test_272_us4_collision_reruns_the_node.py` uses, imported unedited.
- **S4 and S5:** `epic_status` read mid-run.
- **S6:** `epic_status`, a captured `render_status`, and the launch record's
  `actual_rung.reason`, read the way `tests/test_attestation_policy.py`
  reads it.
- **S7 and S8:** epic start refusals.
- **S9:** the `persona-choice-v1` marker, answered and recorded as in
  US2-S7.
- **S10:** a docstring-free read of `docs/architecture.md`.

**Writes**:
- `factory/workgraph/workflow.py`
- `factory/workgraph/models.py`
- `factory/cli/nouns/build.py`
- `docs/architecture.md`
- `tests/test_273_us3_a_node_takes_the_first_free_builder.py`
- `specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us3-evidence.md`

**Development**: `uv run pytest -q tests/test_273_us3_a_node_takes_the_first_free_builder.py tests/test_273_us2_a_persona_limits_its_nodes.py tests/test_273_us1_a_story_names_its_builders.py tests/test_subscription_accounting.py tests/test_272_us4_collision_reruns_the_node.py tests/test_attestation_policy.py tests/test_declared_control_plane.py tests/test_190_us3_governance.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py`, then `uv run pytest -q tests/test_interpreter.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

About 180 lines in the workflow, 20 in status, one docs paragraph, plus one
test module and the evidence. Expect 40 to 55 KB. If it passes 70 KB, stop
and ask.

## Named traps

1. **"cap" is enforcement vocabulary.** `tests/test_final_sweep.py` splits
   identifiers and string constants under `factory/` and refuses "cap",
   "caps", "capped", "budget", "quota", "throttle", "breach", "enforce",
   "exceed" and "overspend", with their inflections. The manifest key, every
   field, every helper and every message use `persona_concurrency`, "limit",
   "slot" or "number". Docstrings may say anything.
2. **The v2 key list is pinned.**
   `test_the_interview_gains_no_question_for_a_carried_key` lists every key
   `ergane init` carries forward. US2 adds `persona_concurrency` to that list,
   and that is the only existing test this spec edits. Record it as a
   `replace` disposition.
3. **`load_loop_config` keeps its three-value return.** Tests across the
   suite monkeypatch it with `lambda repo: (config, order, bound)`. Read the
   new key through its own loader, as `load_packet_policy` does.
4. **Every new payload field has a default.**
   `test_every_boundary_field_has_a_default_or_is_allowlisted` checks
   `EpicInput`, `WorkNode`, `NodeRecord`, `ReadLoopConfigResult` and the
   status types. An old history must decode, and a scripted result written
   before this spec must still construct.
5. **The choice must replay.** The workflow chooses from its own state:
   declared numbers, the in-flight ids and the node's list. It reads no
   activity, clock or registry to choose. `resolved` is a local list in `run`.
   Write the chosen entry back by node id, never by position in `_ready_set`'s
   copy, or a recovery re-dispatched later sees the unchosen node.
6. **The query cannot see `in_flight`.** It is a local in `run`. Keep a copy,
   `_in_flight_ids`, updated after each dispatch pass and each reap. A query
   that reads node states instead would count a landing riding the queue as
   in flight.
7. **`_read_loop_config_runner` may be absent.**
   `tests/test_roadmap_scheduler.py`'s `RoadmapWorld.restore` deletes the seam
   when its prior value was `None`. Set it with `raising=False`, as #938's
   test does.
8. **Count by the chosen persona, not by the rung's.** A node counts against
   the persona it was dispatched as for its whole life in the epic. Do not
   decrement when a debugger rung runs, and do not count the debugger. Bryan's
   per-epic ruling and the Operator's view to the seat both state that rule.
9. **Do not widen `derive_delta` past `personas`.** It already rebuilds a
   kept node without `consumes` and `kind`. That is a separate defect. Adding
   them here would change delta graphs this spec does not test.
10. **You are not given the factory's CLI (D-081).** Do not run `ergane` in
    any form. `render_status` and the loaders are tested as functions.
11. **The judge sees only the diff (D-037).** Every unchanged behaviour this
    spec claims is proved by the unedited suites passing. Paste that run into
    the evidence, and say which modules it covers.

## Refinement Record

```yaml
version: 1
reviewed_revision: a291a655b76ab32d151971b064ab8bd75952acfa
stories:
  US1:
    tests:
    - path: tests/test_273_us1_a_story_names_its_builders.py
      status: new
      disposition: add
      assertion: personas derives to persona plus personas and round-trips; a one-entry list derives as persona; both keys, empty, non-list, blank, non-string and repeated entries are refused under personas; every candidate is held to the registry, timeout and non-deterministic rules by validate_workgraph and the persona layer; first-attempt aliases and alias checks include every candidate; readiness freezes candidate_runners only when some node lists candidates and accepts them, refusing any other runner; a graph without candidates freezes today's mapping; derive_delta keeps personas; the ship summary prints the list; every structural registry keys every candidate.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-087
    - path: tests/test_derive.py
      status: existing
      disposition: preserve
      assertion: Derivation of every existing grammar, persona included, is unchanged.
      decision: spec.md FR-002
    - path: tests/test_workgraph_models.py
      status: existing
      disposition: preserve
      assertion: validate_workgraph's structural and registry rules are unchanged for nodes with no candidates.
      decision: spec.md FR-002, FR-003
    - path: tests/test_delta.py
      status: existing
      disposition: preserve
      assertion: Delta derivation is unchanged for nodes with no candidates.
      decision: spec.md FR-006
    - path: tests/test_subscription_routing.py
      status: existing
      disposition: preserve
      assertion: The preflight's alias sets are unchanged for nodes with no candidates.
      decision: spec.md FR-004
    - path: tests/test_a_rung_on_another_runner_passes_builder_readiness.py
      status: existing
      disposition: preserve
      assertion: Rung runners still pass readiness and legacy requirements keep the node-only check.
      decision: spec.md FR-005
    - path: tests/test_claude_subscription_builder_readiness.py
      status: existing
      disposition: preserve
      assertion: Subscription builders still pass readiness.
      decision: spec.md FR-005
    - path: tests/test_272_us1_edges_name_what_they_carry.py
      status: existing
      disposition: preserve
      assertion: The consumes grammar and contract stories derive as before.
      decision: spec.md FR-002
    - path: tests/test_062_us3_skills.py
      status: existing
      disposition: preserve
      assertion: The structural registries still satisfy the Persona dataclass.
      decision: spec.md FR-003
    - path: tests/test_133_us5_layer_relocation.py
      status: existing
      disposition: preserve
      assertion: Spec validation's layers are unchanged for graphs with no candidates.
      decision: spec.md FR-003
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: WorkNode's new field has a default.
      decision: spec.md FR-002
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A graph that lists no personas derives, validates, routes and freezes builder requirements exactly as today, except that each compiled node carries an empty personas list.
    - resolve_graph resolves each node's persona, the first candidate, exactly as today.
    - derive_delta does not start copying consumes or kind.
    checks:
      development:
      - uv run pytest -q tests/test_273_us1_a_story_names_its_builders.py tests/test_derive.py tests/test_workgraph_models.py tests/test_delta.py tests/test_subscription_routing.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_claude_subscription_builder_readiness.py tests/test_272_us1_edges_name_what_they_carry.py tests/test_062_us3_skills.py tests/test_133_us5_layer_relocation.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; spec validate and derive accept personas from the Operator CLI as soon as the checkout carries the landing, and readiness accepts candidate runners only once the worker runs the landing commit, on Bryan''s word. Until US3 is deployed, a node listing candidates runs as its first.'
    writes:
    - factory/workgraph/derive.py
    - factory/workgraph/models.py
    - factory/spec/layers.py
    - factory/workgraph/preflight.py
    - factory/supervision/worker_readiness.py
    - factory/workgraph/delta.py
    - factory/workgraph/cli.py
    - factory/cli/nouns/build.py
    - tests/test_273_us1_a_story_names_its_builders.py
    - specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/cli/nouns/build.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US2
      disposition: concurrent
      reason: US1 changes _persona_registry and ship_command's summary, and US2 changes _start_epic, the manifest read in start_command and render_status's blocks, hundreds of lines apart; both declare concurrent_with, and a collision is a clean sync under 069's free rebase.
    - path: factory/cli/nouns/build.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US3
      disposition: merge_order
      reason: US3 extends _routing_token in the same module and is declared depends_on_merged on US1.
    - path: factory/workgraph/models.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US3
      disposition: merge_order
      reason: US3 adds NodeRecord.builder to the same module and is declared depends_on_merged on US1.
    open_questions: []
  US2:
    tests:
    - path: tests/test_273_us2_a_persona_limits_its_nodes.py
      status: new
      disposition: add
      assertion: A v2 manifest's persona_concurrency loads through FactoryConfig and load_persona_concurrency, absent is empty, and v1 or malformed values raise naming the key; build start and the roadmap pin it into EpicInput and the child; a declared persona never has more nodes in flight than its number while other personas' nodes dispatch past it; a recovery waits for its persona's slot and goes first; no declaration schedules as today and consults no marker, while an absent marker applies no limit; a malformed EpicInput fails at start; epic_status and render_status report each persona's number, in-flight ids and waiting nodes, and print nothing without a declaration; the dispatched event carries the persona and the wait.
      decision: spec.md FR-007 to FR-012; docs/decisions.md D-087
    - path: tests/test_120_rewrite_carries_forward.py
      status: existing
      disposition: replace
      assertion: test_the_interview_gains_no_question_for_a_carried_key lists persona_concurrency after slice_contention; every other assertion in the module is unchanged.
      decision: spec.md FR-007
    - path: tests/test_subscription_accounting.py
      status: existing
      disposition: preserve
      assertion: The subscription limit and its default still bound the real scheduler as before.
      decision: spec.md FR-010
    - path: tests/test_092_manifest_threshold.py
      status: existing
      disposition: preserve
      assertion: The diff bound is still pinned from the same manifest read.
      decision: spec.md FR-008
    - path: tests/test_095_the_ladder_names_its_bound.py
      status: existing
      disposition: preserve
      assertion: The ladder dial block renders as before.
      decision: spec.md FR-011
    - path: tests/test_127_us2_both_surfaces_print_the_housekeeping.py
      status: existing
      disposition: preserve
      assertion: render_status's steady-state bytes are unchanged for an epic with no declaration.
      decision: spec.md FR-011
    - path: tests/test_272_us2_width_is_stated.py
      status: existing
      disposition: preserve
      assertion: The shape line renders as before.
      decision: spec.md FR-011
    - path: tests/test_roadmap_scheduler.py
      status: existing
      disposition: preserve
      assertion: Roadmap dispatch of child epics is unchanged with no declaration.
      decision: spec.md FR-008, FR-010
    - path: tests/test_scheduled_epics_carry_the_dials.py
      status: existing
      disposition: preserve
      assertion: Scheduled epics still carry their dials.
      decision: spec.md FR-008
    - path: tests/test_landing_dials_reach_the_epic.py
      status: existing
      disposition: preserve
      assertion: The landing dials still reach the epic from every start path.
      decision: spec.md FR-008
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every new field on EpicInput, ReadLoopConfigResult and the status types has a default.
      decision: spec.md FR-008, FR-011
    - path: tests/test_a_rung_on_another_runner_passes_builder_readiness.py
      status: existing
      disposition: preserve
      assertion: read_loop_config still freezes rung runners.
      decision: spec.md FR-008
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Fan-out, the general node limit and declaration-order dispatch are unchanged with no declaration.
      decision: spec.md FR-010
    preserved_behavior:
    - An epic whose EpicInput declares no persona_concurrency schedules, records and replays exactly as today and consults no new marker.
    - load_loop_config's return is unchanged.
    - render_status prints no new block for an epic without a declaration or from an older worker.
    checks:
      development:
      - uv run pytest -q tests/test_273_us2_a_persona_limits_its_nodes.py tests/test_subscription_accounting.py tests/test_120_rewrite_carries_forward.py tests/test_092_manifest_threshold.py tests/test_095_the_ladder_names_its_bound.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_272_us2_width_is_stated.py tests/test_roadmap_scheduler.py tests/test_scheduled_epics_carry_the_dials.py tests/test_landing_dials_reach_the_epic.py tests/test_temporal_payload_shape.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_final_sweep.py
      - uv run pytest -q tests/test_interpreter.py -k "concurrent or fan or cap"
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the limit is applied in the worker''s workflow code and pinned by the CLI or the roadmap at dispatch, so a target''s declaration takes effect only for an epic started on a worker deployed at or past the landing commit, on Bryan''s word. Declare persona_concurrency in a target''s manifest only after that deploy.'
    writes:
    - factory/verify/factory_yaml.py
    - factory/verify/models.py
    - factory/cli/nouns/build.py
    - factory/activities/roadmap_activities.py
    - factory/roadmap/workflow.py
    - factory/workgraph/workflow.py
    - tests/test_120_rewrite_carries_forward.py
    - tests/test_273_us2_a_persona_limits_its_nodes.py
    - specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/cli/nouns/build.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US1
      disposition: concurrent
      reason: US2 changes _start_epic, the manifest read in start_command and render_status's blocks, and US1 changes _persona_registry and ship_command's summary, hundreds of lines apart; both declare concurrent_with, and a collision is a clean sync under 069's free rebase.
    - path: factory/workgraph/workflow.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US3
      disposition: merge_order
      reason: US3 replaces this story's slot check in the dispatch loop with the choice and extends epic_status, and is declared depends_on_merged on US2.
    - path: factory/cli/nouns/build.py
      other_spec: 273-a-story-takes-the-first-free-builder-it-names
      other_story: US3
      disposition: merge_order
      reason: US3 lists a waiting node under each candidate in this story's block, and is declared depends_on_merged on US2.
    open_questions: []
  US3:
    tests:
    - path: tests/test_273_us3_a_node_takes_the_first_free_builder.py
      status: new
      disposition: add
      assertion: Two-candidate nodes take the first candidate with a free slot in declaration order; a chosen node's retries, clean re-sync recovery and collision rerun run as the chosen persona while the debugger rung runs as debugger; a node with no free candidate waits under each candidate and takes the first to free; an undeclared candidate is always free; epic_status, render_status and the launch record's first RungSelection.reason name the builder and candidates; a candidate missing from the snapshot or a candidate list without recorded routing fails at start; account-execution checks every candidate; an absent persona-choice-v1 runs every node as WorkNode.persona and a graph without candidates consults no marker; docs/architecture.md describes the choice and names D-087.
      decision: spec.md FR-013 to FR-019; docs/decisions.md D-087
    - path: tests/test_subscription_accounting.py
      status: existing
      disposition: preserve
      assertion: The subscription limit still applies, now to the chosen persona's route.
      decision: spec.md FR-013
    - path: tests/test_272_us4_collision_reruns_the_node.py
      status: existing
      disposition: preserve
      assertion: The collision rerun behaves as before for nodes with no candidates.
      decision: spec.md FR-014
    - path: tests/test_attestation_policy.py
      status: existing
      disposition: preserve
      assertion: Launch records and their rung selections are unchanged for nodes with no candidates.
      decision: spec.md FR-017
    - path: tests/test_declared_control_plane.py
      status: existing
      disposition: preserve
      assertion: The declared control plane's dispatch is unchanged.
      decision: spec.md FR-018
    - path: tests/test_190_us3_governance.py
      status: existing
      disposition: preserve
      assertion: Account-execution refusals for nodes with no candidates keep today's message.
      decision: spec.md FR-016
    - path: tests/test_127_us2_both_surfaces_print_the_housekeeping.py
      status: existing
      disposition: preserve
      assertion: render_status's steady-state bytes are unchanged for nodes with no candidates.
      decision: spec.md FR-017
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: NodeRecord.builder and the NodeStatus fields have defaults.
      decision: spec.md FR-017
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Every epic whose graph lists no candidates runs, retries, recovers and reports exactly as before.
      decision: spec.md FR-018
    preserved_behavior:
    - An epic whose graph lists no candidates consults no persona-choice-v1 marker and runs every node as WorkNode.persona, as today.
    - The promotion and debugger rungs select their personas exactly as today.
    - The judge, its inputs and the ladder's bounds are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_273_us3_a_node_takes_the_first_free_builder.py tests/test_273_us2_a_persona_limits_its_nodes.py tests/test_273_us1_a_story_names_its_builders.py tests/test_subscription_accounting.py tests/test_272_us4_collision_reruns_the_node.py tests/test_attestation_policy.py tests/test_declared_control_plane.py tests/test_190_us3_governance.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py
      - uv run pytest -q tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the choice runs in the worker''s workflow code, so a graph''s personas lists are chosen among only in an epic started on a worker deployed at or past the landing commit, on Bryan''s word. An epic started earlier runs every node as its first candidate for its whole life, because the marker keeps it on the code it started with.'
    writes:
    - factory/workgraph/workflow.py
    - factory/workgraph/models.py
    - factory/cli/nouns/build.py
    - docs/architecture.md
    - tests/test_273_us3_a_node_takes_the_first_free_builder.py
    - specs/273-a-story-takes-the-first-free-builder-it-names/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
