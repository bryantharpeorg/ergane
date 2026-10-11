# Plan: record routing at the existing activity boundary

## Frozen source and actual counterexample

Refined against genuine PR812 landing bfa75ff12f665e9015471cd58b73191549522a9f; current worker is b2d5368624ed8cd782a2c34bff564e34f760f4de. The real closed239/US2 run01a128ac-2cd3-7ae7-8530-6a0bac554dc8 is COMPLETED with an actual KILLED/unverified GLM result and preserved archiveeaa095c7685f558935a1ee27ccb3711fba9d7ace. It replays with original registry SHAd5030071423d936c28c53eba020abbf53ba573eeaf057032b35a7269bb99aef4. After the explicit idle switch to Sol/subscription, registry SHA27ef12b4196d7e5823876534d27094e0004cd9a1802a7c8e7e03ba27df65e26f, the same actual history refuses with TMPRL1100: standards-resolved-per-attempt patch marker has no corresponding change command. Source/worker code did not change. Direct completed-result reads remain truthful and keep the original GLM model. This is a routing replay defect, not an unfinished or failed new Sol attempt.

The Operator stages actual retained history, original persona declaration, replay proof, direct completed result and current explicit model/authority references beneath the target's read-only .operator-pilot/replay-correction-01 root before admission. Pre-dispatch must prove exact file digests and visibility in the existing sandbox. Do not inspect ambient credentials or import operator modules as factory production code. Do not copy actual private history into shipped test fixtures; use owned minimal histories and retain the real-history qualification externally.

## Current owners to reuse

- `factory/activities/agent_activities.py:273` — resolve_graph already reads/validates the registry once and returns recorded ResolvedNode values.
- `factory/activities/agent_activities.py:303` — _resolve_node retains model, fallback list, timeout, context, effort and allowance but omits agent/route.
- `factory/activities/agent_activities.py:348` — resolve_persona resolves the independent judge; reuse its conversion semantics.
- `factory/workgraph/models.py:284` — ResolvedNode; `factory/workgraph/models.py:309` — ResolvedPersona carries agent/route.
- `factory/workgraph/workflow.py:1817` — EpicWorkflow._resolve currently supplements recorded activity data by _read_registry, and then constructs rung routing from that live file.
- `factory/workgraph/workflow.py:1989` — _read_registry explicitly documents its workflow filesystem defect.
- `factory/workgraph/workflow.py:1280` — startup resolution precedes owner/allowance admission; `factory/workgraph/workflow.py:1322` — judge resolution occurs separately.
- `factory/cli/nouns/build.py:1409` — _query_status queries before describe and degrades on query refusal; preserve its factual formatting and transport behavior.
- `factory/worker.py:118` — existing activity registration; keep actual worker/CLI registrations coherent if a changed interface genuinely requires it.
- `tests/test_interpreter.py:1283` — ScriptedWorld activity fixtures record existing schemas/command expectations; preserve every inherited test ID and meaningful assertion.

Resolve moved names again on the actual dispatched tree before editing.

## Design

Prefer the existing resolve_graph activity and additive typed recorded snapshot data over a parallel resolver/controller. It already owns one validated registry read. Carry complete applicable persona values from that read, including the judge and selectable rungs, so startup does not mix two versions of the registry. Reuse the existing node/persona conversion and validation helpers. Keep a single coherent frozen decision for agent, route, actual model/fallbacks, effort, timeout/context, write scope and allowance; never route by model-name heuristics. Deterministic/nonselected roles keep their existing optional semantics. No credential material enters history.

Distinguish new complete snapshot payloads from legacy data using a compatible recorded shape or proper Temporal patch boundary. New-history node, rung and judge selection must use recorded data only; its workflow path must not call _read_registry/load_personas or read an environment/config file. Preserve the legacy activity names/payloads/command order where older histories require them. Legacy fields missing from recorded data are actually unavailable: retain the original declaration for historical replay, do not guess a route from an alias, rewrite the history, add an activity to old history or claim arbitrary-current-registry replay support for those old payloads.

The supported completed-status boundary must identify the exact execution and consume its real recorded completion result, avoiding a replay-backed query when that completed result supplies the facts. Pin result lookup to the described run_id: completion-result APIs must never follow a newer or continued run. Require the expected result shape and preserve failure/unavailable/transport facts rather than manufacturing a completed document. Running executions continue their supported query path. Keep existing JSON/human vocabulary, optional usage behavior and graceful query-refusal behavior for cases with no usable completed result. This is terminal provenance, not the separately selected246 deadline change; do not implement that future maintenance fix here.

New independent controls should record a real Temporal history using production snapshot resolution, then change/remove the owned registry and make workflow registry reads raise if touched. Exercise ordinary gateway and Sol subscription nodes, independent Kimi routing and a selected recovery rung with distinct model/effort/allowance values. Compare actual selected identity/argv/owner/key constraints and replay launch count, not a mirrored expected constant. Validate malformed/foreign snapshot and missing selected-role refusals plus owned cancellation/cleanup. Existing scripted fixtures that still return legacy payloads remain legacy coverage; they cannot substitute for the new recorded-path positive and negative tests. Change fixture bodies only where an actual interface requires it, preserving original assertions and IDs.

## Named traps

- **A filesystem snapshot is not recorded history**: reading personas once in workflow code still repeats with today's bytes during replay. Only an activity result/history value freezes the actual decision.
- **Legacy facts cannot be invented**: the actual old resolve_graph payload lacks agent/route. Preserve original-config replay and exact terminal results; never report the new Sol route for the old GLM attempt.
- **The judge can drift too**: a separately timed registry read can disagree with node/rung selection. Freeze applicable roles from one validated read while keeping Kimi independent.
- **An old fake can hide the new path**: returning a legacy ResolvedNode from every fixture can make a new branch entirely untested. At least one owned actual history must execute production complete-snapshot resolution and replay after registry removal.
- **A result must belong to the described run**: pin the closed run and refuse foreign/malformed/failed/unavailable outcomes; no result-following or implicit retry/start.
- **Owned fixtures only**: use isolated registry files/transports and before/after path identities (memory3157c0b3-9356-4999-ae27-ff968c118f87). Never alter the real operator registry, owner credentials or actual history from tests.
- **Timeout is not diagnosis**: preserve earlier assertion failures separately from containment (memory4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **An ordinary correction stays ordinary**: measure actual source and combined diff/gate input against the immutable base under98304. No truncation, exceptional grant, test deletion, limit increase or automatic extra producing attempt.

## Writes

- factory/activities/agent_activities.py
- factory/workgraph/models.py
- factory/workgraph/workflow.py
- factory/cli/nouns/build.py
- factory/worker.py only if a demonstrated registration/interface change requires it
- tests/test_250_recorded_persona_snapshot.py (new)
- tests/test_interpreter.py, tests/test_builder_reasoning_effort.py and tests/test_subscription_judge_workflow.py only for genuine fixture/interface compatibility; retain IDs/assertions
- existing focused build-status tests only where the terminal-result contract requires a real expectation change
- specs/250-recorded-persona-routing/artifacts/us1-evidence.md (new compact truthful note)

No live persona/config, Temporal history, database, CI/protection, worker service, standards, dependency,239 or240–249 production/spec edits are in scope.

## Verification and handoff

First reproduce the new-history routing drift and the exact completed-result behavior with owned independent controls. Prove both newly recorded config-independent replay and actual retained GLM original-registry replay using candidate modules, not merely cwd changed under old imports. Preserve the actual history bytes/digest and registry; all read-only real-history qualification is external, with no provider or activity execution.

Run the affected meaningful interpreter/subscription/reasoning/status controls, then unchanged full declared_gates and output/hygiene under ordinary98304. Finalize the compact tracked note and predetermined external evidence links before full verification; record later timing/proof externally so source identity stays fixed. Return for unchanged declared_pipeline, independent Kimi, genuine native speculative merge, protected delivery and factual attestation. This prerequisite does not require a new full local-serial comparison;239/US2 retains that separate complete prerequisite. Any code/source change invalidates affected verification and must be honestly rerun.

The Operator separately qualifies replay of the retained actual epic and paused roadmap, accepts genuine protected raw outcomes, prepares exact tested worker deployment and rollback, and only then resolves the US2 dispatch hold. The current250 implementer route is GPT-6.1 Sol/subscription/xhigh, independent judge Kimi/no fallback, one producing attempt and finite unchanged recovery controls. No dispatch, deployment, activation, pilot clock, comparison cell, broader resume or publication is performed by this spec.
