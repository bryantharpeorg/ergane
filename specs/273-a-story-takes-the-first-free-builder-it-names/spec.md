---
state: draft
depends_on_landed: []
---

# A story takes the first free builder it names

## Scope and authority

Bryan approved this draft on 2026-12-05 ("Yes, draft it"). That same day the
plate-solver seat, on Bryan's behalf, had asked for two things: a choice of
builder made at dispatch, and a limit on how many of one builder's stories
run at once. The Operator sent the seat a view (copied at
`~/ergane-ops/operator/reply-plate-solver-persona-choice-2026-12-05.md`), and
Bryan ruled on its two open questions:
- The limit: "Per epic is fine for now for the cap."
- Retries: "Yes, sticky". A retry keeps the persona its node was given, and
  only the promotion and debugger rungs switch it.

D-087 records both rulings. It lands with this spec's pull request.

The seat's fourth item, idle time per persona, is out of scope. This spec
reports each persona's in-flight count and how long a waiting node has
waited. It does not report idle time.

271 is an open draft (#920). 272 has landed. The epics running in
plate-solver are unaffected: their graphs name no `personas:` and their
manifest declares no `persona_concurrency`.

## What happened

**A story's builder is fixed when its spec is derived.** Since 070, a Work
Graph entry may name one `persona:`. `derive_workgraph` compiles it to `WorkNode.persona`,
and `resolve_graph` reads the registry against it once, at epic start. The
only way to move a story to another builder is to kill the epic and relaunch
it from a delta graph with the entry edited.

**Nothing limits one persona's concurrency.** An epic has two concurrency
dials:
- `max_concurrent_nodes`, which applies to every node;
- `max_concurrent_subscription_nodes`, which is a field on `EpicInput` that
  no CLI flag, roadmap dial or manifest key sets.

The Codex owner lease is the only limit shared across epics, and it covers
one credential. Plate-solver's roadmap runs `max_concurrent_epics: 4` and
`max_concurrent_nodes: 4`.

**Plate-solver now has two implementers:**
- Sol, which is Codex on the subscription, behind one lease;
- `ergo-implementer`, which is claude-code over the gateway.

The owner wants three things: the hardest stories on Sol, Ergo kept busy,
and at most two Ergo builds at once. The seat's only lever is shaping each
spec's split, so that no wave of the graph makes more than two Ergo stories
ready at once. Whenever a mid-sized story waits for one builder while the
other is free, one of them sits idle.

**The choice point already exists.** Every attempt is routed by persona name
through the epic's persona snapshot. That is how the debugger and promotion
rungs run a node as another persona (075-US1). So a node can be dispatched
as a persona its graph did not name first, with no new registry read, as
long as that persona is in the snapshot. The scheduler also already skips a
node whose class is full and moves on to the next ready node. It does that
for the subscription limit (070-US4 FR-010).

## User Scenarios & Testing

### User Story 1 - A story names the builders it may use (Priority: P1)

As a spec author, I want a story to list the personas that may build it, in
order of preference, and I want each one checked the way a single `persona:`
is checked. Then a list that cannot be dispatched is refused before any key
is issued.

**Independent Test**: Derive and validate graphs whose entries declare
`personas:` through the real `derive_workgraph`, `validate_workgraph`, spec
validation's persona layer, the dispatch preflight's alias sets, builder
readiness's freeze and check, `derive_delta`, and the `ergane build ship` dispatch
summary. Then rerun the existing derive, model, delta, readiness, alias and
registry suites, unedited.

**Acceptance Scenarios**:

1. **Given** a Work Graph entry `US1: {depends_on: [], implements: [FR-001], personas: [implementer, ergo-implementer]}`, **When** it is derived, **Then** the node's `persona` is `implementer` and its `personas` is `["implementer", "ergo-implementer"]`. **And** `WorkNode(**asdict(node))` equals the node.
2. **Given** an entry with `personas: [implementer]`, **When** it is derived, **Then** the node is the node `persona: implementer` derives, with `personas` empty.
3. **Given** an entry that declares both `persona:` and `personas:`, **or** whose `personas` is an empty list, not a list, holds a non-string or blank entry, or names one persona twice, **When** it is derived, **Then** derivation refuses it. The rejection's key is `personas`, and it names the story.
4. **Given** a graph whose node lists a candidate that is not in the registry, a candidate that resolves no timeout, or a candidate whose `agent` is `none`, **When** `validate_workgraph` runs, **Then** it raises `WorkGraphError` naming the node and that candidate. **And** spec validation's persona layer reports one `persona_registry` finding for each missing candidate.
5. **Given** a node listing `implementer` and `ergo-implementer`, **When** `first_attempt_aliases` and `aliases_to_check` run, **Then** the first holds the attempt-1 alias of both, and the second counts both personas' models.
6. **Given** a graph in which some node lists more than one persona, **When** `freeze_builder_requirements` runs, **Then** it freezes `candidate_runners`, mapping that node's id to the sorted runners of every persona it lists. **And** `required_tools` includes each of those runners. **And** an attempt on that node whose runner is any of them passes the runner check. **And** a runner that is not among them, not the node's own and not a rung's still refuses, saying "selected runner changed after dispatch".
7. **Given** a graph in which no node lists more than one persona, **When** `freeze_builder_requirements` runs, **Then** it returns exactly the mapping it returns today, with no `candidate_runners` key. **And** requirements frozen without the key keep today's check.
8. **Given** a delta graph built from a graph whose kept node lists two personas, **When** `derive_delta` keeps that node, **Then** the kept node's `personas` is unchanged.
9. **Given** `ergane build ship`'s dispatch summary for a node listing two personas, **When** it prints, **Then** the node's line reads `personas implementer, ergo-implementer` where a single-persona node's reads `persona <name>`. **And** the three structural registries used where no real registry is read answer every candidate: spec validation's, `ergane build`'s and `workgraph`'s.

---

### User Story 2 - A target limits how many of one persona's nodes run at once (Priority: P1)

As an Operator, I want a target's manifest to say how many nodes routed to a
persona may be in flight at once within an epic. Then a builder with a narrow
rate or a single lease is never handed more stories than it can run, and the
scheduler fills the other slots with stories that use someone else.

**Independent Test**: Read v1 and v2 manifests through the real
`load_factory_config` and `load_persona_concurrency`. Run real
`EpicWorkflow` epics through `tests/test_interpreter.py`'s harness with and
without a declaration, and read the result through `epic_status` and
`ergane build status`'s renderer. Rerun the existing scheduler, subscription,
manifest, roadmap, status and payload-shape suites, editing only the one
pinned key list.

**Acceptance Scenarios**:

1. **Given** a v2 manifest declaring `persona_concurrency: {ergo-implementer: 2}`, **When** it is loaded, **Then** `FactoryConfig.persona_concurrency` and `load_persona_concurrency(repo)` both return `{"ergo-implementer": 2}`. **And** a manifest that omits the key returns `{}`.
2. **Given** a v1 manifest that declares `persona_concurrency`, **or** a v2 manifest whose value is not a mapping, whose key is blank, or whose number is `0`, negative, `true` or a string, **When** it is loaded, **Then** it raises `FactoryConfigError`, and the message names `persona_concurrency`.
3. **Given** a target declaring `persona_concurrency`, **When** `ergane build start` dispatches an epic, and **when** the roadmap's `read_loop_config` reads the clone, **Then** the epic's `EpicInput.persona_concurrency` and `ReadLoopConfigResult.persona_concurrency` each carry the declaration. **And** the roadmap passes it into the child epic.
4. **Given** four ready nodes routed to `ergo-implementer`, `max_concurrent_nodes=4` and `persona_concurrency={"ergo-implementer": 2}`, **When** the epic runs, **Then** no running set ever holds more than two of them, and the epic completes with all four dispatched.
5. **Given** two ready `implementer` nodes declared after three ready `ergo-implementer` nodes, `max_concurrent_nodes=4` and `persona_concurrency={"ergo-implementer": 2}`, **When** the epic runs, **Then** both `implementer` nodes are in flight while the third `ergo-implementer` node waits.
6. **Given** a REJECTED landing whose node's persona is at its limit, **When** the scheduler passes, **Then** the recovery waits for that persona's slot. **And** it is dispatched before any fresh node of that persona when a slot frees.
7. **Given** an `EpicInput` with no declaration, **When** the epic runs, **Then** it schedules exactly as today and records no `persona-concurrency-v1` marker. **And** with a declaration, the marker is consulted once. **And** with the marker reported absent, no node waits for a persona slot.
8. **Given** a declaration whose number is not a positive integer, or is a `bool`, **When** `EpicWorkflow.run` starts, **Then** it fails at once with a non-retryable `ApplicationError` naming `persona_concurrency`, as it does for `max_concurrent_nodes`.
9. **Given** an epic with a declaration, **When** `epic_status` is queried while a node waits for a slot, **Then** it carries `persona_concurrency`: for each declared persona, its number, its in-flight node ids, and each waiting node id with the workflow time it began waiting. **And** `ergane build status` prints a `persona concurrency` block after the ladder dials, with one line per declared persona. **And** with no declaration, or a worker that predates this story, no such block is printed.
10. **Given** a node that waited for a slot, **When** it is dispatched, **Then** the scheduler's `dispatched` event carries the node's persona, and its detail names the seconds it waited.

---

### User Story 3 - A node takes the first free builder it names, and keeps it (Priority: P1)

As an Operator, I want a story that lists several builders to start on the
first one with a free slot, and to stay on it for the rest of the epic. Then
both builders stay busy, and a retry is still the same builder working from
new evidence.

**Independent Test**: Run real `EpicWorkflow` epics through
`tests/test_interpreter.py`'s harness over graphs whose nodes list two
personas, with and without `persona_concurrency`. Read which persona each
attempt key was issued for, `epic_status`, the attestation launch record
and `ergane build status`'s node lines. Then rerun the scheduler, ladder,
recovery, rerun, attestation and account-execution suites, unedited.

**Acceptance Scenarios**:

1. **Given** two ready nodes each listing `[implementer, ergo-implementer]`, `max_concurrent_nodes=4` and `persona_concurrency={"implementer": 1}`, **When** the epic runs, **Then** the first-declared node's attempt keys are issued for `implementer` and the second's for `ergo-implementer`.
2. **Given** a node chosen as `ergo-implementer` whose first attempt fails its gates, **When** the ladder retries it after `implementer` has a free slot, **Then** the retry's key is still issued for `ergo-implementer`. **And** when the ladder reaches its debugger rung, that attempt runs as `debugger`.
3. **Given** a node chosen as `ergo-implementer` whose landing is rejected, **When** its recovery re-syncs cleanly, and **when** D-086's collision rerun reruns it, **Then** each runs as `ergo-implementer`.
4. **Given** a node whose every candidate is at its limit, **When** the scheduler passes, **Then** the node waits, listed under each candidate in `epic_status`'s `persona_concurrency`. **And** on the first pass where a candidate frees, it takes the first free candidate in its own order.
5. **Given** a candidate with no declared number, **When** the node is dispatched, **Then** that candidate is always free, so a node listing it first always takes it.
6. **Given** a node that has been chosen, **When** `epic_status` is queried, **Then** the node carries `builder` (the chosen persona) and `candidates` (its list). **And** `ergane build status` prints `builder ergo-implementer of implementer, ergo-implementer` on its line. **And** its first attempt's `RungSelection.reason`, as recorded in the attestation launch journal, reads `first free of implementer, ergo-implementer`.
7. **Given** a node listing a candidate absent from the epic's persona snapshot, **or** any node listing more than one persona in an epic without a recorded routing snapshot, **When** the epic starts, **Then** it fails with a non-retryable `GRAPH_INVALID` naming the node and the persona.
8. **Given** an account-backed target, **When** the epic starts, **Then** every candidate's route is checked as the node's own is today, and a refusal names the node and the candidate.
9. **Given** a graph in which some node lists more than one persona, **When** the epic runs, **Then** the `persona-choice-v1` marker is consulted once. **And** with it reported absent, every node runs as `WorkNode.persona` exactly as today. **And** a graph without candidates consults no marker.
10. **Given** `docs/architecture.md`, **When** it is read, **Then** its personas section describes `personas:`, `persona_concurrency` and the sticky choice, and names D-087.

---

### Edge Cases

- **A candidate repeated across nodes.** Each node chooses independently.
  Declaration order decides which ready node takes a freed slot first, as it
  does today (R10).
- **A limit naming a persona no node uses.** It is carried and reported, and
  it never applies.
- **The chosen persona's rung switches mid-ladder.** A node counts against its
  chosen persona for its whole life in the epic, including while its debugger
  rung runs as another persona. That is conservative: the chosen builder may
  sit idle while the node is being debugged.
- **A recovery for a chosen node.** It waits for the chosen persona's slot. It
  never re-chooses.
- **The Codex owner lease.** A node chosen as a Codex persona whose lease is
  held by another epic waits at owner admission, holding its slot. The choice
  does not read the lease.

## Functional Requirements

- **FR-001**: A Work Graph entry MAY declare `personas:`, a list of distinct, non-blank persona names, instead of `persona:`. Declaring both, or an empty or malformed list, MUST be refused at derivation under the key `personas`. A one-entry list MUST compile exactly as `persona:` does.
- **FR-002**: `WorkNode` MUST gain `personas: list[str]`, empty unless the entry listed two or more. When it is non-empty, `persona` MUST be its first entry. Every graph that lists none MUST compile, validate and route as today.
- **FR-003**: `validate_workgraph` and spec validation's persona layer MUST hold every candidate to the rules a node's own persona is held to: in the registry, resolving a timeout, and not deterministic. They MUST name the node and the candidate. The three structural registries MUST answer every candidate.
- **FR-004**: `first_attempt_aliases` and `aliases_to_check` MUST include every candidate.
- **FR-005**: `freeze_builder_requirements` MUST freeze `candidate_runners` and add those runners to `required_tools`, only when some node lists more than one persona. The runner check MUST accept a node's candidate runners. Requirements without the key MUST keep today's check.
- **FR-006**: `derive_delta` MUST keep a kept node's `personas`. The `ergane build ship` dispatch summary MUST print a node's candidates.
- **FR-007**: A v2 manifest MAY declare `persona_concurrency:`, a mapping from non-blank persona name to positive integer. `FactoryConfig` MUST carry it, and `load_persona_concurrency` MUST return it, `{}` when absent. A v1 manifest declaring it, and any malformed value, MUST raise `FactoryConfigError` naming the key.
- **FR-008**: `EpicInput` MUST carry `persona_concurrency`, defaulting to empty. `ergane build start` and the roadmap's `read_loop_config` MUST pin it from the same manifest read that pins `diff_refusal_bytes`, and the roadmap MUST pass it into the child epic. `EpicWorkflow.run` MUST refuse a malformed value at start.
- **FR-009**: When `persona_concurrency` is non-empty and `workflow.patched("persona-concurrency-v1")` answers true, the scheduler MUST NOT dispatch a node, fresh or recovery, whose persona already has its declared number of nodes in flight in this epic. It MUST move on to the next ready node.
- **FR-010**: With no declaration, the scheduler MUST behave exactly as today and MUST NOT consult the marker.
- **FR-011**: `epic_status` MUST carry, for each declared persona, its number, its in-flight node ids and its waiting node ids with when each began waiting. `ergane build status` MUST print them as a `persona concurrency` block after the ladder dials, and MUST print no block when there is none.
- **FR-012**: The scheduler's `dispatched` event MUST carry the node's persona, and the seconds a waiting node waited.
- **FR-013**: When any node lists more than one persona and `workflow.patched("persona-choice-v1")` answers true, a node with no recorded builder MUST be dispatched as the first candidate with a free slot. A candidate is free when it has no declared number, or has fewer nodes in flight than its number. A node with no free candidate MUST wait.
- **FR-014**: The choice MUST be recorded on the node and MUST hold for the node's life in the epic: ladder retries, judge retries, a recovery's clean re-sync and D-086's collision rerun. The promotion and debugger rungs MUST override it as they override `persona:` today.
- **FR-015**: Every candidate MUST be in the epic's persona snapshot, and a node listing candidates MUST require recorded routing. Both MUST be checked at epic start and refused as `GRAPH_INVALID` naming the node and persona.
- **FR-016**: The account-execution route check MUST cover every candidate and name the candidate it refuses.
- **FR-017**: `epic_status` MUST carry each node's `builder` and `candidates`. `ergane build status` MUST print them. The first attempt's `RungSelection.reason` MUST read `first free of <candidates>`.
- **FR-018**: With the marker absent, every node MUST run as `WorkNode.persona`, exactly as today.
- **FR-019**: `docs/architecture.md` MUST describe `personas:`, `persona_concurrency` and the sticky choice, and name D-087.

## Success Criteria

- **SC-001**: Plate-solver can declare `persona_concurrency: {implementer: 1, ergo-implementer: 2}`, list `[implementer, ergo-implementer]` on mid-sized stories and `[implementer]` on the hardest. Within one epic, Sol then never has a second story and Ergo never a third, and no story waits while a builder it names is free.
- **SC-002**: Every epic whose graph lists no `personas:` and whose target declares no `persona_concurrency` replays and schedules byte for byte as before. Every existing suite named in the plan passes unedited, except the one pinned manifest key list.

## Out of scope

- **A host-wide limit.** The number applies per epic (Bryan, 2026-12-05). A
  pool of slots shared across epics, built like the Codex owner lease, is a
  later spec. While the limit matters, plate-solver keeps
  `max_concurrent_epics` at 1 or shapes its splits.
- **Choosing by lease.** The choice does not read the Codex owner lease. A
  chosen Codex persona whose lease is busy waits at admission, as it does
  today.
- **Idle time per persona.** Status reports in-flight nodes and how long a
  waiting node has waited. It does not report idle time.
- **Switching builders on retry.** The choice is sticky (Bryan, 2026-12-05).
  "Ergo fails, then Sol" is `promotion_persona`'s job.
- **`max_concurrent_subscription_nodes`.** It stays as it is, settable by no
  caller.
- **A difficulty field, automatic routing, or refinement-time choice.** The
  author orders the list. Nothing infers it.
- **`derive_delta` dropping `consumes` and `kind`.** `derive_delta` rebuilds a
  kept node without D-086's `consumes` and `kind`. US1 adds `personas` beside
  them and does not fix them. That is a separate finding.
- **Deploying the change.** It reaches an epic only once the worker runs the
  landing commit. Deploying it is an Operator action on Bryan's word.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  consumes: {}
  concurrent_with: [US2]
US2:
  depends_on: []
  implements: [FR-007, FR-008, FR-009, FR-010, FR-011, FR-012]
  consumes: {}
  concurrent_with: [US1]
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-013, FR-014, FR-015, FR-016, FR-017, FR-018, FR-019]
  consumes:
    US1: [factory/workgraph/models.py::WorkNode.personas]
    US2: [factory/workgraph/workflow.py::EpicInput.persona_concurrency]
```

The graph opts into D-086's grammar, so every story declares what it
consumes. There are three stories, of width 2 and longest chain 2.

- **US1 and US2 run in parallel.** The compile side and the limit share only
  `factory/cli/nouns/build.py`. US1 changes `_persona_registry` and the
  dispatch summary, and US2 changes `_start_epic`, the manifest read beside
  `load_packet_policy`, and the status lines. Those are separate functions,
  hundreds of lines apart. Both stories waive the inference with
  `concurrent_with`, and a collision there is a clean sync under 069's free
  rebase.
- **US3 waits on both merges.** It reads `WorkNode.personas`, which US1 adds,
  and it extends the scheduler check and `epic_status` block around
  `EpicInput.persona_concurrency`, which US2 adds.
