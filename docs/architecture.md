# Ergane — Agentic Software Factory

Ergane turns Spec Kit feature specs into merged, verified code by dispatching headless
coding agents through a Temporal-orchestrated DAG, with per-node usage attribution,
mechanical acceptance-criteria verification, and GitHub's native merge queue for landing.

This document describes the target architecture. The decision log with rationale is in
[decisions.md](decisions.md). Build order is strict: **usage tracking → verification →
minimal interpreter (005) → merge, built by the factory itself** (D-017 as amended by
D-024), with component 1 pivoted from budget enforcement to usage tracking (D-021).
Each component is specified first under `specs/` (GitHub Spec Kit, D-020) —
[001-usage-tracking](../specs/001-usage-tracking/spec.md) (**implemented**, §5),
[002-verification-gating](../specs/002-verification-gating/spec.md) (**implemented**,
§6 and §9),
[005-workgraph-interpreter](../specs/005-workgraph-interpreter/spec.md)
(**implemented**, §3 and §8),
[003-merge-queue](../specs/003-merge-queue/spec.md) (**implemented**, §7), plus
the deferred
[004-budget-enforcement](../specs/004-budget-enforcement/spec.md). The merge
component was the first epic the factory dispatched against itself (D-024);
its onboarding story (§7) is what makes a repo a valid dispatch target.

## 1. System overview

```mermaid
flowchart TB
    subgraph intent [Intent layer — Spec Kit]
        OS["specs/&lt;feature&gt;/<br/>spec.md · plan.md · tasks.md"]
        WG["workgraph.json<br/>(DAG: nodes + edges)"]
        OS --> WG
    end

    subgraph temporal [Temporal — namespace 'factory']
        INT["WorkGraph interpreter workflow<br/>(one per epic, generic)"]
        NQ[[task queue 'workgraph']]
        INT --- NQ
    end

    subgraph worker [Worker host]
        BM["usage middleware<br/>(key lease / poll / teardown)"]
        AA["agent activity<br/>(adapter: Claude Code, ...)"]
        VF["verifier activities<br/>(gates + output check + judge)"]
        WT[("git worktree<br/>per node")]
        FDB[(".ergane/<br/>ledger.db · verification.db")]
        BM --> AA --> WT
        WT --> VF
        BM --> FDB
        VF --> FDB
    end

    subgraph llm [LiteLLM proxy (deployed)]
        VK["virtual key per node<br/>no cap · metadata.node_id"]
        MODELS["vLLM (DGX Spark) · Ollama Cloud · Anthropic"]
        VK --> MODELS
    end

    subgraph gh [GitHub]
        PR["PR per node branch"]
        MQ["native merge queue<br/>(rebase + required checks)"]
        PR --> MQ
    end

    TG["Telegram notifier<br/>send activity + callback bridge<br/>(inline-button approvals → signals)"]

    WG --> INT
    NQ --> BM
    AA -- "ANTHROPIC_BASE_URL + virtual key" --> VK
    VF -- pass --> PR
    INT <--> TG
    TG <--> FDB
```

**Node lifecycle:** `PENDING → (deps met) → KEY_ISSUED → RUNNING → VERIFYING →
{PASSED → PR_OPEN → ENQUEUED → MERGED} | {FAILED → retry/escalate}`. Every terminal
state tears down the key and writes the usage ledger. (A `BUDGET_BREACH` state joins
the lifecycle only if deferred spec 004 is reactivated.)

A stuck node whose ladder is exhausted has a third exit: the operator may finish
the work by hand and signal `complete_node_externally`. The signal is accepted only
when the ladder has run out of road (the command that sends it refuses, and sends
nothing, when no ladder is running to read it), the provenance string is recorded in the
verification row, and the work then proceeds through the normal gates, judge and
merge queue. This path is deliberately awkward — an explicit operator command,
a required provenance, no automatic invocation — because the factory's default
claim is that no production code here is written by a human. The number of times
the hatch has been used is a durable, idempotent, queryable count; the target is
zero, and the count surface says so.

**Landing a story by hand.** A node past that point still has its branch, and an
operator may land it with their own pull request. The factory finds that landing by
what the merge commit says, so it has to name the story: a title of the form
`<epic>/<node>: US1 - <text>`, or a line `Rescue: <epic>/<node>: US1` in a commit
message on the branch. The trailer does not belong in the pull request's description
alone, because a squash merge may not keep it. A landing that names nothing is code on
the branch that `ergane spec landed` cannot see and a later delta rebuilds. A story that
has landed before and was reopened needs the trailer or the bare title
`<epic>/<node>: US1`: a title that says more fills in a story with no landing and never
moves one that has. And because only the shape of a title is read, `US1 - <text>` and
`US1 (<text>)` after `<epic>/<node>: ` are reserved for landings, whatever the text says.
The exact lines are printed by the landing escalation, by `ergane build why` and
`ergane build status` for a landing that ended KILLED, by
`ergane build complete-node-externally`, and by `ergane spec landed`.

## 2. Intent layer: Spec Kit feature specs (D-023)

The system of record is the target repo's `specs/` directory of Spec Kit feature specs
(D-023 — the intent-layer *role* of D-001 survives; the grammar is now Spec Kit,
superseding vanilla OpenSpec deltas). The factory consumes:

- `specs/<feature>/spec.md` — **feature specs**, the source of acceptance criteria.
- `specs/<feature>/plan.md` / `tasks.md` — context handed to agent prompts.
- Later: an optional `workgraph.json` making the DAG explicit.

Criteria parsing is mechanical (no LLM). Grammar the parser keys on (the Spec Kit
template):

| token | meaning |
|---|---|
| `### User Story <n> - <title> (Priority: P<m>)` | story requirement (level-3); key = `US<n>`; title and priority captured |
| `**Acceptance Scenarios**:` | introduces the story's numbered scenario list; the list ends at the first line at the left margin that is not an item |
| `<k>. **Given** … **When** … **Then** …` | one acceptance criterion; scenario id `US<n>-S<k>`; the bold **Given/When/Then/And** segments are the steps, captured verbatim in order. Everything indented under the item belongs to it: bullets, further paragraphs, a fence |
| `- **FR-###**: <body>` | functional requirement (bullets under `### Functional Requirements`); key = `FR-###`; body must contain `MUST` or `SHALL`, and holds everything indented under the bullet |

Headers match `/^(#{1,6})\s+(.+)$/` with code fences masked. Validation errors name the
exact offender: a user story with zero acceptance scenarios, an FR without MUST/SHALL, a
scenario item with no bold keyword steps, duplicate requirement keys, or a requested
requirement key absent from the spec. `ergane spec validate` also refuses what the
parser would drop or merge without a word: a scenario or a step written after its list has
ended, and a numbered scenario indented into the one above it. Spec Kit has no CLI/JSON
emitter — the markdown parser is the sole mechanical path — and Ergane's own `specs/`
corpus doubles as real-world fixture material (D-024).

## 3. Orchestration: the WorkGraph interpreter (spec: `specs/005-workgraph-interpreter/`)

**Implemented** as the bootstrap kernel's third component (D-024). One **generic**
Temporal workflow — `EpicWorkflow`, namespace `factory`, task queue `workgraph` —
interprets a JSON DAG per epic (D-002). No codegen: the workflow's logic is fixed;
graph *data* varies. This keeps Temporal replay deterministic and sidesteps per-epic
versioning.

Layout, all under the single `factory` package (D-004):

| module | role |
|---|---|
| `factory/workgraph/models.py` | `WorkGraph` / `WorkNode` / `NodeState` / `EpicState` / `AttemptContext` / `AdapterResult`, plus pure start-time graph validation |
| `factory/workgraph/derive.py` | pure: epic spec text → `WorkGraph` via the `## Work Graph` section (D-025) |
| `factory/workgraph/prompt.py` | pure two-loop attempt-prompt assembly (inner ralph contract advisory, outer 002 ladder authoritative) |
| `factory/workgraph/worktree.py` | one worktree per node: ensure / salvage / remove / diff |
| `factory/workgraph/adapter.py` | the D-018 seam — `AgentAdapter` + `ClaudeCodeAdapter` (§8) |
| `factory/workgraph/progress.py` | whether a running attempt's output, session files or CPU time moved, read beside the heartbeat (§5.2) |
| `factory/workgraph/provider_limits.py` | whether a CLI's own session file says its provider refused it for a limit, and when that limit resets |
| `factory/workgraph/workflow.py` | `EpicWorkflow`: the interpreter itself, pure decisions only |
| `factory/workgraph/cli.py` | handlers for `ergane spec derive` and `ergane build start/status` (§3.2) |
| `factory/roadmap/models.py` | `SpecState` / `LandedKind` / `LandedStatus` / `SpecReadiness`, pure frontmatter reader (`read_roadmap`) and readiness (`compute_readiness`) with the attested/observed seam (FR-003) and US4's read-only `amended` drift signal |
| `factory/roadmap/workflow.py` | `RoadmapWorkflow`: the scheduler, one level above the interpreter — dispatches dispatchable specs as child `EpicWorkflow` runs, continue-as-new at quiescence (FR-007), `pause`/`resume`/`promote` signals + `roadmap_status` query (FR-008); US4 routes drift through an injected resolver backed by the `drift_for_spec` activity and derives every dispatch through `derive_delta`; 031 wraps the run boundary to record failures durably and send a notice (no buttons, no deadline, no pending row) before re-raising the original exception, and reports recovery the same way |
| `factory/activities/roadmap_activities.py` | `clone_target` / `derive_spec` / `drift_for_spec` / `preflight_spec` / `onboard_target` / `count_open_epics` — the roadmap's pre-dispatch surface; `derive_spec` reads landed facts and pinned fingerprints inside the activity so workflow code never shells git |
| `factory/activities/notify_activities.py` | `send_escalation` / `expire_escalation` / `settle_escalation` / `send_question` / `find_ferried_question` plus US4's `record_roadmap_failure` and `reset_roadmap_failures`: the evidence-first notification surface; roadmap failures are recorded before delivery is attempted so a down notifier loses only the message (FR-010). `settle_escalation` (041-US2) is `expire_escalation`'s mirror for the answered direction, so the row settles on the workflow's transition rather than on whichever channel happened to answer (FR-013) |
| `factory/escalation/workflow.py` | `EscalationWorkflow` (041-US2): one human decision per workflow — ID = correlation id, delivery an activity through the US1 messenger adapter, expiry its own durable timer, answer via 008's `escalation_resolved` signal, result `ANSWERED(resolution, identity) \| EXPIRED`. Startable standalone by a caller with no epic or as a child by one that has; settles its own row on every terminal transition; `escalation_status` query is what `ergane escalations list` reads |
| `factory/escalation/client.py` | the client side of the above: `mint_correlation_id` / `start_escalation` (the starter mints the id, because a workflow id must exist before `start_workflow`), and `open_escalations`, which enumerates running `EscalationWorkflow`s through Temporal's visibility index and asks each one what it is waiting for — never a store scrape (FR-008). `open_questions` enumerates running `QuestionWorkflow`s the same way and joins each to its store row for the text, because that workflow has no query; a question an agent asked in flight has no workflow, so its pending row is listed while its epic runs and its node is still on the attempt that asked |
| `factory/supervision/alert.py` | 042-US1: the out-of-band alert, and the one page in the system that is *not* an escalation. `StackAlert(service, condition, duration)` → `render_alert` → 041's messenger seam, directly: no Temporal client, no workflow, no row, no expected reply, a local log as its only record. It exists because an alert saying Temporal is down cannot be hosted by Temporal, which is also why 041 FR-002 made that seam a plain library. A failed send is data — logged, complained about on stderr, `exit_code` non-zero — never an exception, because a supervisor that crashes on a failed send has stopped supervising |
| `factory/supervision/units.py` | 042-US2: the systemd user units, generated rather than shipped, because a static file cannot name the operator's install path. `resolve_layout` → `generated_files` → `install` / `uninstall`, with `ergane worker install` as the noun (`factory/cli/nouns/worker.py`). Carries three lessons from a host outage: `KillMode=control-group` so stopping a unit takes agents and their spawned test servers with it, a slice bounding memory and tasks so a leak cannot take the host, and a bounded restart rate so a flap cannot deepen an OOM storm. The probe's own unit and timer belong to 042-US4 with the probe itself: generated ahead of it they would name a module that does not exist yet, and Python's exit 1 on `ModuleNotFoundError` sits inside the `SuccessExitStatus=0 1` such a unit declares — the timer would read green while supervising nothing. Provenance is a digest recorded at install time, so uninstall removes exactly what it wrote and reports rather than deletes a same-named unit it did not; the in-flight-epic refusal is a read through the roadmap's own capacity query, imported lazily so the probe's import graph stays free of Temporal |
| `factory/supervision/probe.py` | 042-US4: the timer's process — unit liveness, host memory headroom, reachability, and the orphaned-test-server reap that is the one thing it does which systemd cannot. One `Host` seam carries every reading, which is what lets the 2026-08-11 orphan class be tested against a *string* rather than a seeded population of the processes that killed the host. It reports and never remediates (FR-014, asserted over its own executable source); alerts are edge-triggered under a heartbeat; an alert nobody received exits 2, outside the `SuccessExitStatus=0 1` its unit declares |
| `factory/roadmap/cli.py` | handler for `ergane spec list` — the offline roadmap render (US1); US4 shows `amended` for drifted landed specs while remaining offline-safe (no git reads) |
| `factory/workgraph/landed.py` | Reader side of the landing attribution contract: `landed_facts` scans default-branch history once for the queue grammar (`_LANDING_RE`), the historical pre-queue merge grammar (`_HISTORICAL_LANDING_RE`), and the two ways a person's own landing names its story: a `Rescue:` trailer in the commit body (`_RESCUE_TRAILER_RE`), or a title with ` - <text>` or a parenthetical after the story key (`_HAND_TYPED_LANDING_RE`), which only fills a story the others did not find; `fingerprint` pins a story's judgeable content at a revision. `LandedKind` has four provenances: `OBSERVED` from the queue grammar, `ATTESTED` from `state: landed` frontmatter, `HISTORICAL` from git's own merge subject, and `RESCUED` from a landing made by hand. The regex in `_LANDING_RE` is the parse end of the contract whose render end is `factory.mergequeue.messages.pr_title`; `_HISTORICAL_LANDING_RE` is read-only history — the factory adds no writer. A shallow clone is refused with `IncompleteHistoryError`, naming `git fetch --unshallow`: its boundary commit reads like a first commit, so it would credit landings to the wrong place |
| `factory/workgraph/delta.py` | Pure delta derivation: `derive_delta` subtracts unchanged landed stories, reopens amended ones with provenance, guards identity, and emits a `WorkGraph` the existing interpreter runs unchanged |
| `factory/activities/agent_activities.py` | `resolve_graph` / `resolve_persona` / `prepare_worktree` / `run_agent_attempt` / `read_worktree_diff` / `salvage_worktree` / `remove_worktree` |
| `factory/worker.py` | runnable `python -m factory.worker` — registers `EpicWorkflow` + `RoadmapWorkflow` (D-031) + `EscalationWorkflow` (041-US2) plus every component's activities |
| `factory/cli/` | `ergane` root parser, noun discovery, shared exit-code contract, and noun handlers (US5) |

A node carries: `id`, `persona`, `spec_ref` (feature + requirement keys — also
the work-attribution key for usage tracking), `requirement_keys` (the acceptance
criteria 002 snapshots), `depends_on` edges, and an optional `timeout` override.
The graph is validated in full before anything dispatches — duplicate ids, dangling
edges, cycles, unresolvable personas, and producing nodes whose persona resolves no
timeout are all start-time rejections.

**Scheduling runs up to `max_concurrent_nodes` nodes at once.** The interpreter
computes the whole ready set — nodes whose every dependency has reported `PASSED`
(or `MERGED`, for `depends_on_merged` edges) — and dispatches them concurrently up
to the cap, in declaration order as the tiebreak. The cap defaults to `1`, so an
epic that does not ask for fan-out runs exactly as the sequential loop did: one
node at a time, the first ready one in declaration order, re-evaluated after each
terminal state. A merge, or a rejection the landing can recover from, is acted on as
soon as it is read: a free slot is filled then, without waiting for a running node to
finish. The cap is supplied per epic at `ergane build start` (an
`EpicInput` field, not a `factory.yaml` key) because how many agents a host can
carry is a fact about the host, not about the target repo. Parallel multi-epic
scheduling remains out of scope; the one-epic-at-a-time `.ergane/` SQLite
constraint still holds.

Per node: `PENDING → KEY_ISSUED → RUNNING → VERIFYING → PASSED | FAILED`, with
`WAITING_OPERATOR` and `KILLED` reachable from any non-terminal state. Every
attempt is bracketed by component 1's key lifecycle (§5.1) and routed by component
2's ladder (§6) — retry, debugger, escalate. An attempt that could not work on the
story at all, because its agent never started, its credential was refused or no
gate could start, spends no rung of any kind; a run of those stops on a dial of
its own (`max_pre_agent_failures`, `max_boundary_refusals`) and its page pauses
the epic if nobody answers. The agent's own self-report never touches node state
(the adapter yields process outcome and termination class only). The bracket is
per-iteration of the attempt ladder: one mint, one teardown, even when the code
between them raises. A question that parks the node is non-terminal, but the
attempt that asked it is terminal: teardown runs before the long wait, and the
next attempt after an answer or expiry mints a fresh key. When the gates and the
output check are green and the node's criteria carry acceptance scenarios, the
judge is consulted inside a key lifecycle of its own, minted for the `judge`
persona (resolved once at epic start, since no node names it) and constrained to
that persona's aliases — so scoring is spend attributed to the scorer. The
worktree is committed on every termination path before cleanup (principle VI). An
attempt's ending salvages it. A landing's ending may follow a recovery that failed or
was stopped, so the removal commits what is left first, and removes nothing it could
not commit. A cleanup step that fails is reported on the node's `housekeeping:` line
and does not change how the node ended. Epic states are `RUNNING ⇄ PAUSED`, `→
KILLED`, `→ COMPLETED` (every node terminal — which does not imply every node
passed; the run's result carries the per-node outcomes).

**Signals and query.** `pause_epic` stops new dispatch while the in-flight nodes
finish their full ladders; `resume_epic` continues; `kill_epic` cancels every
in-flight attempt, salvages each, tears down keys, archives the branch of every
node that started and did not merge, and marks every non-terminal node `KILLED`.
A node that passed under `--halt-after-pass` keeps its branch, which is what such a
run is for, until `ergane build reset` clears it.
Cancelling the workflow from Temporal does the same; only a terminate skips the
sequence, because it runs no workflow code. The notifier's `escalation_resolved`
signal (§9) carries a human's answer back into the ladder — a `PAUSE_EPIC`
resolution parks the node `WAITING_OPERATOR` and pauses the epic, also when the page
was about an agent that could not be started. A resume then runs what does not wait on
the parked node. If a story is still waiting on it once that is done, the epic pauses
again rather than completing above work it never tried. The `epic_status` query
answers with the epic state plus per-node status keyed in declaration order, so
reading it top to bottom reads the epic in the order it was authored to run.

**The runtime root.** Everything below that this document writes under
`.ergane/` — worktrees, per-node homes, transcripts, process handles, and the
three SQLite stores — sits beneath one directory. It defaults to `.ergane` in the
worker's working directory and is overridden by `ERGANE_ROOT`. The resolver always
answers with an absolute path, so git running in the target clone and the worker
reading from its own directory mean the same place. The directory was called
`.factory` before 043, and an installation that still carries the old name keeps
working: the resolver recognises it, and `ergane repo migrate-runtime-root` moves
the state across when an operator chooses to. Read paths below as relative to the
resolved root, not as literal `.ergane/` on every host.

A worker whose root would be inside an installed package refuses to run, because the
next upgrade deletes `site-packages`. The root lands there when the worker is started
from the package and `ERGANE_ROOT` is unset or relative. A sandboxed agent sees an
empty, read-only directory where the runtime root is, with its own worktree and home
mounted in it, so no store, transcript or other node's home is readable from inside.
Nothing deletes a node's home when its epic closes, because a home can hold a login or a
Codex result that was never handed back. They add up, and removing old ones is the
operator's call.

**Transcript archiving.** Every attempt's evidence lands under
`.ergane/transcripts/<epic>/<node>/attempt-<n>/` — the agent's `stdout.log` and its
session transcript, archived on every path including timeout and kill. Attempt
numbers restart with each dispatch, so when a node is dispatched again, what the
earlier dispatch left there and under `.ergane/landing/<epic>/<node>/` is first
moved into a `dispatch-<run id>/` directory beside it. Transcripts
live on the worker host beside the ledger; they are never written into a target
repo's worktree and never committed. The adapter's pid/pgid handles live alongside
under `.ergane/run/`, so a crashed worker's orphaned process group is reaped before
the next attempt relaunches.

All side effects live in activities. Workflow code makes pure decisions over graph state —
the plan-then-apply split (decide in workflow, mutate in activity) mirrors Bernstein's
`dry_run_merge → should_attempt_merge → build_merge_command` pattern and is what Temporal's
sandbox wants anyway. The workflow reads worktree diffs, spec text, and usage through
activities; it parses nothing itself.

### 3.1 The graph is compiled from the spec (D-025)

`workgraph.json` is never hand-authored. The epic's spec carries an additive
`## Work Graph` section — a fenced YAML block declaring, per user story,
`depends_on`, `implements`, and an optional `timeout`, `depends_on_merged` and
`consumes`:

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-009]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-005, FR-006, FR-007, FR-008]
  consumes:
    US1: ["app/store.py::open_store"]
```

The two edges carry different things. A merge-edge (`depends_on_merged`) opens
when the parent has *merged*, so the waiter's worktree holds the parent's code. A
pass-edge (`depends_on`) opens when the parent is *verified*, and the waiter's
worktree is cut from the landing branch as it stands then, without that code. Use
the merge-edge for any story that imports or extends what its parent writes.

The file `ergane spec derive` writes is a local build output. This repository
ignores `specs/*/workgraph.json` (D-126), because a copy goes stale when the spec
changes and names the target repository by a path on the machine that wrote it.
Derive again rather than looking for one in git.

Derivation is pure and cross-validated against the same criteria parser the verifier
uses (§2): one node per story, id = lowercased story key, `requirement_keys` = the
story key plus its `implements` FRs. A story with no declaration, a declaration for
a story the spec lacks, an unknown FR, an unknown or self-referential dependency, a
cycle, or a malformed block each fail by name and emit nothing. The Spec Kit
templates under `.specify/templates/` are **not** forked — the convention is
enforced by validation, which keeps the operator on the upstream upgrade path.

An FR belongs to the story whose diff will contain its code, because the judge
scores a story on its own diff and nothing else. `ergane spec validate` advises,
under `slice_coverage`, on an FR one story implements when only another story's
tasks cite it. To correct one, edit only stories that have not landed: a story's
entry is part of its fingerprint, so changing a landed one reopens it under
`--delta`. A landed spec gets no advice that would need such an edit.

A spec opts in to named consumed artifacts by declaring `consumes` on any story
(or declaring `kind`); it then declares `consumes` on every story, using `{}`
for none. Every edge must then be a merge-edge (`depends_on_merged`) naming the
file, optionally with a `::` symbol, that the dependent consumes from its
parent. A pass-edge is refused because it puts none of the parent's code in the
dependent's base. In a spec that does not opt in a pass-edge still compiles, and
`ergane spec validate` advises on each one whose parent may not have merged.
`kind: contract` marks a story whose interfaces, types and stubs others build
against; it must have consumers, and they consume only by symbol. A contract
story's files are frozen for every story that waits on its merge; a change to
one is asked under `## OPERATOR QUESTION`. D-086 records this rule. Opt in only
specs none of whose stories have landed: adding these declaration keys changes a
story's fingerprint and reopens its landed stories under `--delta`.

Derivation reads a second authored document when one is there: `tasks.md`
(069-US2). Two stories the spec declares independent whose *task slices* name a
common file are ordered by the inference only when the target's manifest declares
`slice_contention: order` (or the spec's frontmatter overrides it with `order`):
the later-declared one gains a `depends_on_merged` edge on the earlier. By
default the inference advises, the pair runs in parallel, and a collision is
settled after the fact by 069's free rebase or 272's rerun (D-086). The inference is
deliberately quiet: a directory, the trio every node is handed, a pair already
landed in merge order, and a pair the author declared anything about (including
a `concurrent_with` waiver) are left alone. Each inferred edge carries its
provenance in `inferred_edges` and is reported by `ergane spec validate` under
`slice_contention`. It only orders: if the earlier story ends without merging, the
later one is released and runs, where a `depends_on_merged` edge the author wrote
would have killed it undispatched. A parked story still holds it. Validation also
advises, under the same name, on a story whose tasks name no production file while
another story may run beside it: the inference has nothing to compare, and that
silence is not a clean answer. Naming the file in a task settles it, and so does
declaring the write in the Refinement Record.

### 3.2 Operator surface: `ergane spec` and `ergane build`

- `ergane spec derive <spec-dir>` — compile the spec's `## Work Graph` into
  `workgraph.json` next to the spec (or `-o`); on failure print every collected
  error and write nothing.
- `ergane build start <workgraph.json>` — start the epic as workflow id
  `epic-<epic_id>`, which is what makes a run findable without anyone writing
  down a run id; Temporal's id uniqueness *is* the one-epic-at-a-time rule.
- `ergane build status <epic-id>` — the `epic_status` query plus the execution's
  Temporal status, human-readable or `--json`. Because a query against a *closed*
  status, human-readable or `--json`. Because a query against a *closed* workflow
  still succeeds and returns its final internal state, the internal `epic_state`
  alone could read `RUNNING` for an execution Temporal has already `FAILED` — so
  the CLI reads the execution status from `describe()` and reports it alongside
  the internal state (FR-010): the epic line carries both, and `--json` adds it
  as a sibling `execution_status` key beside the query's document, never merged
  into it, so no `--json` consumer breaks. The execution status is the ground
  truth; the internal state is what the epic had in memory when the run last
  advanced. Live mid-attempt spend is read the same way — each pending
  `run_agent_attempt`'s heartbeat off `describe()`, attributed to the node its
  `activity_id` names so a wide epic charges each node alone (FR-011) — and added
  as a sibling `live_spend` key, never merged into the query document.

- `ergane build attempts <epic-id>` — one line per recorded verification, read
  from the evidence store rather than from Temporal, because the row outlives the
  workflow and the question is usually asked after the execution has aged out.
  Beside each verdict it prints how much of the diff the judge was actually shown:
  since 092 a diff between the attention budget and the repository's refusal
  threshold is judged abridged rather than refused, and a PASS taken that way has
  to be distinguishable from one taken on a diff read whole (Principle VIII).
  Rows written before that measurement existed say so rather than reading as whole.

The roadmap sitting above these commands dispatches a spec **once**. When a child
`EpicWorkflow` concludes, `RoadmapWorkflow` records the spec in `_landed` —
`landed=True` only if the epic `COMPLETED` *and* every node's landing reached
`MERGED`, otherwise `landed=False`, kind `OBSERVED` (`_landed_status_for`). The
dispatchable set then excludes anything already in that map
(`factory/roadmap/workflow.py:856-871`), so both outcomes are terminal to the
scheduler: a landed spec is done, and a finished-but-not-landed one is not retried
forever (FR-006). The map is repopulated from the carry-over across continue-as-new
(`:816`), so the exclusion outlives the run boundary rather than being reset by it.

That has a consequence worth stating plainly, because nothing announces it: an epic
that finishes with a story failed or killed leaves its spec **off the line
permanently** for the life of that roadmap run, while `ergane spec list` still shows
the spec `ready` and its unlanded stories still absent from git. The scheduler
skipping it is not a stall to wait out — it is the design — so the remaining stories
move only on an explicit operator act, a fresh `ergane build start` against a
re-derived graph. Its dependents stay blocked throughout, which is the intended
safety and the reason the skip is tolerable.

`TEMPORAL_ADDRESS` / `TEMPORAL_NAMESPACE` are honored throughout. A `tls_enabled` or
`api_key_env` declared beside the config's address reaches every connection to that
address, through `connect_kwargs` in `factory/controlplane/resolve.py`. Temporal's Web UI
remains the dashboard for anything deeper.

## 4. Personas (`personas.yaml`)

Routing is persona-first (D-012). A node names a persona; the registry resolves everything
else:

```yaml
implementer:
  agent: claude-code            # adapter name, D-018
  model: anthropic/CHANGEME     # operator's real LiteLLM alias
  fallback: local/CHANGEME
  skills: [implement, tdd]
  write_scope: worktree         # worktree | docs | read
  needs_worktree: true
  timeout: 14400                # attempt wall-clock bound, seconds (D-025)
  # budget_usd / breach_policy attributes return with deferred spec 004
```

Six personas ship in v1: `architect`, `implementer`, `verifier`, `judge`, `debugger`,
`researcher` (full table in D-012). Model names are **placeholders the operator edits** —
code never hardcodes a model, and `models` on the issued key constrains what the agent can
actually call, making the persona's model binding enforceable, not advisory.

`timeout` (D-025) is the same shape of operator-owned default: a positive integer of
seconds bounding one agent attempt, optional on agent-backed personas and forbidden
on deterministic (`agent: none`) ones, exactly as `model` is. A node's
`## Work Graph` override wins when declared; otherwise the registry answers. Code
hardcodes no fallback — a producing node whose persona resolves no timeout fails
graph validation at epic start rather than silently inheriting a constant.

## 5. Component 1 — per-node usage tracking (spec: `specs/001-usage-tracking/`)

First in build order. Pivoted by D-021 from budget *enforcement* to usage *attribution*:
track every token and dollar per node attempt, enforce nothing. **Implemented** — the
shipped layout is:

```text
factory/
├── config.py                    # persona registry loader/validation (personas.yaml)
├── usage/
│   ├── models.py                # KeyLease, UsageSnapshot, AggregatedUsage, UsageRecord, Termination
│   ├── litellm_client.py        # async admin client: /key/generate|info|delete, spend logs
│   ├── aggregate.py             # pure: spend-log rows -> AggregatedUsage (cache handling)
│   ├── ledger.py                # SQLite ledger: schema bootstrap, upsert, rollup queries
│   └── cli.py                   # read-only `ergane usage` handler (argparse, --json)
└── activities/
    └── usage_activities.py      # issue_attempt_key / poll_usage / teardown_attempt
```

Env inputs: `LITELLM_PROXY_URL` + `LITELLM_MASTER_KEY` (activities only),
`FACTORY_LEDGER_PATH` (ledger location, shared by the activities and the CLI).

### 5.1 Key lifecycle (attribution middleware around every agent node attempt)

```
issue_attempt_key ─▶ [agent runs, poll_usage on heartbeat] ─▶ teardown_attempt
     │                                                            │
     └─ POST /key/generate                                        └─ read final usage + spend logs
        NO max_budget, duration=TTL,                                 write ledger row
        key_alias="epic:node:attempt",                               POST /key/delete LAST
        metadata={node_id,epic_id,attempt,persona,spec_ref},
        models=[persona's allowed]
```

- The per-node virtual key exists purely so spend is **attributable without agent
  cooperation** — it is handed to the agent as its API credential
  (`ANTHROPIC_BASE_URL=<proxy>`, auth = virtual key), the operator's proven daily setup.
- `metadata.spec_ref` ties the key — and therefore every token spent on it — to the
  piece of work (Spec Kit feature + requirement keys) the node was dispatched for.
- `LITELLM_MASTER_KEY` is read from env **inside activities only**; it never enters
  workflow state, payloads, or logs.
- Teardown is idempotent and runs on every terminal state (pass, fail, kill, timeout).

### 5.2 Usage polling (observability only)

The agent activity heartbeats ~every 30s and snapshots current usage (`GET /key/info`).
Snapshots are retained as latest-known state — the teardown fallback when the final
read fails — and power live inspection. **No threshold triggers anything** (D-021):
no warnings, no kills. No proxy-side config changes (D-016).

A beat proves that the agent's process exists, not that it works. So about once a
minute the activity also reads whether the attempt's output, its session files or
the CPU time of its processes moved, and sends when they last did as a second
heartbeat detail (`factory/workgraph/progress.py`). After 15 quiet minutes
`ergane build status` says so beside the agent, and after 30 the operator gets one
message for that attempt. An agent is never ended for being quiet: it runs until
its own time limit, or until the operator ends it.

### 5.3 Ledger (SQLite)

One row per attempt teardown in a SQLite database (stdlib `sqlite3`, WAL mode,
concurrent-writer safe; clarified 2026-07-24): epic, node, attempt, persona, spec ref,
key alias, **input / output / cache-read / cache-write tokens**, request count, USD
where the model is priced, termination class (`COMPLETED | AGENT_ERROR | TIMEOUT |
KILLED`), issue/teardown timestamps, and a `final_usage_confirmed` flag (last-known
snapshot is recorded when the proxy is unreadable — never a fabricated zero; unknown
metrics stay NULL). Token detail is aggregated from the proxy's per-request spend logs
for the key, not agent self-reporting. Teardown upserts on `key_alias`, so re-running it
never duplicates a row.

Rollups (`factory.usage.ledger.rollup`, surfaced by the read-only `ergane usage`
CLI with `--by`, `--epic`, `--since`, `--json`): by **persona**, **epic**, **spec-ref**
across epics, **attempt** ordinal (attempt ≥ 2 is retry cost), and **node** (attempts
aggregated) — each with grand totals and an `unconfirmed_rows` count. The DDL is
documented in `specs/001-usage-tracking/contracts/ledger-schema.sql`; direct SQL against
the ledger is a supported read surface.

### 5.4 Dollars are optional, tokens are not

Token counts are recorded for every model. USD appears where the proxy prices the
model (Anthropic out of the box); registering synthetic pricing for local vLLM/Ollama
models is optional operator setup under tracking-only — it becomes mandatory only if
budget enforcement (spec 004) is reactivated.

### 5.5 Deferred: budget enforcement (spec `specs/004-budget-enforcement/`)

The fully-designed enforcement layer — per-persona caps, `BUDGET_BREACH`
classification, soft-warn at 80%, salvage-always kill, and the Telegram
bump/reroute/kill escalation — is parked in spec 004 with a reactivation checklist.
It layers onto this component's key lifecycle without restructuring.

## 6. Component 2 — verification gating (spec: `specs/002-verification-gating/`)

Two-tier, inner-loop, pre-CI (D-008, D-019). **Implemented** — the shipped layout is:

```text
factory/
├── verify/
│   ├── models.py          # enums + frozen records (CriteriaSet … EscalationRecord), compose_result
│   ├── criteria.py        # pure: mechanical Spec Kit spec parser (fence masking, §2 grammar)
│   ├── factory_yaml.py    # pure: factory.yaml schema v1 load/validate → CONFIG_ERROR
│   ├── gates.py           # gate runner: bash -c in the worktree, timeouts, scrubbed env
│   ├── diffcheck.py       # anti-rubber-stamp: worktree diff / expected artifacts
│   ├── judge.py           # pure prompt assembly + truncation + strict verdict parse, proxy call
│   ├── ladder.py          # pure: next_action(history, config) retry-ladder decisions
│   └── store.py           # SQLite evidence store: schema, upserts, escalation lifecycle
├── notify/                # Telegram notifier — §9
└── activities/
    └── verify_activities.py  # snapshot_criteria / run_gates / check_output / run_judge / record_verification
```

The pipeline, cheapest signal first:

1. **Criteria snapshot** — `snapshot_criteria` parses the dispatch-time `spec.md` (§2
   grammar) down to the node's requested requirement keys and hashes the raw bytes.
   Verification scores against that snapshot; a later edit to the spec surfaces as a
   `criteria_drift` flag on the evidence row, never as moved goalposts (FR-010).
2. **Manifest** — `factory.yaml` (schema v1 by default, v2 composable from spec 023)
   declares the repo's runtime, gate names and commands, and optionally its verification
   loop: an ordered step list (default `gates`, `diff_check`, `judge`; Ergane
   declares `diff_check`, `gates`, `judge`) and the retry-ladder
   caps (`max_attempts`, `max_judge_retries`, `debugger_cycles`, `escalation_timeout_s`).
   The parser refuses every violation by name; the loop is read at dispatch from the
   operator clone's committed manifest and pinned into `EpicInput`, where a node cannot
   move it. Gate *commands* are still read from the worktree's file, so the output check
   refuses a change to it unless the story's `writes` list that file (or, with no Refinement
   Record, its spec names it). The tests and scripts those commands run are not covered.
3. **Output-first admission, when declared** — the production output check reads the
   pinned base through the canonical scratch-index assembler before any expensive
   gate. It applies proof-of-work, hygiene (paths a node may not change, unresolved
   conflict markers) and the repository's hard size refusal over the same bytes later
   verification uses. Those bytes leave out the changed lines of the files the landing
   branch's manifest lists under `generated_paths`, and the attempt's record says how much
   that was (D-139). A refusal starts zero gates and zero judge calls. The attempt
   prompt states the base, scope and ceiling the factory will measure against, and the
   factory's native check is the only measurement (D-081).
4. **Deterministic gates and final output** — the declared gate commands run in the node's worktree in
   declaration order: per-gate timeout (default 600s, SIGTERM then SIGKILL), 32 KiB output
   tail retained as evidence, environment scrubbed so no proxy or bot credential is visible
   to the command. A missing or malformed manifest is a single `CONFIG_ERROR` result —
   never a pass by default. An output-first loop repeats the exact output check after
   gates, so gate-created residue cannot escape the returned verdict. A gates-first loop
   performs its one authoritative output check here. In either order, a write-scope node
   with an empty worktree diff fails regardless of gates; a read-scope node must instead
   produce every declared artifact, non-empty.
5. **LLM judge** — `judge` persona (cheap tier, own attribution key, read-only), scoring the
   diff strictly per scenario against the parsed acceptance criteria, with this attempt's
   own gate results carried into the prompt between the scenarios and the diff (116-US1):
   a scenario whose Then-clause names a runtime outcome is scored against what the factory
   measured, not against a patch that cannot contain a test run. The lines of a passing
   gate's output that report skipped tests are carried too, and a scenario that rests only
   on a skipped test does not pass. Bounded: the diff and the gate results are sent
   complete, apart from generated files (D-139), or scoring is refused as
   `INCOMPLETE_REVIEW_INPUT` when together they exceed 128 KiB (D-078); the response is
   capped at 16,000 tokens, sized for a reasoning model, unless the judge persona declares
   `max_output_tokens`; one request waits as long as that persona's `timeout` says, held
   between 120 and 290 seconds; a declared `fallback` scores the attempt when the first
   call is an outage, and says so (D-132); **max 2 judge retries**. On a `retry` verdict
   the judge's feedback is handed **verbatim** to the retry attempt (Bernstein's
   highest-value pattern). Skipped
   entirely when a gate already failed — a two-second lint failure costs no completion. A
   loop that excludes `judge` mints no judge key at all (SC-005).
6. **Composed verdict, recorded first** — any failing gate, a failed output check, or a
   judge `retry`/`fail` makes the attempt FAIL; a judge that is unreachable, or whose
   every reply was unreadable (D-130), never passes: the attempt is recorded FAIL and
   held on an operator escalation that names the judge's reason; RETRY re-scores the
   same diff, whether pressed or, up to three times, applied on silence; after the third
   re-score, silence pauses the epic with the attempt still held, and a resume re-scores
   it (D-124). A landing's recovery and a handed-back branch are held the same way
   (D-138). One judge finding is
   not the node's to answer for (116-US2): one asserting that a gate would fail, about a
   gate this same attempt recorded PASS. It is neutralised where `judge_accepts` is
   derived and recorded on the row as a `GateContradiction`, so a PASS composed over a
   FAIL verdict says why — the other findings, the gates and the output check all still
   stand, and while the judge-retry budget is unspent the contradiction buys a re-ask on
   that same budget rather than a node failure. The row is written
   before any routing decision, and downstream DAG edges unlock only on `PASSED` (FR-005).
   Every row written after spec 023 carries `loop_digest` and `loop_summary` — a stable
   SHA-256 of the resolved loop configuration and a human-readable one-line summary — so
   a PASS is a claim relative to a named definition of verified (FR-010, SC-006).
7. **Fail → ladder** — `ladder.next_action(history, config)` is a pure function of the
   recorded attempts: retry-with-feedback within `max_attempts` (default 3, with the 2
   judge retries bounded *inside* that total), then the `debugger` persona once, then
   Telegram escalation (§9). Escalation `RETRY` grants exactly one further attempt;
   `KILL`, `PAUSE_EPIC`, and the configured timeout end the node. An attempt that a
   spent account usage window stopped is not graded and spends no rung: its work is
   committed, its key and lease are closed, and the same rung starts again when the
   window resets (at most six hours per wait, one hour where the CLI recorded no
   reset). The fourth such stop in a row escalates with `PAUSE_EPIC` as its default.
   A landing recovery stopped this way starts its cycle again by the same rules.

### 6.1 Evidence store (SQLite)

`.ergane/verification.db` (stdlib `sqlite3`, WAL + busy timeout, `schema_version` 15) —
the same single-designated-host topology as the 001 ledger, path overridable with
`ERGANE_VERIFICATION_DB_PATH` or the legacy `FACTORY_VERIFICATION_DB_PATH`. Two tables:

- `verification_results` — one row per attempt per form, upserted on
  `(epic_id, node_id, attempt, form)` so a redelivered activity lands on the first run's
  row instead of duplicating evidence: verdict, gate results / output check / judge verdict
  as JSON evidence bundles, `judge_unavailable` and `criteria_drift` flags, criteria hash,
  spec ref, timestamps, and (since 023-US4) `loop_digest` / `loop_summary` — the resolved
  loop configuration. `judge_verdict` is NULL when the judge never ran — a different fact
  from a judge that ran and returned FAIL. Read coverage from `judge_status`, never from
  `judge_unavailable = 0`, which also holds for an attempt no judge saw: it is derived
  from the two columns as `SCORED`, `UNAVAILABLE` or `NOT_REACHED`, and the last covers a
  failed gate, a story with no scenarios and a loop without a judge, so a PASS row can
  carry it. Pre-023 rows read `loop_digest`/`loop_summary` as NULL; they are never
  backfilled. Since 118-US2 the row also carries `base_ref` — the
  base the node's worktree was pinned to, so a verdict names what it was measured against;
  it comes from `PreparedWorktree` rather than a second reading of git, and rows written
  before the column read `UNKNOWN_BASE_REF` rather than a backfilled guess.
- `escalations` — one row per operator decision, written *before* the message is sent and
  making exactly one terminal transition (a button resolution *xor* the timeout `EXPIRED`)
  under a guarded UPDATE, because the press and the workflow's timer race by design.
  `message_id` names the page that was sent and `retired_at` says when its buttons were
  taken away (§9); both stay NULL on rows from before schema 15.

Evidence round-trips as the frozen records it was written from, because the retry prompt
quotes gate `output_tail` and judge feedback verbatim and the escalation message carries
the full failure history. The DDL is documented in
`specs/002-verification-gating/contracts/verification-store.sql`; direct SQL against the
store is a supported read surface, deliberately query-friendly for a future operations UI.

The judge never runs in CI — merge-queue checks are deterministic only, so requeues and
batch bisection never multiply judge spend. The production loop that drives the ladder
ships as the documented pattern in
`specs/002-verification-gating/contracts/verification-flow.md` (exercised by a test-only
reference workflow under time skipping); the WorkGraph interpreter owns running it.

### 6.2 Explicit subscription scoring

D-059 adds an opt-in Codex/subscription completion transport behind `run_judge`,
not a producing-node adapter. The workflow freezes model, effort and timeout,
and records a keyless scoring launch.
The CLI runs tool-free with enforced ChatGPT login in a scratch read-only
directory. Prompt assembly, scenario parsing and evaluation journaling remain
shared with the gateway route. D-100 adds the Claude Code/subscription transport
beside Codex's: headless `claude` runs tool-free with the worker's token in an
empty scratch HOME, disables settings, instruction files and MCP connectors,
and accepts only a successful one-turn JSON result without permission denials,
using the same verdict parser, process bounds and heartbeat contract.
An unavailable subscription scorer cannot yield a PASS. Either scorer may declare
one gateway fallback model: after a first-call outage it scores in the scorer's
place, with its own key, job and retries, and actual agreement still required.
Outages are an exhausted or rate-limited usage window, authentication failure or
revoked or missing token, a missing, crashing or nonzero-exit CLI, its timeout or
output cap, classified by the transport rather than a tool's message text.
Isolation refusals never fall back (tool attempts, multiple messages or turns,
Claude Code's `error_max_turns` or permission denials, including results printed
before exit 1); neither do malformed zero-exit output or a re-ask's outage.
Without a fallback an unavailable subscription judge stays UNAVAILABLE, and its
attempt is held as any judge outage is.
Fallback is loud: the judge verdict names the gateway alias and `fallback_reason`,
the evaluation and launch journals retain both jobs, `ergane build status` shows
the attempt note, and the worker logs a WARNING. A refused fallback is also noted
and warned. The gateway behavior above remains the legacy/default path.
191's command and verdict choices are gated by a Temporal patch marker, and so is a
gateway judge's fallback (D-132). A subscription judge's
fallback commands are not: no history before 288 can contain a subscription judge
with a fallback, because the registry and recorded snapshot validation refused it.
See [subscription-judge.md](subscription-judge.md) for configuration and evidence.

## 7. Component 3 — merge (LAST)

GitHub-native (D-007): branch-per-node → PR on verify-pass → `gh pr merge --auto` →
GitHub's merge queue serializes, rebases onto the current queue head
(`gh-readonly-queue/...`), re-runs **deterministic required checks** against the rebased
tree, merges on green. Temporal's merge role shrinks to: enqueue → await outcome → escalate
(or route to `debugger`) on conflict/red. Unmerged work from failed/killed nodes is
preserved on its branch (salvage, §5.3) rather than deleted.

**Implemented** (US1 — the landing path; US2 — rejection recovery; US3 — target-repo
onboarding, spec `specs/003-merge-queue/`). The shipped layout is:

```text
factory/
├── mergequeue/
│   ├── models.py          # QueueOutcome / LandingState / Landing / PrSnapshot / LandingConfig / TargetRepoProfile / Finding
│   ├── classify.py        # pure: polled PrSnapshot → QueueOutcome (the reconciliation answer)
│   ├── gh.py              # GhClient — the only module that spawns gh; failure taxonomy; repo_view / rules_for_branch
│   ├── onboard.py         # pure: evaluate_repo — repo facts → TargetRepoProfile (onboarding verdict + findings)
│   └── messages.py        # pure: PR title + body renderer (deterministic, secret-free)
└── activities/
    └── merge_activities.py  # prepare / open / enqueue / poll / disable / sync — the landing + recovery surface; validate_target_repo — onboarding
    └── doctor_activities.py  # (reserved) future scheduled-sweep surface; currently empty — all doctor logic is in CLI and store
```

### Component 4 — doctor (`specs/015-factory-doctor/`) — `ergane doctor` / `ergane findings`

Read-only diagnostic ledger plus a mechanical bridge from accepted findings to the
intent layer. Layout:

```text
factory/
├── doctor/
│   ├── store.py           # SQLite ledger: finding identity, recurrence, promotion, resolution
│   ├── scaffold.py        # pure: findings + roadmap grammar → draft spec directory
│   └── cli.py             # handlers for `ergane doctor` and `ergane findings report|list|resolve|promote`
```

The doctor never mutates the factory or target system. Probes detect and report;
promotion scaffolds a `state: draft` spec directory under a temp path, verifies it
through the same `derive_workgraph` the factory uses, and only renames into place on a
clean compile. A top-of-command sweep resolves promoted findings whose spec frontmatter
attests `state: landed`; observed-landed facts inside `RoadmapWorkflow` state are out of
bounds for a cheap offline sweep (D-035). A credential sweep (`sk-…` pattern) runs over
findings, event history, probe snapshots, scaffolds, and all command output.

The landing lifecycle, in the plan's order — salvage first, then push, then open, then
enqueue, then poll-until-terminal:

1. **Salvage** — on ladder PASS the work is already committed to the node branch (§5.3);
   nothing extra is written here.
2. **`push_branch`** (`worktree.py`) — plain, fast-forward `git push origin
   factory/<epic>/<node>`; **refuses a branch named the target's default branch** (FR-001's
   structural guard — a node never pushes over the trunk). The push precedes the PR because
   the queue operates against the remote, and it is what makes the PR's head exist there.
3. **`prepare_landing_pr`** — renders the PR body to a scratch file via the pure
   `messages.render_pr_body` (below). The renderer's secret inputs are read from the worker
   host environment *inside the activity*, so they never cross a workflow boundary (D-014).
4. **`open_landing_pr`** — idempotent: the factory's own open PR for the branch is reused,
   never duplicated (the queue holds one PR per head). GitHub finds a PR by its branch's name
   alone, and on a repository anyone can fork that includes a stranger's PR from a branch of
   the same name, so one whose head is in another repository, or that is offered to another
   base, is passed over. A re-offer that finds none asks what became of the PR it rode before.
   If somebody closed it, the node ends KILLED and no second PR is opened; if it merged, the
   node ends MERGED. If it is still open, the repository now lands on another branch: its merge
   request is withdrawn and a new PR is opened. Never `--draft` — a draft does not enter the
   queue. The body is passed via `--body-file` so its quoting needs no shell care.
5. **`enqueue_landing`** — the factory's **only** merge invocation: `gh pr merge <n> --auto
   --match-head-commit <sha>`, where the commit is the one step 2 pushed. A refused enqueue
   (queue disabled mid-flight, the spec edge case) is returned as rejection data, never raised.
   The request is made again on each poll, and a page asks the operator once the outage window
   has passed. A PR that holds any other commit is refused the same way, and the reason names
   both commits. GitHub can take a moment to register a push, so a refused request is made
   again after two and then five seconds. A PR that GitHub already means to merge counts as
   asked for, whatever it holds: only somebody with write access can have asked.
6. **`poll_landing`** — one `gh pr view --json …`, plus a GraphQL read when the arm is gone or
   a check has failed (below), → `PrSnapshot`, fed to the classifier. The
   poll loop runs as a workflow background task (`asyncio.ensure_future`), so two sibling
   nodes can both be enqueued and the queue, not the factory, orders them (US1-S4).

**Rejection recovery** (US2 — FR-005/006/007/008, spec `specs/003-merge-queue/`). A landing
rejected with a recovery-eligible outcome (`CHECKS_FAILED` or `CONFLICT`) parks the node
(`landing.state == REJECTED`, never terminal) and the main loop's scheduler picks it back up
for a recovery cycle, **outranking** a fresh PENDING node — stranded verified work is the
more expensive kind of idle. One cycle:

1. **`sync_landing_branch`** (`merge_activities.py` → `worktree.sync_with_target`) — fetch
   `origin/<default>` and merge it *into* the node branch in the existing worktree: a merge,
   never a rebase, so the re-push stays fast-forward and the commit the queue was deciding
   on stays reachable (FR-008). Clean → the merged-in target head becomes the new `base_ref`
   for re-verification (D-027 extended); a conflict reports the conflicted file list.
2. **Route on the sync** — a clean `CHECKS_FAILED` re-enters the inner loop as the node's own
   persona; a `CONFLICT` (or a sync that conflicts) hands the cycle to the `debugger`
   persona with the conflicted files in the prompt (FR-006). The recovery attempt is an
   ordinary bracketed attempt (fresh key, persona in the alias, D-026) with the queue
   rejection quoted into a landing-evidence prompt section. For `CHECKS_FAILED`,
   `fetch_check_failure` adds each failing check's name, link and log tail, and those of
   every other failed job in the same run, because a required check is often a job that only
   sums up the others. When the queue's own build failed under a green head, no check is
   named, and the evidence is that build's failed jobs. The queue's removal event names the
   build, so an earlier rejection's log is never quoted for this one. GitHub publishes a log
   some time after the job ends, and `gh` will not print it before the whole run has ended,
   so a missing one is asked for again for up to 45 seconds, and the prompt says so if it
   never comes.
3. **Re-enqueue on PASS** — salvage, re-render the body, re-push, and re-enqueue the *same*
   PR (`open_landing_pr` reuses it, with the exceptions above), starting a fresh poll;
   `recovery_cycles += 1`.
4. **Exhaustion** — a cycle that fails again, `recovery_cycles >= max_recovery_cycles`, a
   refused sync, or a refused re-enqueue → a landing escalation (§9) with the queue history
   rendered (FR-007). The offer is `[KILL | PAUSE_EPIC | KILL_EPIC]`, with `RETRY` in front
   of them only while it can be honoured — `recovery_cycles < max_recovery_cycles`, or the
   futile-re-enqueue page, whose `RETRY` spends no cycle (079-US1), or a spent landing whose
   worktree still holds the verified tree a red check rejected (D-129). On the first, `RETRY`
   grants exactly one more cycle. On the last, it merges in the target head and offers the
   same tree again under the verdict it already earned, on a new commit so the checks run
   again: no key, no agent, at most twice per node, and a press that could not fetch the
   target head is not counted. 1h silence or `KILL` ends the
   node KILLED with the branch preserved; a `PAUSE_EPIC` parks the node and pauses the
   epic. A resolution the page did not offer is refused by name and recorded rather than
   applied as a kill (079-US1 FR-004).

A recovery that never ran is not one that failed. When the agent process died before its first
token, could not be launched, was refused at builder readiness, or no gate could be started,
or the sync could not fetch the target head and so never touched the worktree, the cycle is
given back and a page says what stopped it. `RETRY` there starts the recovery
again, nothing retries by itself, and silence (or a page nobody received) pauses the epic
instead of ending the node, as the ladder does for the same causes (095-US2, 142-US2). A tree
that passes with no agent has still passed.

A recovery whose judge could not score it has not failed either. It waits on the judge's
hold (§6), inside the cycle it was charged for: a re-score that passes sends the same pull
request back to the queue, an ending answer ends the landing with no second page, and a
merge meanwhile ends the hold, delivered page or not; while the epic is paused, a
merge is seen at the resume (D-138).

A recovery can also stop part way, when one of its steps fails past its retries: the sync, the
attempt's key, the check log, the salvage before the push. An agent may have run by then, so
its cycle stays spent. While a cycle is left, the next recovery starts by itself. With none
left, the page names the failure, `RETRY` runs the recovery once more, and silence pauses the
epic here too. A landing whose pull request was opened but never confirmed as queued has no
recovery to start. Its pull request is read once more, and the node ends MERGED if that shows a
merge and KILLED if not.

Once a landing is confirmed merged, the node's worktree is removed and its branch is renamed
to `archive/factory/<epic>/<node>/<sha12>`, here and on `origin`, so no landed story leaves a
`factory/...` branch behind. `origin` gets the commit it already had. Files the tree still
held after that commit are committed to the local archive only, because nobody reviewed them.
A remote that cannot be reached is logged and the node still ends MERGED. `origin` then keeps
the live branch until `ergane build reset` clears it, and a reset puts every archive branch
of the node on `origin`, those files included.

A landing that ends KILLED is cleaned up in the same way, with its leftovers archived on
`origin` too. Git can refuse to commit what the tree still holds: a stale `index.lock`, an
unreadable file, a full disk. Nothing is deleted then. The node still ends KILLED, its
directory and branch stay, and `ergane build status` gives the reason after `housekeeping:`.

A PR closed manually without merging is an operator kill: the node ends KILLED, the branch is
preserved, and the notifier sends the **manual-intervention notice** (notify-only, no
buttons) rather than an escalation — a fact to be told, not a decision to be asked.

**Outcome classification** (`classify.py`, pure — the reconciliation answer to FR-004 and
every spec edge case; polling only, no webhooks, matching the D-011 no-public-endpoint
posture). `(PrSnapshot, Landing, LandingConfig, now)` in, `QueueOutcome | None` out:

| observation | outcome |
|---|---|
| `merged_at` set | `MERGED` — however it merged; a human merging manually is reconciled, not fought |
| `state == CLOSED`, not merged | `DEQUEUED_BY_HUMAN` — treated as operator kill; escalation notes the manual intervention |
| OPEN, `merge_state_status == DIRTY` (unmergeable) | `CONFLICT` |
| OPEN, a required check red, not known to be in the merge queue | `CHECKS_FAILED` |
| OPEN, a required check red, in the merge queue | pending: the merge group's checks decide (D-128) |
| OPEN, GitHub says the PR is not in the queue and not armed | read from the newest removal event: `failed_checks` is `CHECKS_FAILED`, a manual removal is `DEQUEUED_BY_HUMAN`, anything else asks for one re-enqueue and then a page |
| OPEN otherwise, armed or queued | pending (`None`): keep polling |
| pending beyond `stall_after_s` with no state change | `STALLED` → escalation, never a silent stall (SC-002) |

**A stall is asked about, not ended.** The first time a landing stalls while armed, `CLEAN` and
not queued, the ride withdraws the merge request and makes it again, once; if GitHub queued it
in the meantime, it is left in the queue. Any other stall, or a second one, pages with `RETRY`
and the ending choices. `RETRY` restarts the window on the same pull request and spends no
recovery cycle; an ending answer, or the hour of silence, records `STALLED` in the landing's
history and tears down. `RETRY` does not hide what the queue did while the page was open: the
next poll reads a removal from that time as it would any other. A pull request that was closed
and reopened before the press has its merge request made again.

When the pull request is not ready and not queued, the page also names any run on its head that
failed without starting a job. GitHub reports checks per job, so a workflow file it could not
start leaves no check for the poll to see. It files that run under `push`, even on a branch the
workflow's push trigger leaves out, and names it by the file's path.

Reconciliation is **polling-only by design**: no webhook, no event subscription. Each poll
is a pure function of what GitHub reports *now*, so a late landing is reconciled as `MERGED`
rather than re-read as closed or dequeued, and the classification is replay-identical under
Temporal (SC-001). A landing's whole queue history (`outcomes`) travels as workflow state on
its `Landing` — there is no separate landing store (D-028).

**PR body** (`messages.py`, pure): title `<epic>/<node>: <story title>`; body = spec
reference (feature + requirement keys), branch, attempt count, per-gate results of the
passing attempt, judge outcome or `judge_unavailable`, changed files the story's plan did not
declare, and the landing's provenance line. No credential, proxy URL, or transcript path may
appear (public repo — §10): the renderer takes the secrets as inputs to prove it drops them.

**Landing knobs** — `LandingConfig` (an `EpicInput` field): `merge_method` (default
`squash`, the operator's stated intent and never sent: a branch with a merge queue owns its
method, and `gh` refuses the flag), `poll_interval_s` (default 60), `stall_after_s` (default
7200 — SC-002's bound), `forge_unavailable_after_s` (default 1800), `max_recovery_cycles`
(default 1, FR-006 — exercised by US2) and `max_free_rebases` (default 3). Each comes from
the default, then the target manifest's `landing:` block, then a flag typed on `build start`
or `roadmap start`. The manifest is read at every dispatch, so a scheduled roadmap's epics
get its dials too; an epic keeps the ones it was dispatched with, and `ergane build status`
marks each `set` or `default`.

**Structural guards** — the merge surface never removes a branch (FR-008: the branch is the
queue's to land, and the `--delete-branch` string must never appear in its command surface),
and `gh pr merge` has exactly two forms: `--auto` (enqueue) and `--disable-auto`
(disarm) — never a direct merge (FR-002). Both are asserted against the module source
by tests.

**Withdrawing an ended landing.** Once armed, a pull request is merged by GitHub on its own,
so every ending the factory decides (a landing page answered `KILL`, `PAUSE_EPIC` or
`KILL_EPIC`, its hour of silence, a refused re-push, a required check that never ran, an epic
kill) withdraws the pull request first, before salvage pushes the branch or teardown removes
it. An armed request is disarmed; a queued one is taken out with GitHub's
`dequeuePullRequest` mutation, because `--disable-auto` exits 0 on a queued pull request and
leaves it queued. A withdrawal that fails does not stop the ending: the node's housekeeping
report says the pull request may still merge. An epic kill stops every ride first and then
withdraws the open landings one at a time, including one whose ride was stopped in the middle
of a call. One ending withdraws nothing: a poll that breaks (078-US3) ends its node KILLED and
leaves the pull request as it stands.

**A merge nobody was watching.** A ride stops when its pull request is rejected, but GitHub can
still merge it: someone merges it by hand, or the red check was not a required one. So the pull
request is read again before a recovery starts, after a recovery's attempt, before an answer
ends the landing, and every minute (or every `poll_interval_s`, if longer) while a landing page
is open. Only a merge counts; a closed or red pull request, or a read that fails, leaves things
as they were, and a closed one ends the story when it is next offered. A merge closes the page
and ends the node `MERGED`, whatever was pressed, and `KILL_EPIC` or `PAUSE_EPIC` still applies
to the epic. Recovery work newer than the merged tree is committed to the node's branch first,
and the housekeeping report names it.

The interpreter's landing phase and the poll/classify loop are exercised end-to-end under
time skipping (US1's interpreter tests); the four activities are proven against a `FakeGh`
and a scratch repo, and a `@pytest.mark.live_merge` smoke drives one real branch of the D-010
sample repo through the real queue behind `FACTORY_SAMPLE_REPO`.

**Onboarding** (US3 — FR-010, SC-005). Nothing dispatches against a repo whose queue,
protection, or required-check configuration does not match `ergane.yaml` — that is validated
live at every epic start. `validate_target_repo` (an activity) gathers the repo's facts
through `GhClient` — `gh repo view` (visibility, default branch), the merge-queue rule on the
landing branch the manifest declares (`gh api repos/…/rules/branches/…`), falling back to
classic branch protection when the rule returns no required checks, and the clone's committed
`ergane.yaml` via the 002 loader — and feeds them to the pure `evaluate_repo`
(`factory/mergequeue/onboard.py`), which renders a `TargetRepoProfile` of named findings.
A finding fails the epic with a `GRAPH_INVALID` non-retryable error carrying the findings,
so an operator preflight (`ergane repo onboard <clone>`) and the workflow itself agree on
what is wrong and what to change: a private repo, a missing merge queue, a declared gate
with no matching required check, or a required check no gate declares. Deterministic only —
an LLM judge never enters CI (FR-003). The landing branch need not be the repository's default
branch: builds land on it, so it is the one judged (D-051), and a repository may promote from
it to another. A manifest that names none declares `main`.

A forge that did not answer (a 5xx, a broken connection, a call that ran out of time) has
said nothing about the repository, so the activity reads again, up to three more times
inside its first minute, before it returns a failing profile. That finding then says that
nothing was judged. A forge that answered with a refusal is believed the first time, and
the terminal doors read once.

### 7.1 What keeps concurrent nodes from conflicting

`max_concurrent_nodes > 1` (007) puts several agents on the tree at once. Four
layers hold, and they are worth stating together because no single one of them is
sufficient:

1. **Filesystem isolation.** One real git worktree per node at
   `.ergane/worktrees/<epic>/<node>` on branch `factory/<epic>/<node>`, each with
   its own `HOME`, virtual key, and gate run. The per-node `HOME` lives under
   `.ergane/homes/<epic>/<node>` and is written by the adapter from factory
   constants; it is not the operator's `HOME` inherited from the worker.
   Concurrent agents never share a working directory, so none can observe another's
   half-written file. They do share the target clone's git objects, refs and logs, a
   risk D-140 accepts until each builder has a clone of its own.
2. **Base pinning.** Each node pins the **fetched** head of `origin/<default>` at
   first dispatch, records it in `<node>.json` beside the worktree, and reuses it
   across attempts (FR-013). `capture_base_ref` fetches before reading precisely
   because the clone's own HEAD is stale exactly when a sibling has just landed —
   an unfetched pin makes a concurrent node's diff revert its sibling's merge.
3. **Merge-edges for the predictable conflicts.** `depends_on_merged` makes a
   story wait for its predecessor to *land*, so its pin contains that code. Plain
   `depends_on` is ordering only and carries no content guarantee.
4. **The merge queue for the unpredictable ones.** `.github/workflows/test.yml`
   triggers on `merge_group:` as well as `pull_request:`, so GitHub builds the
   speculative merge of the queued PRs onto the branch tip and runs the suite
   against that combined tree; the `ergane-queue` ruleset groups `ALLGREEN` and
   builds up to five entries. Two stories that touch different files and each pass
   alone but break together are therefore caught **before either merges**, and the
   offender is ejected rather than landed. The trunk cannot go red from concurrent
   landings. The corollary matters when reading evidence: a PR-level green check
   was computed against a possibly-stale base and proves little on its own — the
   merge-group build is the real gate.

**What `gh pr view` cannot say, and where the poll reads it instead.** GitHub
reports a queued PR as `autoMergeRequest: null`, open, and clean for its entire
ride, and it keeps a merge group's failed check on the `gh-readonly-queue/…` ref
rather than on the PR's head, so an ejected PR looks like one still riding. The
`baseRefOid` it reports is the base the PR was opened on: GitHub refreshes it
only when the PR's own head moves, so a sibling landing during the wait does not
change it. `GhClient.poll_pr` therefore makes a second, GraphQL read of the PR
when either fact is needed, which is when the PR is open and either has lost its
auto-merge request or has a failed check. That read answers three questions:

- **Is it still in the queue?** An explicit no, with the latest removal event
  since the enqueue, is an ejection, and the event's reason routes it (258). An
  explicit yes leaves the PR to the merge group's checks, even when a check on its
  own head is red (D-128). A queue that was not asked, or did not answer, is never
  read as an ejection.
- **Why was it removed?** `failed_checks` is `CHECKS_FAILED`, `manual` is
  `DEQUEUED_BY_HUMAN`, and any other reason is quoted to the operator verbatim.
- **Where is the base branch now?** `baseRef.target.oid` is its head. A
  `CHECKS_FAILED` on a branch that has moved since the node was built is
  `BASE_MOVED` and takes the free rebase (069); on one that has not, the node is
  charged. A genuine defect that coincides with a sibling landing is therefore
  answered in three steps. It gets the free rebase first. If its checks then fail
  on a base that has not moved, D-086 archives the branch and reruns the whole
  node from its first rung, once, and that rerun is not shown the CI log. Only a
  later rejection is a charged recovery with the log in its prompt.
  `max_free_rebases` bounds the free rebases and the rerun together.

A read that fails is a failed poll, not an answer: it opens the
forge-unavailable window and charges nobody.

## 8. Agents: the adapter seam

Per D-018 and Bernstein's `CLIAdapter`: the adapter's only job is **launch, monitor,
terminate, classify termination**. Inputs: prompt, worktree path, env (proxy URL + virtual
key + model), session id. Output: exit classification + log path. Everything semantic is
read elsewhere — the **diff from the worktree**, **usage from the ledger**. That keeps
Claude Code swappable for pi.dev/OpenCode by writing a new adapter, nothing else.

The child environment is constructed, not filtered (US3 / D-040): `ANTHROPIC_BASE_URL`,
`ANTHROPIC_AUTH_TOKEN`, the factory-owned per-node `HOME`, and a small passthrough of
non-credential names (`PATH`, `LANG`, `TERM`). `HOME` is intentionally absent from the
passthrough tuple: it is built from `AttemptContext.home_path` pointing at
`.ergane/homes/<epic>/<node>`, so the agent loads its session state from a directory the
factory owns rather than from the operator's home. The home is seeded only with git
identity from the factory's salvage constants; the CLI writes its own `.claude.json`,
`plugins/`, `projects/`, `sessions/` and `backups/` from fresh defaults.

The environment decides what an agent *loads*. What it can *reach* is the sandbox's
job, chosen by `runtime:` in the target's manifest. Under `bwrap` the agent and its
gates write only to the worktree, the node's own home, the target's git stores and the
declared caches. The runtime root and the target clone are bound read-only, and every
node home inside them except the agent's own is covered by an empty mount, because a
home can hold a copied login. Where the worktree is inside the target clone, the
clone's own `CLAUDE.md`, `AGENTS.md`, `GEMINI.md` and `.claude/` are hidden from the
agent too, so it loads the committed copies in its worktree and not the operator's
live ones. One of those files that is replaced on the host while an attempt runs is
visible to that attempt from then on. bwrap reads its options from memory, so the
attempt's key is on no command line. The host runtime has no such boundary: an agent
there can read anything the worker user can.

Both sandboxes share the host's network, because an agent needs its model and a gate
its packages. Temporal asks no caller for a login, so its two ports, 7233 and 8233, are
the exception: `factory/sandbox_ports.py` has the kernel refuse a TCP connection to
either one, at any address, before it starts bwrap. That stops Temporal's clients and
not a process that sets out to get round it (D-136). It needs Linux 6.7 or later with
Landlock. On a kernel without it, sandboxes start with the ports open, and the worker's
log and `ergane install --verify` say so.

## 9. Escalation: Telegram notifier

No public webhook — the notifier ships (with component 2) as a **pair**: an activity that
sends, and a separate long-polling process that brings the answer back as a signal.

```text
factory/
├── notify/
│   ├── messages.py            # pure: escalation text + inline keyboard + callback_data
│   └── service.py             # runnable bridge: long-poll → store → Temporal signal
└── activities/
    └── notify_activities.py   # send_escalation / expire_escalation
```

- **Send activity** — `send_escalation` inserts the escalation row *before* it sends, so a
  crash in between leaves an expirable row rather than an untracked message, and reports
  delivery as data: a missing `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` or a failed send
  yields `delivered=false`, and the workflow applies the fail-safe kill immediately instead
  of waiting out the hour. `expire_escalation` makes the timeout transition and reports
  whichever terminal state the store actually holds. The bot token is read from the worker
  environment inside the activity only — never in inputs, results, rows, or logs (001's
  master-key discipline, extended per D-022).
- **Callback bridge** — `python -m factory.notify.service`, one long-polling process per
  deployment (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TEMPORAL_ADDRESS`,
  `TEMPORAL_NAMESPACE`, `ERGANE_VERIFICATION_DB_PATH`, which must name the store the
  worker writes), stateless
  across restarts because every fact it needs is in the escalation row. A press is parsed (`callback_data` = `esc:<12-hex>:<choice>`,
  within Telegram's 64-byte limit), looked up, validated against the choices that row
  actually offered, **signalled** to the waiting workflow as
  `escalation_resolved(escalation_id, choice)`, and only then resolved in the store and
  answered. Signal-before-resolve is deliberate: a row marked resolved on a signal that
  never landed strands the workflow for the full hour, whereas a pending row can simply be
  pressed again. Presses that lose the race with expiry, or arrive on an unknown or
  already-resolved id, are answered with a notice and change nothing.
  Once a minute the bridge also takes the buttons off pages that ended without a
  press: a settled row's page is edited to say how it settled, and an unanswered one's
  only when Temporal says its workflow is over. A bridge in the wrong namespace is told
  that every workflow is unknown, so that answer closes a page only ten minutes after its
  deadline; until then the bridge logs a warning and leaves the page alone. A refused edit
  is tried three times per bridge process, an unreachable Telegram until it answers.
- **Messages** — pure rendering: the full failure history across attempts plus one inline
  button per offered choice (`RETRY` / `KILL` / `PAUSE_EPIC`).

Escalations expire after 1h and **default to kill** — but only after salvage (principle VI),
which the node-lifecycle owner performs. Used by: verify-fail-after-retries (§6), landing
escalations on recovery exhaustion / refused sync or re-enqueue (§7, US2), and the
manual-intervention notice when an operator closes a landing PR without merging — all rendered
through `notify.messages`. The landing escalation is the *escalation* form (`RETRY`/`KILL`/
`PAUSE_EPIC` inline buttons); the manual-intervention notice is the *notice* form
(no buttons — a fact to be told, not a decision to be asked).

### The operator-question channel (008)

Escalations are **button presses**: a small fixed enum (`RETRY`/`KILL`/`PAUSE_EPIC`) that
cannot carry free text. When an agent's final message ends in a `## OPERATOR QUESTION`
marker, it is asking something a button cannot answer, so a **sibling channel** carries
the question out and the free-text reply back (spec 008, US1+US2). The two share the
bridge and the store's discipline (row-before-send, signal-before-resolve, expire as the
backstop) but never touch the `escalations` table: a free-text answer has nowhere to live
in a CHECK-pinned enum, so a sibling `questions` table holds it.

- **The question path (US1).** The agent's `## OPERATOR QUESTION` marker is detected from
  the attempt's final message — the one agent-authored signal permitted to reach node
  state (D-018/FR-012 amendment, FR-010), and the only thing it can do is **park** the
  node `WAITING_OPERATOR` and page the operator: it never produces, influences, or
  substitutes for a verdict. `send_question` inserts the `questions` row *before* the
  Telegram message goes (R11), the node task parks on
  `wait_condition(question_id in answers, timeout=8h)`, and the scheduler pauses new
  dispatch while one of its nodes is parked. An answered question costs **no ladder
  slot**: the QUESTION attempt `continue`s before appending to `record.history`, so
  `_attempts_spent` naturally excludes it — the next attempt is the same attempt number,
  now carrying the answer. A retry is pointed here when the judge's feedback reports a
  criterion no diff can satisfy: the prompt quotes the judge and says to ask instead of
  building again, if the builder agrees.
- **The answer path (US2).** The `CallbackBridge.handle_reply` turn threads a free-text
  reply back to the question by the Telegram `reply_to_message_id` (FR-008) — routing by
  id, never by recency — and signals `question_answered(question_id, answer_text)` to the
  waiting workflow, verbatim, *before* the guarded `resolve_question` UPDATE settles the
  race against the question's own 8h expiry (FR-004). The workflow un-parks, builds the
  next attempt's prompt with a dedicated `## Operator answer` section distinct from the
  `## Prior attempt evidence` the marker rode in on, and re-dispatches — same attempt
  number, full ceiling intact.
- **The ferry (US3, D-134).** An agent can also ask while it keeps working: it writes the
  question into the one directory of its archive that the sandbox shows, the adapter's
  monitor loop sends it and writes the answer beside it. The row names the epic, no
  workflow waits on it, and only that agent reads it. If the attempt ends on the marker
  with the same question, the question's workflow adopts the row and nobody is paged
  twice. Another question under the marker is sent as its own, and the ferried one is
  closed. Any other ending closes it too: the attempt itself does that, a new execution
  of the attempt for one whose worker died, and teardown for whatever is left.
- **Expiry as FAIL (FR-004).** A question nobody answers does not park the node forever:
  the 8h `wait_condition` timeout fires, `expire_question` makes the store transition,
  and the workflow appends a FAIL `AttemptRecord` to `record.history` so the expired
  question **does** consume a slot — the unanswered question is reclassified as a burned
  FAIL, and the ladder decides what follows it as it does for any failed attempt: another
  attempt, the promotion or debugger rung, or an escalation once those are spent, whose
  page quotes the questions nobody answered. The next attempt's prompt quotes the question
  too, under a closing `## A question nobody answered`, and says to go on without asking it
  again, whatever the evidence above it advises.
  The node un-parks and the epic resumes without operator action (SC-003).
- **Credentials.** The operator-answer section reproduces the agent's question and the
  operator's reply verbatim, so SC-004 extends the credential sweep to the answer-bearing
  prompt and to the stored `questions` row: no system key value (master key, bot token,
  virtual key) reaches a question message, an answer, or a stored record. The bot token is
  read from the worker environment inside the send activity only — never in inputs,
  results, rows, or logs (001/D-022 discipline, extended to the question channel).

## 9.1 Offline epic observability

A terminal epic exports the evidence already owned by workflow state, the verification
store, the usage ledger and the attestation journal into one versioned directory under
the runtime root. The lifecycle event stream supplies the phase timestamps those stores
do not own. The export is a projection, never a second authority: GitHub remains the
landing source of truth and the existing stores remain the sources for verification and
usage. A dashboard discovers `latest.json` and reads the bundle directly; it does not
parse worker logs. See `docs/observability-bundle.md` for the file contract.

The finalizer is an activity and is deliberately best-effort. Its error is visible in
`EpicStatus`, but no telemetry result participates in a verdict or unlocks a graph edge.
The workflow patch marker keeps histories recorded before the finalizer replayable.

## 10. Security notes

- Master key: worker-host env only; activities redact it from errors; never in Temporal
  payloads (D-014).
- Per-node virtual keys are least-privilege: model-constrained, TTL'd
  (`duration`) as a backstop against teardown failures, deleted on teardown.
- Agents run in sandboxed containers with one isolated worktree; write scope is a persona
  attribute.
- Target repos are public (D-007/D-010) — nothing secret may be committed to them, and the
  factory repo's own config must not leak proxy URLs/keys into target-repo commits.

## 11. Research this design leans on

- **LiteLLM**: `/key/generate|info|update|delete`, breach = HTTP 400 `ExceededTokenBudget`
  (hard block), `soft_budget` alerts-only, cost computed only for priced models — synthetic
  pricing required for vLLM/Ollama. (docs.litellm.ai: virtual_keys, users, cost_tracking,
  custom_pricing)
- **OpenSpec** (historical): parser grammar and Zod schemas from `Fission-AI/OpenSpec`
  source (`change-parser.ts`, `markdown-parser.ts`, `base.schema.ts`). Superseded as
  the input grammar by Spec Kit (D-023); the fence-masked header-scan technique
  carries over.
- **Bernstein** (`chernistry/bernstein`): narrow adapter with process-only outputs;
  two-tier verify (deterministic signals + bounded opt-in judge, cap 2, verbatim
  feedback); anti-rubber-stamp diff attribution; worktree-per-task with graveyard refs;
  plan-then-apply merges; LLM out of the coordination loop.
