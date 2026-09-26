# Ergane — Agentic Software Factory

Ergane compiles reviewed Spec Kit specifications into work graphs, runs coding
agents in separate worktrees, verifies their output, and requests landing through
a forge. Temporal preserves execution state across waits and worker failures.

This description is checked against buildout revision `91213ff31f055e04372cbd5d7c43786312b3637a`
(26 September 2026). It describes source behavior, not the revision loaded by a
particular worker or the support promise of a published package. The
[release notes](releases/README.md) define release support; in particular,
[0.6.0](releases/0.6.0.md) excludes Docker/container operation. The
[constitution](../.specify/memory/constitution.md) is normative;
[decisions](decisions.md) preserve rationale and history. This page is descriptive.

Numbered sections retain the earlier architecture's reference points.
Bootstrap build order belongs to D-017/D-024; it is not the current component inventory.
Start with the [documentation index](README.md) for task-oriented reading paths.

## 1. System overview

```mermaid
flowchart TB
    S["Spec trio and declared configuration"] --> G["Derived WorkGraph"]
    R["RoadmapWorkflow"] --> E["EpicWorkflow"]
    G --> E
    E --> A["Agent activity and isolated worktree"]
    A --> V["Gates, output check and configured judge"]
    V --> L["Forge proposal and merge queue"]
    V --> H["Bounded repair ladder"]
    H --> A
    E <--> Q["QuestionWorkflow / EscalationWorkflow"]
    Q <--> N["Messenger adapter and operator reply"]
    A --> D["Usage, verification and attestation records"]
    V --> D
    E --> B["Terminal observability bundle"]
    D --> B
```

Specs declare intended work. Temporal owns orchestration state. Git and the
forge establish code and landing facts. Local evidence stores retain measurements
and attribution. A report joins these sources; it cannot replace them or turn
missing evidence into a successful result.

A node normally moves through `PENDING`, `KEY_ISSUED`, `RUNNING`, `VERIFYING`,
and a verification outcome. `KEY_ISSUED` is a compatibility state name: a
subscription route does not mint a gateway key. Passing can begin a separate
landing lifecycle (`PR_OPEN`, `ENQUEUED`, `MERGED`), unless the run is frozen at
`halt_after_pass`. Failure can enter repair, human interaction or termination.
`COMPLETED` on an epic means its execution ended, not that every node merged.

External completion requires an explicit operator command, exhausted ladder
and provenance. It still runs verification and normal landing policy, and
records an idempotent count. See [build](cli/build.md) and D-045,
“The sanctioned exception to no human-written production code.”

## 2. Intent layer: Spec Kit feature specs (D-023)

The authored unit is `spec.md`, `plan.md`, and `tasks.md` in a numbered spec
directory. The spec contains stories, acceptance scenarios, functional
requirements and a `## Work Graph` declaration. The plan provides mechanism and
hazards; tasks identify each story's actual work. `workgraph.json` is derived
data, not another authored source of requirements.

[criteria.py](../factory/verify/criteria.py), `parse_spec`, masks code fences
and recognizes this grammar:

| Form | Meaning |
| --- | --- |
| `### User Story <n> - <title> (Priority: P<m>)` | Story identity `US<n>`, title and priority |
| `**Acceptance Scenarios**:` | Start of a story's numbered scenarios |
| `1. **Given** … **When** … **Then** …` | Scenario identity and ordered, verbatim steps |
| `- **FR-###**: … MUST …` or `… SHALL …` | Functional requirement under its declared heading |

Duplicate identities, missing scenarios, malformed steps and absent referenced
requirements are named refusals. The larger validator also checks the trio,
citations, graph, task ownership and refinement record. Skipped layers remain
visible; successful validation is not semantic approval or dispatch authority.
See [spec authoring](spec-authoring.md).

## 3. Orchestration: the WorkGraph interpreter (spec: `specs/005-workgraph-interpreter/`)

[worker.py](../factory/worker.py), `WORKFLOWS`, registers four workflow types on
the `workgraph` task queue:

| Workflow | Responsibility |
| --- | --- |
| `RoadmapWorkflow` | Reconcile readiness, derive remaining work, account for open epics and start children within capacity |
| `EpicWorkflow` | Interpret one graph through execution, verification, human interaction and landing |
| `EscalationWorkflow` | Own one offered decision, its answer and expiry |
| `QuestionWorkflow` | Own one free-text question, its answer and expiry |

Workflow code makes deterministic decisions over recorded inputs and results.
Activities perform Git, process, filesystem, gateway, notification and store I/O.
Signals carry control and replies; queries expose state without advancing work.
The Temporal endpoint and namespace are configured deployment values.

One known exception is `EpicWorkflow._read_registry`: it reads the persona file
directly in workflow code at epic resolution. The resulting in-memory snapshot
serves subsequent attempts, but replay can re-read that external file. This is a
documented determinism defect; worker-version pinning alone does not freeze it.

`max_concurrent_epics` bounds simultaneous roadmap children;
`max_concurrent_nodes` bounds active nodes within each child. Graph dependencies,
credential admission and host resources can reduce actual parallelism. The
roadmap reconciles namespace-visible open epics and continues as new to bound
its own history. Closing it does not automatically kill an existing child:
epic children use parent-close policy `ABANDON`.

Epic pause stops new dispatch while accepted work follows its lifecycle. Kill
requests cancellation and cleanup. Worktree salvage, process termination,
credential release and evidence capture remain activity/adapter responsibilities.
Activity redelivery and semantic repair have separate identities and bounds.

The storage topology is a controlled worker host with local worktrees and
SQLite stores. Concurrent epics are implemented. Adding another host on the
same task queue does not distribute these files or make credential ownership
multi-host. See [data and evidence](data-and-evidence.md).

### 3.1 The graph is compiled from the spec (D-025)

```yaml
US1:
  depends_on: []
  implements: [FR-001]
US2:
  depends_on_merged: [US1]
  implements: [FR-002]
```

[derive.py](../factory/workgraph/derive.py) resolves declarations against parsed
stories and requirements. A pass-edge waits for successful verification; a
merge-edge waits for landing before creating the dependent's worktree. Only the
latter guarantees the predecessor's code in the dependent's base. Invalid
identities, cycles and configuration refuse derivation.

Task slices inform contention analysis. Shared file writes can infer a merge-edge
between otherwise independent stories; declared ordering and `concurrent_with`
waivers are considered. Inferred edges retain provenance and appear in validation.
This intra-spec analysis does not establish shared-file ownership across epics.

[delta.py](../factory/workgraph/delta.py), `derive_delta`, subtracts unchanged
landed stories and detects amended content using fingerprints and provenance.
The epic uses its frozen graph. Editing a spec or local JSON graph does not
change a graph already dispatched by the roadmap.

### 3.2 Operator surface: `ergane spec` and `ergane build`

[Spec](cli/spec.md) covers validation, derivation and landing readback.
[Build](cli/build.md) covers dispatch, observation, controls and recovery;
[roadmap](cli/roadmap.md) covers scheduler operation. For Ergane's own landing
reads select the declared buildout branch: the historical default of `main`
can under-report work between promotions.

Native versioned deployment creates a frozen checkout/environment, registers a
Temporal worker version, makes it current for new work, and retains old versions
while pinned work drains. Epic, question and escalation workflows are pinned
when versioning is engaged; the roadmap uses its declared upgrade behavior.
A registration timeout is not a rollback. See [worker](cli/worker.md) and
[operations](operations.md) before changing services.

Prelaunch readiness records serving-worker identity and checks frozen requirements.
A cached static result does not authorize another launch: mutable owner/admission
conditions are rechecked. [Operator readiness](operator-readiness.md) explains
manifest requirements. Changes to workflow code and payloads also need replay
compatibility and the applicable Temporal patch/version handling.

## 4. Personas (`personas.yaml`)

| Declaration | Selects |
| --- | --- |
| Persona | Role, model, scope, timeout and applicable configuration |
| `agent` | Runner adapter, such as `claude-code` or `codex` |
| `route` | Credential/accounting path, such as `gateway` or `subscription` |
| Target `runtime` | Execution backend: the manifest accepts `bwrap` |

[config.py](../factory/config.py), `Persona` and `effective_route`, preserve
legacy agent spellings while supporting an explicit route. The registry is
snapshotted for subsequent attempts during epic resolution; the workflow-side
read has the replay limitation described above. Editing it does not reroute an
already launched attempt. Gateway keys
constrain allowed model aliases. Declaring a fallback alias is not proof of
automatic runner failover. The `skills` field is reserved compatibility metadata,
not automatic installation into node homes.

The approved account-backed producing-node cell is the exact declared
`bryantharpeorg/paperpelican`, observed organization-owned and private, with
`halt_after_pass: true`. It confers no landing eligibility. D-059 separately
permits an explicitly configured subscription scorer for an observed private
target. That exception grants no builder authority. Constitution XI remains
authoritative; adapter availability is not route authorization. See
[configuration](configuration.md) and [subscription scoring](subscription-judge.md).

## 5. Component 1 — per-node usage tracking (spec: `specs/001-usage-tracking/`)

Usage is attributed to executions and their declared route. Recording it does
not impose spend limits. Gateway detail and runner telemetry have different
evidence contracts; absent counters and account charges remain unknown.

### 5.1 Key lifecycle (attribution middleware around every agent node attempt)

Gateway attempts mint model-constrained, expiring virtual keys inside activities,
then collect usage and revoke keys at teardown. Master credentials stay in worker
configuration rather than workflow payloads. Judge calls have their own attribution.
Question/retry paths close the previous invocation before another begins.
Subscription invocations retain keyless launch identity; they mint no gateway key.

### 5.2 Usage polling (observability only)

Agent activities heartbeat for cancellation and failure detection. Gateway usage
reads are throttled separately and can travel in heartbeat details for live
inspection. This avoids recurring workflow timers/activities solely to observe
spend. No observed spend threshold changes scheduling or verdicts.

### 5.3 Ledger (SQLite)

[usage/ledger.py](../factory/usage/ledger.py) retains counters, cost, termination
and provenance with idempotent updates and compatibility for older rows.
`usage_source`, `usage_status` and `cost_basis` separate measurements from
completeness. Repeated teardown preserves better evidence; CLI reads do not
migrate an old ledger.

Gateway teardown requires usable, stable detail and consistent cost before
confirming completeness. Claude subscription telemetry comes from structured
archived events. Current Codex CLI evidence comes from the attempt's own
`codex-events.jsonl`, with malformed, incomplete and duplicate-terminal cases
classified explicitly. Gateway accounting remains distinct from corroborating
CLI observations. See [usage](cli/usage.md) and [data and evidence](data-and-evidence.md).

### 5.4 Dollars are optional, tokens are not

The historical heading names the attribution goal, not a guarantee of recoverable
counters. Both tokens and dollars can be unknown. Subscription charges are not
allocated to attempts; proxy prices are estimates. Reports show measured subtotals
and coverage separately. Cost must not be divided by a rate to invent missing tokens.

### 5.5 Deferred: budget enforcement (spec `specs/004-budget-enforcement/`)

Enforcement remains a deferred design. Its historical spec is preserved;
enabling it requires a separate decision and implementation.

## 6. Component 2 — verification gating (spec: `specs/002-verification-gating/`)

The committed manifest declares gates and optional verification/ladder composition.
The resolved loop is frozen at dispatch; gate commands are read from the candidate
worktree. Candidate parser failures become evidence rather than importing arbitrary
candidate code into the worker.

Verification combines deterministic gates, an output check and the configured
judge. Gates have declared time/output limits and a constructed environment.
Output checks reject empty producing changes or missing required artifacts.
Criteria are snapshotted so later edits do not move the attempt's goalposts.
Gate artifacts have explicit containment and size checks; see
[attestation packets](attestation-packets.md).

The judge sees ordered criteria, the prepared diff and current gate measurements.
Input and malformed-response re-asks are bounded. Oversized input can be abridged,
with file coverage and omissions exposed; the configurable diff refusal threshold
is distinct from judge input size. A `whole` diff-check label does not prove the
final prompt contained the whole diff, because gate evidence also takes space.
Actual prompt evidence records `truncated_input` and `gates_shown`.

[verify/models.py](../factory/verify/models.py), `compose_result`, owns the
verification outcome. Gates/output failures do not pass. The legacy gateway
path can pass with an explicit unavailable-judge flag; subscription scoring
requires actual judge PASS. Existing gate-contradiction policy can disregard a
matching assertion that a measured passing gate failed, retaining the contradiction
as evidence. These policies matter when interpreting a PASS: it is not always
an affirmative judge decision.

Failures enter the declared semantic ladder, which can select another rung/persona.
Judge re-asks, coding launches, semantic attempts and landing recovery have distinct
counts. Inspect frozen configuration rather than assuming the bootstrap ladder.

### 6.1 Evidence store (SQLite)

The verification store retains criteria, gates, output checks, judge evidence,
base/dispatch identity and loop provenance, plus question/escalation settlement.
Historical fields can be absent. The attestation journal adds invocation and
scoring identity without making an attempt ordinal globally unique.
[Data and evidence](data-and-evidence.md) maps these sources and read paths.

### 6.2 Explicit subscription scoring

D-059 adds tool-free Codex completion behind the existing judge interface. Model,
reasoning effort and timeout are declared and frozen; the target must be observed
private. Saved ChatGPT login is enforced without provider keys or automatic fallback.
The transport checks the runner's supported interface, bounds output/lifetime,
and waits for cancellation cleanup. Launches and evaluations share invocation
identity. Unavailable scoring fails this route. See
[subscription scoring](subscription-judge.md) for exact restrictions.

## 7. Component 3 — merge (LAST)

“LAST” records bootstrap order. The current landing layer uses a
[Forge](../factory/mergequeue/forge.py) contract, with GitHub as the shipped
implementation. Onboarding compares observed repository policy with the declaration.
The GitHub landing predicate requires organization ownership and public visibility.
Account-backed private execution is a separate non-landing cell; its forge mutation
seams refuse before action.

Passing work is salvaged, pushed, offered as a proposal and queued. The forge
owns integration. A green PR head check is not the merge-group check of its
speculative integration. The factory polls and classifies observations:

| Observation, in classification order | Outcome |
| --- | --- |
| Merged timestamp exists | `MERGED` |
| Closed without merging | `DEQUEUED_BY_HUMAN` |
| Conflict reported | `CONFLICT` |
| Required checks failing | `CHECKS_FAILED` |
| Open and past the queue wait bound | `STALLED` |
| Otherwise open | Continue waiting |

Missing auto-merge metadata proves neither dequeue nor kill. Queue membership
and merge-group check visibility remain limitations of the chosen PR poll
surface; some ejections can therefore surface through the stall bound.

Recovery gives verified work priority over fresh pending work. The factory
synchronizes the target into the node branch, supplies rejection evidence and
routes conflicts to a debugger. A bounded clean moved-base synchronization can
reuse the prior verdict under its own policy; charged repair returns through
verification. Re-enqueueing an identical rejected tree requires an offered
operator retry decision. Exhaustion offers only actions the caller can honor.

`LandingConfig` defaults are squash merge, a 60-second poll, a 7,200-second
stall bound, one charged recovery cycle and three free moved-base synchronizations.
Build and roadmap start expose landing dials; the target queue can own the actual
merge method. See [build](cli/build.md) for flags and their effects.

### Component 4 — doctor (`specs/015-factory-doctor/`) — `ergane doctor` / `ergane findings`

The doctor records observations and recurrence in its own ledger. Findings link
failure mechanisms and evidence to proposed repairs; observing one does not
authorize dispatch. See [doctor](cli/doctor.md) and [findings](cli/findings.md).
At this revision, `findings list` uses the writable store path and can reconcile
promoted findings; it is not a strict no-write diagnostic. Historical evidence
and accepted decisions retain their provenance when superseded.

### 7.1 What keeps concurrent nodes from conflicting

Separate worktrees/homes isolate ordinary writes. Base pins identify each node's
starting code. Merge-edges carry predecessor content. Contention analysis orders
predictable shared writes. The forge's merge-group checks test the integrated tree.

These mechanisms reduce conflict; they do not prove software correct. Worktree
isolation alone is not filesystem confinement, and checks only detect what their
tests cover. Multi-epic shared writers still need explicit ownership/order beyond
one spec's DAG.

## 8. Agents: the adapter seam

[adapter.py](../factory/workgraph/adapter.py), `AgentAdapter`, accepts frozen
attempt context and returns process outcome and evidence metadata. Shared attempt
policy owns environments, deadlines, process groups, archiving and question
transport; Claude Code and Codex supply runner details. Diff verification and
usage attribution are owned elsewhere.

Each node has a factory-owned home. Codex receives an explicit seeded
`CODEX_HOME`; current-attempt JSONL and stderr are captured separately. Agent
stdout and structured terminal evidence are not interchangeable. See
[extensions](extensions.md) for interfaces and regression suites.

`HostAgentBackend` runs as the worker user without filesystem confinement.
`BwrapBackend` constructs a Linux namespace/mount boundary with declared
worktree, home and toolchain access. This differs from the native or experimental
container engine hosting the worker. Persona `write_scope` is verification policy,
not an OS permission boundary.

Managed Codex subscription credentials have a durable owner on one declared
host/state root. Admission returns busy as data so the workflow can wait durably.
Fencing and finalization preserve refreshed credentials and withhold release
when termination cannot be established. Copying login files is not independent
credential ownership or a concurrency guarantee.

## 9. Escalation: Telegram notifier

Telegram is the reference messenger; webhook and no-notification adapters also
ship. The messenger delivers rendered messages and translates inbound events;
it cannot grant decisions, expire workflows or settle rows. The webhook adapter
posts outbound and accepts replies through `ergane answer`, without an inbound
HTTP server.

`EscalationWorkflow` owns one decision's deadline and settlement. Delivery failure
is data; the caller applies its fail-safe policy. The bridge checks offered choices
and sender, signals before settling the external record, and rejects stale/invalid
replies. Default expiry is one hour; callers can supply configured bounds. Silence
follows the declared default, including salvage before node kill. A notice has
no answer contract.

### The operator-question channel (008)

Questions request knowledge rather than an offered choice. `QuestionWorkflow`
owns a separate record and default eight-hour window, including adoption of a
question already ferried during an attempt. The epic parks while waiting. An
answered question can resume without spending a semantic ladder slot; expiry
becomes a failed attempt. Question delivery failure does not use the escalation's
immediate-kill rule.

An operator helper must not turn inspection into a reply or select escalation
buttons for the human. See [answer](cli/answer.md), [escalations](cli/escalations.md)
and the [operator workflow](agents/workflow.md).

## 9.1 Offline epic observability

A terminal activity joins lifecycle events and matching store evidence into a
versioned local bundle. It is a projection, not another verdict authority.
Export failure is visible as `observability_error` and does not alter node
outcomes. Phase durations overlap; their sum is not wall time. Schema v1 retains
unknown values and has no automatic pruning. See
[observability bundle](observability-bundle.md) for the consumer contract.

## 10. Security notes

Gateway master credentials belong to the worker; per-attempt keys constrain
gateway model access. Subscription eligibility, producing-node authority,
scorer authority and landing eligibility are separate checks. Credential candidates
and raw transcripts are private state. Packet rendering does not sanitize opaque
attachments.

Confinement depends on the selected backend and qualified host/toolchain. Neither
a per-node home nor a `read` persona supplies OS isolation by itself. Deployment
and support limits are described in [operations](operations.md),
[container](container.md) and [release notes](releases/README.md).

## 11. Research this design leans on

The decision log preserves original LiteLLM, Bernstein and OpenSpec research and
the later move to Spec Kit. Historical observations explain choices; current
contracts come from the source and tests linked here. For implementation use
[development](development.md), [extensions](extensions.md) and
[data and evidence](data-and-evidence.md). Proposed binding-text corrections are
collected separately in [instruction amendments](instruction-amendments.md).
