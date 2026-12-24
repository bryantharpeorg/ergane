# Ergane Constitution

Ergane is an agentic software factory: it turns Spec Kit feature specs into merged,
verified code by dispatching headless coding agents through an orchestrated DAG, with
attributed per-node spend, mechanical acceptance-criteria verification, and
merge-queue discipline. The full decision log lives in `docs/decisions.md`
(D-001…D-037); this constitution distills the non-negotiables that every spec, plan,
and implementation must honor.

## Core Principles

### I. Strict Build Order, Vertical Slices (NON-NEGOTIABLE)

Components are built in this order: (1) per-node usage tracking, (2) verification
gating, (3) minimal WorkGraph interpreter (spec 005), (4) merge queue (spec 003) —
the last built by the factory itself dispatching its own spec, with the human
operator as merge queue until it lands (D-024). Budget enforcement (spec 004) is
deferred and unscheduled — it re-enters the order only by explicit operator decision.
Each component ships as a small vertical slice with tests **before** work on the next
begins. No component starts while its predecessor lacks passing tests.

### II. Test-First

Every component gets tests before we move on; test-first development is the default for
all implementation work. A feature without tests is not done.

A test asserts on what the run under test did, never on ambient host state. Scanning a
shared location — `/tmp`, a home directory, a global registry — and asserting on
everything found there makes the suite a function of the machine it runs on: it fails
for reasons no diff explains, and it passes only while nothing else on the host happens
to collide. Where a test must prove a run left no residue, it captures the state before
the run and asserts on the **difference**. Renaming whatever collided is not a fix; the
next thing to occupy that namespace will collide again. A test that cannot pass on a
host doing unrelated work is not measuring the code.

A test or check never spells out a third-party tool's message. The wording of a message
from a tool Ergane does not own, git first of all, belongs to that tool, and it changes
between releases and locales. A test that asserts on that wording, or a check that
matches against it, passes only while the host carries the release it was written
against. It keys instead on **what the tool guarantees**: its exit status; a documented
machine-readable mode (`--porcelain`, `-z`, a documented error code); or, where the
point is that the tool's message reaches Ergane's evidence, the message itself, asked of
the tool at test time under the same argv and environment and asserted to arrive
verbatim. What Ergane writes itself — its markers, its refusals, the paths it names — is
Ergane's to assert on.

One test has failed this way twice. 084's
`test_an_unreadable_snapshot_is_evidence_not_a_clean_worktree` asserted the gitdir that
git echoes for a dangling gitfile. Git 2.43 printed the path, the merge-queue runner's
git printed `(null)`, and the queue refused #282 on 2026-08-22. The fix kept
`fatal: not a git repository`, the part both releases printed, and that was still git's
wording. Git 2.56.0 reworded the refusal, and on 2026-10-28 the test failed on a runner
that had rolled to it, while the gate behaved correctly. Narrowing an assertion to the
part of a message that has not changed yet is not a fix. #894 asks the host's git for
its refusal and asserts that it arrives verbatim.

### III. Ask Before Adding Dependencies

No new dependency — package, service, or tool — is added without explicit operator
approval first. Approved to date: `uv`, `temporalio`, `httpx`, `pyyaml`, `pytest`
(+`pytest-asyncio`), and `python-telegram-bot` (approved 2026-07-24 for the notifier).

### IV. Determinism at the Core, LLMs at the Edges

Orchestration decisions (routing, retries, unlocking edges, merge policy) are plain,
deterministic code operating on graph data — never LLM calls. Workflow code makes pure
decisions; all side effects live in activities (plan-then-apply). LLM judgment is
bounded, opt-in, and confined to designated nodes (agent work, judge scoring).

### V. Spend Is Attributed, Never Anonymous

Every LLM-consuming node runs on its own model-constrained, TTL'd virtual key, issued
at dispatch and revoked at teardown — the attribution primitive that ties every token
(input, output, cache read/write) and dollar to a node, persona, epic, and piece of
work without agent cooperation. Every teardown writes a ledger row; recorded usage is
never fabricated (unknown is flagged, not zeroed). Budget *enforcement* (caps, breach
policy) is deferred per D-021. The proxy master key lives only in the worker host
environment and never enters orchestration state, payloads, or logs.

### VI. No Work Is Ever Lost

Agent output is salvaged on every termination path — breach, kill, timeout, failure —
by committing the worktree to the node's branch before cleanup. Escalations that expire
default to kill, but only after salvage.

### VII. Personas Over Model Tiers

Nodes are routed by persona (architect, implementer, verifier, judge, debugger,
researcher). A persona resolves to agent, model + fallback, skills, write scope, budget
default, and breach policy via an operator-editable registry. Code never hardcodes a
model name.

### VIII. Acceptance Criteria Are Provable From the Diff (NON-NEGOTIABLE)

The judge is given the story's diff and the criteria snapshot — never the base tree, the
commit message, a terminal, or the running system. Every acceptance criterion must
therefore be decidable from the diff alone. A criterion that names a commit message, a
mutation that is reverted before commit, a `--durations` reading, a CI observation, or
the state of code the diff does not touch is unprovable by construction: correct,
complete work will fail it, and no number of attempts can change that.

Where a story genuinely needs runtime evidence — a measured duration, a mutation
observed red, a suite total — that evidence is committed as an artifact the diff
contains, with tool output pasted rather than described. The obligation sits with the
spec author: a criterion that cannot be met is a defect in the spec, not in the agent
that failed it.

Three independent limits govern ordinary review (D-078): the preferred assembled
change size is **65,536 bytes**; the repository hard refusal ceiling is declared
by `diff_refusal_bytes`, with **98,304 bytes** retained for undeclared repositories
and Ergane; and the complete diff-plus-gate evidence limit is **131,072 bytes**.
No parser invariant couples repository admission to judge evidence. Every admitted
diff and every formatted gate block must reach the judge whole within that
independent evidence limit, or refuse explicitly before transport with the diff,
gate, total and limit bytes. Overflow cannot become `JUDGE_UNAVAILABLE` or a
complete-review PASS. Full message bytes, chat framing and output tokens require
a separate declared-window fit check; unknown or insufficient windows refuse.
This supersedes D-060's coupling, while leaving D-062 and the separately admitted
D-066 grant path and D-066–D-068 unchanged. Landing is not activation: the Operator
owns the real current-model canary and an empty-floor exact-revision worker refresh.
One exception to sending a change whole (D-139): the changed lines of a file that the
repository's landing branch lists under `generated_paths` are neither counted nor sent.
The judge is told of each such file and how much was left out, and a refusal by
`diff_refusal_bytes` says how many such files there were and names the largest. The
list is read from the landing branch on the remote, never from the builder's copy.

**The active 96 KiB refusal is an emergency safeguard, not a story budget.** The
deterministic check refuses an assembled story diff exceeding the repository's
declared ceiling before the judge runs. That limit is the last line of defence for a
planning or measurement miss; it is not a target an implementation may be pruned
towards. The smallest coherent change that delivers independently verifiable
behaviour is the unit of work, and its scope and complexity must justify its size.

Before dispatch, the spec author assesses whether implementation, required tests,
negative controls and bounded committed evidence fit **comfortably** in that unit.
If the work grows substantially, refinement is reopened. Repeatedly trimming an
implementation until it barely clears the refusal proves the review was missed; it
does not prove the story was sized correctly. Split independent responsibilities,
preserving every acceptance requirement across the resulting stories. Never remove
a required test or negative control to make room. Reduce duplicated scaffolding and
verbose committed evidence first, and keep full logs outside the judged patch.

The factory runs its exact output-size and hygiene check itself, natively, against
the same frozen base, ignore rules, assembled representation and declared ceiling each
time it measures, and no other measurement counts (D-081). A target that declares
output-first verification has that check refuse an over-ceiling change before the
expensive complete suite. The implementer is told the base, the write scope and the
ceiling, and sizes the work to fit comfortably. It is never given the factory's CLI,
and it never runs that CLI as a stand-in: not from `PATH`, a host cache, a deployment
tree or another checkout, nor, on Ergane's own repository, the worktree's own copy. A
raw `git diff` or a file-size sum is an estimate, never the measurement. A prompt
rendered by a factory older than spec 269 may still name an `ergane check output`
command. The implementer does not run it, says so in its evidence, and relies on the
factory's native check. A refusal sends the work back to decomposition or measurement
repair. Raising the ceiling requires separate justification and approval; it is never
the routine recovery path (D-062).

D-066 permits one separately admitted finite exception for US1 of the 237
integration at the exact declared Ergane buildout target. An explicit private
operator file freezes output (at most 524288 bytes), complete diff-plus-gates
review (at most 786432 bytes), exact target/feature/base/trio/scope, workflow,
worker revision, producing reservation, expiry and qualified independent
provider capacity. Activities revalidate authority and bind the actual run,
candidate/tested revision and independent invocation. Replay, uncertainty,
identity drift, upstream clipping and insufficient complete-input capacity
refuse before costly verification or transport. No clipped or unavailable
independent judgment supplies acceptance. Ordinary 98304-byte defaults remain;
no manifest or environment switch can grant this exception. This does not refund
237's consumed reservation or authorize another producer. The small bootstrap
must first pass ordinary verification; actual provider qualification, protected
acceptance and worker activation remain separate operator actions. Full message
bytes are measured independently of the diff-plus-gates allowance and are never
represented as a token count or an assumed provider context window.

D-067 defines the 237 successor verification contract: complete fresh source,
lock and inventory identities; exhaustive disjoint bounded parallel execution;
independent process ownership and raw outcome auditing; and at most four outer
allocations without nested fanout. Protected pushes and ambiguous routes require
complete coverage; PR/native-merge selection and planning protection remain.
Every required job must succeed on its own tested revision. Cancellation,
producer loss, resource escape and incomplete evidence refuse; an unexplained
SIGTERM recurrence holds adoption. Historical serial controls remain explicit
fixtures. D-066 alone supplies the separately admitted one-time input exception;
ordinary defaults, independent judgment and hygiene remain unchanged. No policy
declaration supplies later native, hosted, attestation or pilot evidence, grants
another producing reservation, or authorizes publication or sandbox work.

D-068 supersedes D-067's qualification schedule and hosted allocation for this
admitted 237 recovery only. Local execution remains at most four outer executors
and four total CPUs. Routine hosted execution uses eight two-CPU Linux VMs, one
outer executor each. One cold qualification pair may run a full serial VM and
those eight parallel VMs concurrently: nine test jobs/eighteen CPUs, after
collection and before aggregation. Sixteen hosted test jobs are not authorized.
Exact local full serial PASS and independent native/Kimi agreement precede
hosted submission; historical hints cannot supply a current PASS. The planned
serial count is two (one local correctness preflight and one hosted reference),
replacing repeated cold and warm baselines. All four consumed comparison cells
and prior costs remain; the hosted pair reserves two of fourteen remaining cells
under the unchanged eighteen-cell/twenty-four measured-executor-hour ceilings.
The local serial is a separate, fully charged correctness intent. Standing
operational delegation permits fresh finite admissions and diagnosed recovery,
not recycled grants, a test waiver, live protection activation, a pilot or a
release. Actual matched-story landing evidence must establish speed before
sandbox work; unavailable cost, image, overlap or judgment evidence stays unknown.

### IX. A Governing Value Is Declared, Never Ambient

When code needs a value that decides where work goes — which branch a landing targets,
which repository owns a directory, which root a path resolves against, which model a
node runs — it reads that value from the declaration that owns it (`factory.yaml`, the
persona registry, the compiled workgraph, the node's own record). It never infers it
from whatever the process happens to be sitting in: a checked-out `HEAD`, a current
working directory, an inherited environment variable, or a default that is merely
present.

Ambient state is the most expensive kind of wrong answer this factory produces, because
it is *plausible*. It is correct on the machine where the code was written, correct in
every test that runs in a clean checkout, and wrong only in the configuration nobody
tried — so it survives review, survives the suite, and fails later, far from its cause,
wearing an error message that names something else. Three times in eight days a landing
PR was opened against whatever branch a clone had checked out rather than the branch
`factory.yaml` declares: `attest/023-042-landed` and `operator/apache-2-license` on
2026-08-17, `spec-routing-plan` on 2026-08-24. Each one killed a node that had passed
every gate and its judge — one of them cascading to two more — and each announced itself
as an unrelated `gh` error about blank SHAs (D-051).

Where the declaration is genuinely absent, the code **refuses and names the declaration
it wanted**. It does not fall back to ambient state and proceed. A refusal at the seam
where the value is read costs one clear error message; a fallback costs a full build,
and spends it before it tells anyone.

### X. A Citation Is Resolved By Its Symbol

A spec, plan or task cites the tree in the form `path/to/file.py:NN` — `symbol`.
**The symbol governs. The line number is a hint that was true when it was written.**

An agent that meets a citation whose line no longer holds the symbol it names works from
the symbol, and says so in its pull request body. It does not edit whatever happens to
occupy that line, and it does not silently hunt for what the author might have meant.
Where the symbol cannot be found in the named file at all, the agent **refuses and names
the citation it could not resolve** — the same refusal Principle IX requires of an absent
declaration, for the same reason.

This is not a courtesy to sloppy authorship. Line numbers in this repository rot by
construction: the factory lands into the files its own specs cite, so a spec refined on
Tuesday is dispatched against a Wednesday tree. On 2026-09-08 a single merge added 111
lines to `factory/roadmap/workflow.py` and moved **all 128** of one spec's citations of
that file; `ergane spec validate` went from zero refusals to forty-five on a document
nobody had edited. Earlier the same day an AST sweep of four specs found **52 citations
naming a symbol they fell outside of**, every one of which the validator had just passed —
its symbol check binds only when the path and the symbol sit on the same line, and
markdown wraps. The worst named `_query_status` and pointed a hundred and twenty lines
away, at an unrelated function's definition. A refinement pass over spec 057 found fifteen
of sixteen citations had moved, and the validator refused exactly one.

So an agent cannot be told to trust the numbers, and tooling cannot be relied on to have
checked them. What can be relied on is the name: a symbol that has been renamed or deleted
is a fact worth stopping for, and a symbol that has merely moved is one the agent can
find. Reading the citation the other way round — number first — turns every landing into a
silent hazard for every spec beneath it, and the cost lands on an implementer who had no
way to know.

### XI. Runner and route are separate; account execution is explicitly scoped

`agent:` names the executable runner and `route:` names the credential route.
A subscription-routed attempt receives no LiteLLM virtual key; account usage
absent from supported current-attempt evidence is unknown, not zero. The
gateway judge remains the default and Claude/gateway rollback remains. An
operator may explicitly select a Codex/subscription **scorer** for an observed
private target: model, reasoning effort and timeout are declared; tools are
disabled; saved ChatGPT login is enforced without provider keys or fallback;
actual judge agreement is required. This scoring-only exception grants no
builder or landing authority (D-059). Account-backed **producing-node**
execution under D-057 is authorized only for the exact declared
`bryantharpeorg/paperpelican`, when the observed target is organization-owned
and private and the run is frozen at `halt_after_pass: true`; that cell confers
no landing eligibility and every forge mutation seam is refused before action.

D-077 makes Codex/subscription a standing builder route for the exact
organization-owned private `bryantharpeorg/ergane`, through the worker-declared
dedicated factory credential owner. **The verification ladder is the budget.**
Subscription-routed producing attempts are bounded by the ladder's own dials
(attempts, debugger cycles, launch retries) exactly as attempts on every other
route are, whatever model and reasoning effort the persona registry declares.
This constitution pins no model. A per-epic launch allowance remains available
as an explicit opt-in cap, and it is never required. Landing is the normal
protected landing, and only after unchanged deterministic gates, the
independent gateway judge and native merge-group checks pass. Keep account
usage unknown where unavailable, never reuse the operator login, and do not
expand any other target, scorer or trust permission. D-077 supersedes D-061's
bounded three-attempt trial and its model pin.

D-080 extends that standing builder route to the exact organization-owned
`bryantharpeorg/plate-solver`, which is public. Its visibility is not checked;
its organization ownership is, as the forge observes it, never inferred from
the slug. The extension rests on two facts the Operator holds: every pull
request to it is the Operator's own, and agents read only merged content. A
node's worktree, spec and standards come from that target's landing branch,
never from an open pull request, an issue or a fork. Everything else D-077
says applies to it unchanged: the same worker-declared dedicated owner, the
ladder as the budget, an opt-in allowance that is never required, the normal
protected landing, account usage kept unknown, and never the operator login.
`bryantharpeorg/ergane` still requires observed private visibility. No other
target, public or private, and no scorer or trust permission, expands.

D-100 widens the scoring-only exception, and nothing else. An operator may
select a Codex/subscription or a Claude Code/subscription **scorer** for any
target; observed visibility no longer decides it. Either scorer declares model,
reasoning effort and a timeout of at most 600 seconds, runs tool-free on the
evidence Ergane assembles, and may declare one gateway fallback model. When the
scorer's first call of an attempt is an outage, the gateway judge scores with
that model, and the fallback is recorded, shown on the node and logged, never
silent; an isolation refusal never falls back, and with none declared an
unavailable scorer stays unavailable. Actual judge agreement is required
either way. The Claude Code scorer authenticates only with the
worker-declared long-lived token the subscription builders use, in an empty
scratch home, and never with the operator's interactive login or an API key.
Either scorer may be the independent judge a subscription builder's landing
requires, including on the account a Claude subscription builder also uses,
and is "the independent gateway judge" D-077 and D-080 require; its declared
gateway fallback is the one exception to "without provider keys or fallback"
above. Builder routes, targets and landing are unchanged.

For whoever writes the citation: this is what makes the `— symbol` suffix load-bearing
rather than decorative. A bare `path:NN` carries no name to fall back on, and is therefore
a citation nobody but its author can repair.

## Environment Constraints

- **Intent layer**: Spec Kit feature specs (`specs/<feature>/spec.md`) are the system
  of record for runtime intent (D-023); acceptance criteria are parsed mechanically
  from the template grammar (no LLM parsing). A later extension may add a
  `workgraph.json` artifact for explicit DAG declarations.
- **Orchestration**: self-hosted Temporal; one generic WorkGraph interpreter workflow
  per epic reading a JSON DAG; no codegen'd workflows.
- **Model access**: through the already-deployed LiteLLM proxy (vLLM/DGX Spark,
  Ollama Cloud, Anthropic) via per-node virtual keys, or the explicit account
  execution/scoring exceptions in Principle XI with keyless attribution.
- **Agents**: headless coding agents behind a narrow, swappable adapter (Claude Code
  first; pi.dev/OpenCode later). Adapter outputs are process outcome + termination
  class only; diffs are read from the worktree, usage from the ledger. One isolated git
  worktree per node; sandboxed containers.
- **Merge**: GitHub is the source-control and merge system. A target repository is
  organization-owned and can host GitHub's native merge queue: public, internal, or
  private under GitHub Enterprise Cloud (D-082). Landing goes through that queue.
  Merge-queue required checks are deterministic only — the LLM judge runs in the
  inner loop, pre-CI, never in CI.
- **Escalation**: Telegram with inline-button approvals bridged to orchestration
  signals; Temporal Web UI is the operational dashboard for now.
- **Targets**: the factory's first self-hosted target is this repository — epic 003
  is dispatched by the factory against Ergane itself, human-merged until 003 lands
  (D-024, superseding the earlier never-self-target constraint). Each target repo
  declares runtime, gates and loop composition in a committed `factory.yaml`.

## Development Workflow

- Specs live under `specs/###-component-name/` (Spec Kit); the factory's own
  development follows spec → plan → tasks → implement.
- Decisions are recorded in `docs/decisions.md` as immutable numbered entries;
  supersede, don't edit. Architecture overview lives in `docs/architecture.md`.
- Every merge to the factory repo requires green tests.

## Governance

This constitution supersedes ad-hoc practice. Amendments require a new decision-log
entry (D-0xx) recording rationale, and a version bump below. Any spec, plan, or PR that
conflicts with a principle must either conform or carry an explicit, approved
amendment. Complexity beyond what a principle allows must be justified in writing in
the relevant spec's Assumptions section.

**Version**: 2.24.0 | **Ratified**: 2026-07-24 | **Last Amended**: 2026-12-24 (2.24.0 —
D-139: Principle VIII lets a repository's landing branch list its generated files, whose
changed lines are neither counted nor sent to the judge, and are always accounted for.
The three limits and every other rule are unchanged. 2.23.0 —
D-100: Principle XI widens the scoring-only exception to a Claude Code/subscription
scorer and to any target, lets either scorer be the independent judge, and lets it
declare a loud gateway fallback for an outage, never for an isolation refusal; builder
routes and targets are unchanged. 2.22.0 —
D-098: Principle II narrowed; a test or check never spells out a third-party tool's
message. It keys on the tool's exit status, a documented machine-readable mode, or the
tool's own message asked for at test time and asserted to arrive verbatim. 2.21.0 —
D-082: Environment Constraints name the targets that can host the native merge
queue: organization-owned public, internal, or private under GitHub Enterprise
Cloud. Every existing eligibility cell and Principle XI's targets are unchanged. 2.20.0 —
D-081: Principle VIII moves the early output measurement to the factory. The
implementer is told the base, the write scope and the ceiling, is never given the
factory's CLI and never runs it as a stand-in, and skips a pre-269 prompt's
`ergane check output` step; D-062's other rules are unchanged. 2.19.0 —
D-080: Principle XI extends the standing Codex/subscription builder route to
the exact organization-owned public `bryantharpeorg/plate-solver`, on the
Operator's own pull requests and merged-only agent input; everything else in
D-077 is unchanged, and Ergane still requires private visibility. 2.18.0 —
D-078: Principle VIII separates the preferred assembled change size, repository
hard refusal and complete judge evidence limits, requires whole evidence or
pre-transport refusal, and preserves separate model-fit and activation proof.
2.17.0 —
D-077: Principle XI makes Codex/subscription a standing builder route for the
private Ergane target, budgeted by the verification ladder whatever model the
registry names. The model pin and the three-attempt trial of D-061 are retired,
a per-epic allowance becomes an opt-in cap, and the verification, landing,
owner and usage rules are unchanged. 2.16.0 —
D-068: approved bounded 237 local-serial/eight-VM qualification and accounting
successor under standing operational delegation, with unchanged acceptance and
live activation boundaries. 2.15.0 —
D-067: complete bounded parallel verification with raw outcome and lifecycle
proof, preserved historical fixtures and separate delivery authority. 2.14.0 —
D-066: one separately admitted finite 237 complete-input exception with actual
worker/run/candidate/invocation binding and no ordinary-policy expansion. 2.13.0 —
D-062: Principle VIII makes the size refusal an emergency safeguard rather than a
story budget; requires comfortable pre-dispatch decomposition, preserves required
tests and negative controls, and requires the factory-identical output/hygiene check
before the expensive suite and again before return. 2.12.0 — D-061: explicit
three-attempt Sol/xhigh subscription-builder exception for Ergane
with the dedicated factory owner and normal protected landing, without activation
by declaration or any gate/judge bypass. 2.11.0 —
D-060: Principle VIII's coupled diff-refusal and judge-input stopgap rises from
64 KiB to 96 KiB; the evidence/code obligation and pre-dispatch sizing rule remain,
and the planned independent-budget policy must supersede this coupling explicitly. 2.10.0 —
D-059: explicit private-target, tool-free subscription scoring with actual
agreement and no API-key fallback; producing-node and landing rules unchanged. 2.9.0 —
D-057: Principle XI separates runner identity from credential route, preserves
unknown account usage, retains the independent gateway judge and rollback, and
authorizes only the exact private non-landing PaperPelican cell. 2.8.0 —
D-055: Principle X added; a citation is resolved by the symbol it names, the line number
is a hint, and a symbol that cannot be found in the named file is refused rather than
guessed at. 2.7.0 —
D-054: Principle II narrowed; a test asserts on the difference a run made, never on
ambient host state, and where it must prove a run left no residue it captures the
matching state before the run and asserts on the set difference. 2.6.0 —
D-051: Principle IX added; a value that governs where work goes is read from the
declaration that owns it, never inferred from a checked-out branch, a working directory
or an inherited environment, and an absent declaration is refused rather than defaulted.
2.5.0 —
D-050: Principle VIII amended; the evidence it mandates is charged to a bounded 64 KiB
diff budget, and a story is sized for evidence and code together or split before
dispatch. 2.4.0 —
D-046: loop composition is declared data; environment-constraints wording amended to
say each target repo declares runtime, gates and loop composition in a committed
`factory.yaml`. 2.3.0 — D-037: Principle VIII added; acceptance criteria must be
provable from the diff alone, because the judge sees nothing else. 2.2.0 —
D-023/D-024: intent layer is Spec Kit feature specs; build order gains minimal 005
before 003; 003 is built by the factory against this repository, superseding the
never-self-target constraint; preamble updated to spend attribution. 2.1.0:
`python-telegram-bot` added to the approved-dependency roster, D-022. 2.0.0 — D-021:
Principle V redefined from budget enforcement to spend attribution; Principle I build
order updated — budget enforcement deferred to spec 004)
