# From idea to production software

**Ergane · Engineering overview**<br />
Implementation reviewed: **26 September 2026** · Source revision: [`91213ff31`](https://github.com/bryantharpeorg/ergane/tree/91213ff31f055e04372cbd5d7c43786312b3637a)

Ergane accelerates the development of production software through successive, verified increments. An early working prototype is a milestone in that process. The same codebase and delivery workflow can carry it forward as functionality, acceptance criteria, and operational requirements mature.

The system combines collaborative specification development, explicit human approval, coding agents, configurable models, deterministic verification, and durable execution. Temporal coordinates the work from approved specifications through implementation, repair, human decisions, and integration. People retain responsibility for product direction and for deciding what the resulting software must prove.

This overview describes the pinned development source. For released support and
operating procedures, start with the [documentation index](README.md). In
particular, subscription execution requires the explicit target and role policy
described in [configuration](configuration.md) and the
[subscription judge guide](subscription-judge.md); the availability of an adapter
is not a general authorization to use that route.

**Reading paths.** Sections 1–7 explain the complete engineering workflow in about twelve minutes. The optional Temporal chapter examines execution semantics, recovery, versioning, and state ownership in more detail. Source notes distinguish implemented behavior, recorded experiments, operating experience, and measurements.

## 1. Develop the product through verified increments

The starting point is an idea: a problem to solve, a user to serve, or a capability to explore. The operator works with an agent to challenge assumptions, define constraints, consider architecture, and establish what a useful result would look like. That conversation produces the material from which executable specifications are developed.

An early increment can make the product usable enough to evaluate. Later increments can extend the same application with stronger data integrity, authorization, performance, observability, failure handling, or deployment requirements. Ergane can implement those requirements through the same specification, verification, and integration process. The production destination is expressed in the assignments and their acceptance criteria; the workflow does not impose a separate prototype codebase.

The engineering value comes from making more of the delivery process explicit and executable. Dependency graphs expose parallel work. Agents receive bounded assignments and concrete failure feedback. Verification and integration have recorded outcomes. Work can wait for infrastructure or a human decision without requiring the operator to reconstruct its context manually.

This creates several opportunities to shorten delivery: keep independent work moving, reduce repeated instruction and context gathering, automate bounded repair, and preserve progress across interruptions. Their combined effect depends on the specification, model, toolchain, verification cost, and integration environment. Delivery measurements should include those factors.

![The delivery lifecycle: an idea becomes agreed scope, reviewed specification trios, personally approved ready work, durable execution, and an evaluated increment of the same product.](engineering-overview/figures/01-idea-to-production.svg)

## 2. Prepare, review, and authorize the work

The transition from an agreed design to an executable assignment is a substantial engineering stage. A feature is expanded into a **spec trio**:

| Document | Responsibility |
| --- | --- |
| `spec.md` | User stories, acceptance scenarios, functional requirements, and the declared work graph. |
| `plan.md` | Technical approach, implementation context, interfaces, known hazards, and the reasoning needed to carry out the work. |
| `tasks.md` | Concrete implementation tasks organized by story, including the files and evidence the work is expected to produce. |

The trio is reviewed as a set. Review checks whether the stories are appropriately sized, whether acceptance scenarios actually establish the intended behavior, whether references and reuse claims match the target repository, and whether dependencies will make required code available. It also checks that the plan contains enough context for an agent to act without repeatedly rediscovering decisions.

Mechanical validation supports that review. It checks the specification's structure, graph, references, and enabled validation rules. Findings, advisories, and skipped layers remain visible. A successful validation result establishes the checks that ran; semantic correctness still requires technical review.[^spec-validation]

**The operator personally reviews and approves the trios before they become ready.** This is Ergane's current operating practice. The recorded `ready` state is the operator's declaration that the work may be dispatched. Once dependencies, capacity, and other admission conditions permit, the roadmap can start it without a separate manual launch for every story.[^roadmap]

The distinction between a **spec** and an **epic** is useful throughout the system. A spec is the durable authored assignment. An epic is one execution of that assignment. Its stories become **nodes**, and a node can require several agent **attempts**. Launches, infrastructure deliveries, and semantic ladder attempts carry separate identities and counters. A spec may need more than one epic over its lifetime. Existing landing evidence helps derive the work that remains.

## 3. Execute a graph, verify the result, and integrate it

The roadmap reads the spec corpus, computes eligibility, and starts child epic workflows within the configured capacity. Each epic runs a generic graph interpreter. The graph is data compiled from the specification; a new specification does not require a new workflow implementation.[^graph]

For a coding node, the factory prepares an isolated Git worktree, assembles the assignment from the trio and repository standards, resolves the persona and model route, and starts the agent. The agent can use its normal development tools within the configured runtime. Ergane supervises the process, records its identity and evidence, and evaluates the work it returns.

Two dependency types express different requirements. A **pass-edge** releases a dependent after its predecessor verifies successfully. A **merge-edge** waits for the predecessor to land, so a dependent worktree can include that code. A story that needs to import a predecessor's new module needs the latter. Concurrency is bounded separately at the epic and node levels; the useful parallelism is constrained by the graph and available execution resources.[^dependencies]

![An illustrative work graph: two independent stories can run together after their shared prerequisite lands; solid merge edges and dashed verification edges express different readiness conditions.](engineering-overview/figures/03-dependency-graph.svg)

Verification combines different kinds of evidence:

- **Deterministic gates** run repository-declared commands such as tests, linting, type checks, or a project-specific acceptance command.
- **Output checks** establish that expected work exists and inspect the candidate diff and artifact hygiene.
- **LLM judgment**, when included by the verification policy, evaluates the candidate against the snapshotted acceptance scenarios using the evidence supplied to it.
- **Integration checks** exercise the change in the context of the branch it will join, through the configured forge and landing policy.

An agent's own report does not decide that its work passed. Gate output, verification records, judgment, and the candidate's base revision provide the evidence for that decision. Passing work proceeds to a pull request and the configured landing mechanism. GitHub's native merge queue is the reference implementation: its required deterministic checks evaluate the proposed integration before the forge accepts the merge.[^verification][^landing]

A verification result reflects the configured checks and failure policy. Retained gate output, judgment, and evidence flags make that result inspectable. The technical chapter details the treatment of unavailable judges, skipped tests, and other verification boundaries.

## 4. Choose models by role and recover through an explicit ladder

The vast majority of Ergane was built using open models, according to its operator. The reviewed configuration uses open-model families for implementation, stronger repair, debugging, and independent judgment. Model choices remain configurable: teams can also assign supported proprietary models to those roles.[^model-history]

The architecture separates three choices:

| Choice | What it controls |
| --- | --- |
| **Runner** | The coding-agent executable and adapter, currently Claude Code or Codex. |
| **Model and backend** | The model alias and inference service used for the work, including supported local and hosted open-model backends and proprietary models. |
| **Credential route** | How the invocation authenticates and how its usage can be attributed, such as a gateway-issued key or a supported subscription route. |

A **persona** binds these choices to a role, with a scope and timeout. A Codex runner can therefore execute against a supported GLM backend. Selecting Claude Code does not require the operator to select an Anthropic model for every role. Compatibility still depends on the runner's protocol, authentication route, tool support, context requirements, and model behavior.[^models]

In the reviewed registry, the implementer uses a GLM Flash alias; the closer and debugger use a full GLM alias; the judge uses Kimi; and architecture and research personas name DeepSeek. These are examples of a configuration, not mandatory assignments or a reading of the currently loaded worker. Operators can choose stronger proprietary models for ordinary implementation, review, or a recovery rung as their requirements change.

### The full semantic repair ladder

The ladder makes a deterministic decision from recorded outcomes and configured bounds. For the reviewed manifest, the ordinary sequence permits two implementation attempts, one closer cycle, and one debugger cycle before human escalation. Other repositories can configure their own bounds and promotion persona.[^ladder]

| Stage | What changes | How it progresses |
| --- | --- | --- |
| Initial implementation | The node's own persona works on its assignment. | A passing result proceeds to landing. |
| Retry with evidence | The agent receives recorded gate failures and judge feedback. | Further ordinary attempts stay within the configured allowance; judge-driven rewrites have their own bound. |
| Optional closer | A configured promotion persona takes the work. | It has a separate cycle allowance and may use another runner, route, or model. |
| Debugger | The debugger persona addresses the remaining failure. | Its cycles are bounded separately from ordinary attempts. |
| Human decision | The operator receives the failure context and the choices that remain meaningful. | Choices can grant another attempt, park the epic, stop the node, or stop the epic. |

Each coding rung returns through the configured verification process. A model change does not grant permission to skip the checks. The configuration determines whether a closer changes model capability, method, or both; two different personas can use the same model.

![The semantic repair ladder: implementation and evidence-based retries, optional closer, debugger, then a bounded human decision; successful verification leads to landing.](engineering-overview/figures/04-repair-ladder.svg)

Several nearby mechanisms have distinct purposes. A **question** requests missing information and can park work. A **human escalation** requests a decision. **Landing recovery** addresses integration failures after verification. **Temporal activity retries** recover failed execution of an activity. Their counters and consequences are different.

## 5. Operate from evidence and measure delivery

The operator's working view combines the roadmap, running epics and nodes, pending questions and escalations, and evidence about what has landed. The web interface makes that state navigable. An escalation can be investigated in detail before the operator chooses an action: which bounds were exhausted, what the agents tried, which checks failed, and whether the proposed recovery can perform useful work.

Temporal queries provide workflow-owned status. Other views draw from Git, usage and verification records, and archived execution evidence. These sources answer different questions. An application can have a passing candidate awaiting integration; an epic can finish with failed nodes; a source revision can be implemented without being the revision served by a worker. Those distinctions belong in the operating view.[^operation]

Operator continuity is also part of the process. A handoff preserves the purpose of a build, constraints, unresolved decisions, and the evidence the next operator needs. Temporal independently preserves the execution history required to reconstruct workflow state. The two forms of continuity support different responsibilities.

### Measure the interval that reaches an integrated result

The principal delivery measure for this overview is **the elapsed time from a specification becoming ready to all of its required work being verified and integrated**. That interval includes dependency waits, scheduling, agent execution, verification, repair, human waits, and landing. Where phases overlap, their durations must not simply be added together.

Read delivery speed alongside rework. A first-pass success rate helps explain whether fast delivery comes from well-prepared assignments or repeated recovery. Count agent launches and semantic ladder attempts according to their recorded identity; judge invocations and duplicate records are not additional coding attempts. A repeated build of the same story also needs its own execution identity.

The available records do not yet support a reliable headline number for that full interval. Specification readiness is recorded as a state without an approval timestamp, and execution evidence is distributed across worker deployments. Reporting only the runs with easily joined records would give an incomplete picture.

Narrower observations remain useful when their endpoints and coverage are explicit: execution time to successful verification, time awaiting integration, and additional launches required for repair or recovery. Representative end-to-end speed and rework measurements remain future evidence work.

The full idea-to-product path additionally includes specification development and review, product evaluation, and any release or deployment work. Those intervals remain visible in the lifecycle even when execution records cannot measure them. Recorded elapsed time establishes an interval; a claim about human labor saved additionally requires a comparison.

## 6. Turn operating experience into better assignments and software

The improvement loop begins with evidence: a failure mechanism, repeated rework, an operational incident, or a gap exposed while evaluating a product. A **finding** records a defect or risk and its observations. Recurrence tracking makes it possible to distinguish a repeatedly observed problem from several descriptions of the same incident.

An operator investigates and prioritizes that evidence. A repair or improvement becomes a specification, with acceptance scenarios that establish the intended correction. It then passes through the same trio development, technical review, human approval, execution, and verification process. References from a spec to the findings it addresses preserve the connection between the original problem and the resulting work.[^improvement]

Lessons can improve the next assignment before another failure occurs. A **trap** names a known hazard in a plan, where an implementer will actually encounter it. Recurring defect classes can also justify a reviewed change to the repository's standards, with rationale recorded in the decision log. A memory, a finding, a plan, and a binding standard each have different roles.

This is how the feedback loop can improve delivery: better story boundaries, more discriminating acceptance scenarios, better evidence, and corrections to repeatedly failing mechanisms. The observed rework trend tests whether those interventions are helping. Recording a finding does not itself authorize work or change the runtime.

## 7. Use Temporal to carry work through time and failure

The coordination problem spans several lifetimes. An agent may run for hours; integration depends on an external forge; a question may await a human; a worker may restart; and new versions of the factory must coexist with work already in progress. Each transition needs the relevant identity, evidence, and prior decisions.

Temporal gives Ergane a durable execution model for that coordination. Workflow history records the events needed to reconstruct orchestration state. Workflows make deterministic scheduling and policy decisions; activities perform external work. Signals carry control and answers into running workflows, queries expose their state, and durable timers represent waiting and deadlines.

The reviewed worker registers four workflow types:

| Workflow | Responsibility |
| --- | --- |
| `RoadmapWorkflow` | Read the spec corpus, determine eligibility and capacity, and manage child epic executions. |
| `EpicWorkflow` | Interpret one work graph through attempts, verification, operator interaction, and landing. |
| `QuestionWorkflow` | Own one free-text question, its answer, and its deadline. |
| `EscalationWorkflow` | Own one bounded-choice decision, its resolution, and its expiry. |

Agent attempts are activities within this arrangement. They are not separately generated workflow types. The same interpreter handles different graphs, model assignments, and repository toolchains.[^topology]

![The execution architecture: Temporal schedules and workflows coordinate agent, verification, and integration activities while Git, evidence stores, and worker files retain external state.](engineering-overview/figures/02-temporal-topology.svg)

Temporal owns durable orchestration; Ergane still owns the semantics of a safe attempt, the validity of a candidate, the treatment of external effects, and the recovery of worker-local resources. The next chapter examines that boundary.

## Temporal deep dive

### A. Scheduling, graph interpretation, and continuation

A Temporal Schedule starts the roadmap at a configured interval. The schedule uses overlap policy `SKIP`, so an existing execution does not accumulate a backlog of identical scheduled starts. Inside a roadmap execution, the scheduler reads authored state through activities, computes dispatchable work, runs preflight checks, and starts epic children within its concurrency allowance.[^scheduling]

Epic children use parent-close policy `ABANDON`: closing the roadmap does not automatically end a build it already started. The roadmap observes child completion and accounts for namespace-visible open epics when evaluating capacity. A conflicting running workflow identity is treated as a conflict rather than silently adopting somebody else's execution.

Within an epic, the scheduler repeatedly computes which nodes can progress. Verification and merge dependencies have different release conditions. Ready work competes for the per-epic node allowance; rejected landings eligible for recovery take precedence over fresh work. A failed prerequisite can make dependent work unreachable. A node parked for a human decision is still nonterminal.

The roadmap continues as new at quiescence, when no child epics remain open. Explicit carry-over includes relevant landing facts, paused state, settings, and parked work. It also preserves the last complete status reading for query continuity while the new execution obtains its first fresh corpus reading. That prior reading is display evidence, not permission to schedule from stale data. Epic workflows do not currently continue as new.[^continuation]

### B. Determinism, policy, and external effects

The graph interpreter decides what to do from its inputs and recorded outcomes. Agent launches, provider operations, gates, Git operations, notifications, and evidence persistence cross activity boundaries. Time and identifiers used in workflow decisions come from replay-safe workflow facilities.

One known exception matters for replay safety: the epic still loads the persona registry directly from the filesystem in workflow code. The implementation identifies this as a determinism defect. Moving the read into recorded activity output would remove dependence on mutable external configuration during replay; worker-version pinning alone does not freeze that file.[^registry-read]

The semantic repair policy is a pure function of history, bounds, and recorded operator resolutions. It selects the next action without reading a database, checking a wall clock, or asking a model to decide the policy. This keeps the coordination policy inspectable and testable independently from the agent's reasoning.

Durable execution does not make external effects exactly-once. Activity execution can repeat after a worker failure, including a failure between an external side effect and the server receiving completion. Ergane needs idempotent or guarded operations where repetition matters: reuse an existing pull request for its branch, upsert evidence under the correct identity, arbitrate terminal decision transitions, and retain enough process and attempt identity to recover safely.

Recent implementation evidence makes execution identity more explicit. Builder requirements are frozen at dispatch; the actual serving worker records a readiness receipt before adapter launch. Evidence can carry workflow and run identity, invocation identity, the spec revision and fingerprint, and separate launch and semantic-attempt ordinals. Those fields make a replayed activity, a repair attempt, and a new execution distinguishable.[^identity]

### C. Two layers of retry, with separate time bounds

Temporal activity re-execution and the application ladder solve different problems. If the worker disappears, the server may schedule the agent activity again. If an agent completes and its candidate fails verification, the epic consults the semantic ladder and deliberately creates further work with feedback.

In the reviewed implementation, many small activities allow three executions. Agent execution allows two, providing one infrastructure relaunch. Key issuance has a separate, longer retry policy. These policies do not grant an unbounded sequence of coding attempts.[^timeouts]

| Bound | Role in an agent activity |
| --- | --- |
| Start-to-close | The persona's work deadline plus a 120-second cleanup allowance. |
| Schedule-to-start | A 45-minute bound on waiting for an available worker. |
| Heartbeat timeout | A liveness bound derived from the work deadline and monitor cadence, capped at 120 seconds. |
| Semantic attempt and cycle bounds | Application-level limits on ordinary work, judge-requested rewrites, closer work, debugging, and failures before an agent starts. |

The worker caps heartbeat-delivery cadence at five seconds. The activity heartbeat can also carry the latest usage observation. Live readers can obtain that observation from pending activity details without adding recurring workflow polling events.

A recorded real-server experiment on **22 August 2026** killed a dedicated worker during a simulated four-hour agent activity and observed the replacement execution being scheduled after **121.8 seconds**. The earlier configuration used a **7,200-second heartbeat timeout**. The experiment establishes failure detection and rescheduling under that test; it did not demonstrate a real coding agent completing its work after the restart.[^recovery-probe]

![A worker-failure sequence: heartbeat detection and durable scheduling recover orchestration; Ergane must then recover process ownership, worktree state, runner identity, and evidence before continuing.](engineering-overview/figures/05-worker-recovery.svg)

Recovery still needs the execution environment. The adapter supervises and terminates process groups, preserves work and transcripts, and handles relaunch identity. For Claude Code, a retried activity derives a new deterministic runner-session identifier, avoiding rejection of a previously used session. Codex generates its own session identity; Ergane separately preserves execution and archive correlation. A retry arriving at an arbitrary machine cannot assume the original machine's files exist.[^runner-identity]

### D. Human decisions, cancellation, and resource ownership

Human interaction has two forms. A question requests missing information; an escalation offers choices the factory cannot make. Escalations and post-attempt questions use child workflows owning the reply signal and durable deadline. Replies target that decision or question workflow. A separate in-attempt question channel can send a question and poll its answer while the agent process remains alive.[^human]

An ordinary escalation defaults to stopping the node on expiry; authentication-related escalation can default to parking the epic. Post-attempt questions use a longer deadline. An answered post-attempt question does not consume a semantic ladder slot: the asking process has ended, and a later invocation can resume with the answer. Expiry and answers have explicit outcomes rather than sharing a generic retry path.

The notification bridge and evidence store participate in guarded transitions around answers and expiry. This is another state boundary: Temporal's signal history and the external decision record need consistent identities and terminal outcomes. A choice is offered only if its caller can honor it. For example, granting a retry must actually authorize another attempt or recovery action.

Pause and kill have different semantics. Pausing an epic stops new dispatch while existing work follows its lifecycle. Killing an epic requests cancellation of active work and cleanup. Process termination, worktree salvage, credential release, and evidence capture are responsibilities of the activity and adapter lifecycle. Subscription judging explicitly uses a heartbeat and `WAIT_CANCELLATION_COMPLETED`, so stopping an epic waits for the scoring activity's cleanup.[^cancellation]

Subscription-backed Codex execution adds a host-level credential-owner boundary. An activity tries to acquire the owner; a busy result returns data and the workflow waits durably before trying admission again. No activity needs to occupy a worker slot solely to wait for that ownership. If termination cannot be established, ownership can remain held for recovery rather than being immediately recycled.[^credential-owner]

### E. Verification and landing are explicit policies

Acceptance criteria are snapshotted, fingerprinted, and associated with the spec revision. New executions verify correspondence to immutable Git content. Verification compares the candidate with its pinned worktree base, so committed changes remain visible to the review process.

Several policies matter when interpreting a PASS:

- All recorded gates must pass, and the result set must be nonempty. Gate errors, timeouts, and dirty-worktree failures do not count as success. Skips inside a test command require inspection of the test evidence.
- Judgment runs after gates and output checks succeed, when acceptance scenarios exist and the configured loop includes it. Judgment can receive abridged input; recorded truncation and unavailable evidence matter.
- Gateway judging can permit an unavailable judge with an explicit flag. Explicit subscription judging requires an actual PASS when scoring runs.
- On the gateway path, judge findings detected as contradicting measured passing gates can be neutralized and recorded as `GateContradiction`; other adverse findings remain relevant. Re-asking has a bounded policy.
- Criteria drift is recorded but does not, by itself, change the composed verdict.

These are implementation policies that an adopting team should understand and qualify against its own acceptance requirements. The configured verification loop, evidence flags, and source revision are part of what the result means.[^verification]

Landing introduces another external authority. The forge accepts or rejects integration; the workflow reconciles its outcome. Check failures and conflicts can enter a bounded recovery cycle. The factory merges the target branch into the node branch, supplies relevant failure evidence, and routes conflicts to a debugger. Charged repair returns through verification. A bounded clean moved-base synchronization can reuse the previously earned verdict under its separate policy. Re-enqueueing an identical rejected tree requires a human flake judgment.[^landing-recovery]

Some terminal paths remain operational constraints in the reviewed implementation: stalled or manually dequeued landings can terminate as `KILLED`, and exhausted polling errors can do the same even while the forge pull request remains open. Workflow status and forge reality must therefore be reconciled during investigation. Durable orchestration preserves the decisions the application made; the correctness of those decisions remains an Ergane responsibility.

### F. Change the factory while executions are still alive

Optional Temporal Worker Deployments identify worker versions by source revision. The expected build identifier must agree with the code loaded by the worker. Configuration engages deployment versioning and workflow version behavior together, avoiding a workflow declaring a versioning behavior that an unversioned worker cannot serve.[^versioning]

Epics, questions, and escalations use `PINNED` behavior when versioning is enabled. The roadmap uses `AUTO_UPGRADE`. The combination allows bounded build executions to finish on their assigned code while the long-lived scheduler can adopt a new version.

A recorded real-server probe motivated that distinction: a pinned toy workflow remained on its prior version after continue-as-new, whereas the auto-upgrading counterpart adopted the newer version and let the old version drain. This is evidence about the tested platform behavior, not a claim that any particular deployment currently has versioning enabled or that drainage takes a fixed duration.[^versioning-probe]

The implementation also uses `workflow.patched` markers where code evolution changes replay-visible command paths. Version routing and replay compatibility are related but separate concerns. The source contains time-skipping workflow tests, replay tests, and real-server qualification records; each establishes a different part of the behavior.

### G. State ownership, observability, and scaling boundaries

| State or authority | Where it lives |
| --- | --- |
| Scheduling, node progression, control signals, durable waits | Temporal workflow history and reconstructed workflow state. |
| Authored intent, implementation branches, observed landings | Git and the target repository's recorded history. |
| Pull-request acceptance and integration checks | The configured forge, with GitHub as the reference backend. |
| Usage, verification, decision settlement, packet bookkeeping | Runtime evidence stores, including SQLite journals. |
| Worktrees, process handles, transcripts, credential ownership, archived packets | The worker's declared filesystem and runtime root. |
| Product direction, approval context, unresolved operating decisions | The human/operator workflow and its handoff records. |

This topology is well suited to a controlled worker environment with explicit local state. More distributed execution needs deliberate placement, resource ownership, and evidence access. Adding workers on the same task queue does not move worktrees or SQLite stores between hosts. Subscription credential ownership can impose another concurrency constraint independently of the graph's theoretical parallelism.

Observation also has an execution cost. A recorded design decision replaced periodic workflow activity/timer polling for usage—which had generated approximately **1,320 history events per hour per attempt**—with usage snapshots in heartbeat details. Roadmap continue-as-new addresses a different source of history growth. Epic history and payload size still need to be considered as graphs, evidence, and runtimes grow.[^history]

The implementation can additionally archive attempt and epic evidence and finalize an offline observability bundle from workflow lifecycle observations and matching recorded execution data. Historical investigation can therefore use exported evidence as well as retained Temporal history. Missing or failed exports need to remain visible.[^archives]

The practical engineering boundary is explicit: Temporal supplies durable coordination, while Ergane supplies the graph semantics, verification and recovery policies, adapters, and evidence contracts. Improving delivery means improving both the assignments given to agents and the machinery that carries their work to an accepted result.

## Evidence and source notes

This overview describes the implementation snapshot at **`91213ff31f055e04372cbd5d7c43786312b3637a`**, reviewed on **26 September 2026**. It is not a claim that every described option is enabled on the current worker or included in every released configuration. Historical experiments retain their own dates and scope. Statements about personal review practice and the extent of historical open-model use come from the operator during preparation of this overview. Application case studies and comparative development-speed benchmarks are deferred.

[^spec-validation]: [Spec validation and its result categories](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/cli/spec.md#L34). An optional refinement record adds declared review evidence; the validator does not approve its semantics.
[^roadmap]: [Roadmap readiness model](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/roadmap/models.py#L647) and [operator-facing dispatch semantics](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/cli/roadmap.md#L94). The ready state records dispatch intent; it does not enforce personal review or supply a signed approval record.
[^graph]: [Work-graph derivation](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/derive.py) and [epic interpreter](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py).
[^dependencies]: [Scheduler and dependency release conditions](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L2004). The dependency diagram is illustrative, not a recorded build.
[^verification]: [Verification composition and judge policy](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/verify/models.py#L1084), [output checks](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/verify/diffcheck.py#L140), and [workflow policy selection](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L3583).
[^landing]: [Landing outcome classification](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/mergequeue/classify.py#L55) and [forge interface](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/mergequeue/forge.py).
[^model-history]: Operator account, recorded during the overview interview, September 2026. The role assignments are independently inspectable in the [persona registry](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/personas.yaml). No percentage of all historical work is inferred from this configuration.
[^models]: [Persona and route model](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/config.py#L148), [runner adapters and Codex provider configuration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/adapter.py#L2476), and [example gateway configuration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/container/gateway-config.yaml). The example file demonstrates configuration, not the support status of every container deployment path. The registry can declare additional allowed aliases, but the inspected adapters launch the selected primary alias; automatic provider failover needs separate runner or gateway evidence.
[^ladder]: [Pure ladder policy](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/verify/ladder.py#L188), [verification defaults](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/verify/models.py#L1373), and [repository-specific ladder declaration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/ergane.yaml#L107).
[^operation]: [Build inspection surfaces](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/cli/build.md) and [status semantics](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/cli/status.md). Web-based inspection and personal approval describe the operator's current working practice.
[^improvement]: [Findings and their recorded lifecycle](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/cli/findings.md), [domain vocabulary](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/CONTEXT.md), and [operator refinement responsibilities](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/AGENTS.md).
[^topology]: [Production workflow registration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/worker.py#L111). Test-only workflow definitions are excluded from the count.
[^scheduling]: [Schedule overlap policy](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/roadmap/schedule.py#L217) and [epic child start](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/roadmap/workflow.py#L1435).
[^continuation]: [Roadmap continuation boundary](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/roadmap/workflow.py#L1088) and [query continuity](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/roadmap/workflow.py#L746).
[^identity]: [Prelaunch readiness and execution identity](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/activities/agent_activities.py#L524) and [spec revision proof](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L2328).
[^timeouts]: [Activity retry policies](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L379) and [agent activity scheduling](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L3200). These are the reviewed implementation's values, not a service-level guarantee.
[^recovery-probe]: [Recorded dead-worker probe, 22 August 2026](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/specs/082-an-epic-finishes-on-the-code-it-started-with/evidence/us5-t033-dead-worker.md). The probe used a dedicated subprocess and a real Temporal server; it measured replacement scheduling, not completed application recovery.
[^human]: [Escalation workflow](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/escalation/workflow.py#L404), [question workflow](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/escalation/question.py), [in-attempt question handling](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/activities/agent_activities.py#L641), and [question integration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L2630).
[^cancellation]: [Subscription judging and cancellation](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L3947), with process lifecycle behavior in the [agent adapters](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/adapter.py).
[^credential-owner]: [Credential-owner admission loop](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L3086). Filesystem ownership and termination evidence remain external to Temporal.
[^landing-recovery]: [Landing recovery](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L4800), [identical-tree guard](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L5300), and [terminal polling paths](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L4535).
[^versioning]: [Worker deployment/versioning contract](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/versioning.py) and [worker registration](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/worker.py#L295).
[^versioning-probe]: [Recorded real-server versioning probes, 22 August 2026](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/specs/082-an-epic-finishes-on-the-code-it-started-with/evidence/us1-t001-t002-probes.md). These probes used small test workflows to establish specific platform behavior.
[^history]: [D-029: usage observation through heartbeats](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/docs/decisions.md#L676). Approximately 1,320 events/hour/attempt is a historical recorded measurement of the replaced polling design, not a fresh benchmark.
[^archives]: [Offline observability bundle assembly](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/activities/observability_activities.py#L37) and [attestation packet activities](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/activities/attestation_activities.py).

[^registry-read]: [Known workflow-scope persona registry read](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/workflow.py#L1936).
[^runner-identity]: [Codex runner identity and archive correlation](https://github.com/bryantharpeorg/ergane/blob/91213ff31f055e04372cbd5d7c43786312b3637a/factory/workgraph/adapter.py#L2128).
