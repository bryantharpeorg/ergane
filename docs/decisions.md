# Decision Log

Format: one entry per decision, newest last. Entries are immutable — supersede, don't edit.
Status: `given` = pre-decided constraint from the project brief; `decided` = settled in the design interview (2026-07-24).

---

## D-049 · The merge-queue precondition now covers ownership as well as visibility (decided)

Decided 2026-08-19, claimed at landing of spec `059-a-wired-repo-can-land` US3.
D-007 held that the merge queue is unavailable to this project on private
repositories under any plan it holds. The precondition that enforced that
decision originally checked only visibility (`_require_public`), which let a
user-owned public repository through to GitHub's opaque `422 Invalid rule
'merge_queue': ` and caused the operator to buy a GitHub Team plan on the
strength of a remedy that named a plan which does not cover merge queue for
private repositories.

1. **Owner type joins visibility as an eligibility property.** The rule now
   decides from `(is_in_organization, visibility)` together, before any ruleset
   call is issued. The positive cell is "organization-owned and public".

2. **The earlier remedy wording is withdrawn.** The previous text that told an
   operator to "move to a GitHub plan whose merge queue covers private
   repositories" has been replaced by wording that names GitHub Enterprise Cloud
   as the plan that covers merge queue for private repositories and states
   explicitly that GitHub Team does not. The word "Team" appears only as a
   negation.

3. **The eligibility matrix is documented and tested.** The module docstring
   quotes GitHub's documented availability sentence verbatim, and a four-cell
   parametrized test asserts the single named predicate matches the documented
   matrix. A change that contradicts the table fails a test.

---

## D-046 · Loop composition is declared data; environment-constraints wording amended (decided)

Decided 2026-08-17, claimed at landing of spec `023-composable-verification` US4.
The factory's environment-constraints wording stated that each target repo declares
"runtime and test/lint/typecheck commands". Once loops became composable, that
description was under-inclusive: a repo's `factory.yaml` now also declares its gate
names, verification-step order, retry-ladder caps, and whether a judge scores its
diffs. The declaration is data, not code: every step resolves to an already-registered
activity, every knob is typed and bounded, and every violation is refused at parse time.

1. **Loop configuration is declared, not inferred.** Schema v2 of `factory.yaml` adds
   `ladder:` and `verify:`; absent keys reproduce today's defaults exactly.
2. **The declaration is read once, at dispatch, from the operator clone.** The loop
   that runs is pinned in `EpicInput`; a node worktree's manifest rewrite cannot move
   it. Gate *commands* continue to be read from the worktree manifest, preserving the
   CI backstop that caught 020-US1's self-target hazard.
3. **Every verdict names the loop that granted it.** The resolved configuration is
   digested and recorded with each verification result, and the PR body's evidence
   line renders a human-readable summary. Two repos' PASSes under different declared
   loops are therefore distinguishable in both the store and the public record.

The constitution's environment-constraints line is amended accordingly:
"Each target repo declares runtime, gates and loop composition in a committed
`factory.yaml`" (was "runtime and test/lint/typecheck commands"). Constitution
version bumped from 2.3.0 to 2.4.0.

---

## D-045 · The sanctioned exception to "no human-written production code": explicit, visible, and counted (decided)

Decided 2026-08-17, claimed at landing of spec `035-operator-completion` US3.
D-024 and `CLAUDE.md` state that no production code in this repository is written
by a human. This decision records the one sanctioned exception: an operator may
finish what an agent could not, by hand, when the node's ladder is exhausted.
The exception is deliberately awkward to reach: it requires an explicit operator
command (`ergane build complete-node-externally`), a non-empty provenance string,
and a node whose ladder has run out of road. It is not reachable from ladder
exhaustion, recovery cycles, timeouts, or escalation expiry. The work still runs
through the normal gates, judge and merge queue; the operator supplies authorship,
not a verdict. Every accepted completion increments a durable, idempotent counter
keyed by (epic_id, node_id, branch, provenance), and the count surface reports the
total, the per-spec breakdown, an explicit zero when the hatch has never been used,
and states that zero is the target.

1. **No automatic path.** Nothing in the factory may invoke the completion signal
   except an explicit operator command. The four failure paths that must stay
   untouched are ladder exhaustion, recovery cycles, attempt timeouts, and
   escalation expiry (FR-003, SC-003).
2. **Provenance travels with the mechanism.** The verification record carries a
   non-null provenance column on the external-completion path; US1 shipped the
   record together with the signal so there was never a merge window in which
   human-written code landed with no marker.
3. **The count is idempotent and measured.** A repeat completion for the same
   (spec, node, branch, provenance) counts once; a corpus that never used the
   hatch answers 0 explicitly, distinguishable from a missing counter.

---

## D-044 · A `CHECKS_FAILED` recovery is a retry with evidence; re-enqueueing an identical tree requires an operator (decided)

Decided 2026-08-13, claimed at landing of spec `025-ci-red-recovery` US3.
The factory previously held that a `CHECKS_FAILED` rejection should silently
sync-and-re-enqueue: a recovery attempt that produced no tree change, or a sync
that merged in nothing, would pass through and burn a second CI run on bytes the
queue had already rejected. The new rule is that the enqueued commit is recorded
(`Landing.enqueued_tip`), and before any re-enqueue the rejected tip's tree is
compared with the tree about to be pushed. Identical trees escalate with choices
`[RETRY | KILL | PAUSE_EPIC]`; only an operator's `RETRY` judgment ("the red
was a flake") proceeds. A sync that merged in nothing is reported in the recovery
prompt so the agent reads the failure as its own content rather than as a stale
base.

1. **Tree identity, not commit identity.** The incident signature is two salvage
   or merge commits on top of a rejected tip while the tree stays byte-identical.
   A commit-sha comparison would silently pass the identical tree; the comparison
   is `git rev-parse <ref>^{tree}`.
2. **No new `QueueOutcome` or `LandingState` member.** Futility is routed through
   the existing landing escalation machinery, with `RETRY` given caller-side
   meaning: it completes the interrupted enqueue of the same recovery cycle rather
   than granting an additional cycle.
3. **No automatic retry of a required check.** The escalation exists precisely so
   a human makes the flake call; any retry loop near the queue's gate is
   forbidden by constitution II and this decision.

---

## D-043 · `ergane build reset` is the supported path after a terminated epic; archive, never delete (decided)

Decided 2026-08-13, claimed at landing of spec `028-epic-relaunch-reset` US3.
The factory previously held that an existing worktree is reused unconditionally
and its leavings are the operator's to hand-clean. The relaunch boundary now
verifies the recorded pin before trusting it: a stale pin triggers an archive-and
-rebuild, with the old node branch renamed to
`archive/factory/<epic>/<node>/<tip12>` instead of ever being deleted. The new
`ergane build reset <graph>` command is the supported path after a
`temporal workflow terminate`, committing any dirty state, removing worktree
directories, archiving branches, deleting sidecars, and reporting per-node
actions. It refuses to run while the epic's workflow reports RUNNING, treats a
NOT_FOUND workflow as "proceed", and treats an unreachable server as a transport
error.

1. **No ref is deleted.** The archive namespace uses a per-tip suffix so retry is
   idempotent and no plain `archive/factory/<epic>/<node>` ref collides with a
   suffixed one. This extends constitution VI across the relaunch boundary.
2. **The `temporal workflow terminate` bypass is deliberately not fixed here.**
   `terminate` skips the workflow's kill sequence; that is the related open
   finding `interpreter/cancel-bypasses-kill-sequence`. Reset exists precisely
   because that bypass leaves survivors; teaching reset to signal, cancel, or
   drive the workflow would widen this command beyond one cleanup read.
3. **No new dependency, activity, or workflow edit.** Reset reuses US1's
   `_archive_node` helper, the existing `describe()` guard pattern, and the
   `FACTORY_ROOT` env rule already used by activities.

---

## D-042 · The config gate judges a node's manifest by the worktree's candidate parser (decided)

Decided 2026-08-13, claimed at landing of spec `026-manifest-self-extension` US2.
`run_gates` resolves the node's `factory.yaml` through the worktree's own
`factory.verify.factory_yaml` CLI, run as a subprocess inside the worktree,
never by importing worktree code into the worker. A candidate acceptance yields
the gates to run; a candidate rejection yields the existing single
`CONFIG_ERROR` result carrying the candidate's message; a candidate that cannot
run falls back to the worker's imported parser, with both the worker message and
the cannot-run reason in the tail when the worker also refuses. This supersedes
the earlier "manifest judged by last-landed code" behaviour that caused the
020/us1 bootstrap deadlock.

1. **Subprocess, never import.** The worker must survive a broken candidate
   parser — syntax errors, crashes, hangs, and garbage output are ordinary failed
   attempts, not worker crashes. Reusing the `GateExecutor` seam was rejected
   because it merges stderr into stdout, and the protocol needs clean JSON on
   stdout with diagnostics on stderr.
2. **File-existence probe before any subprocess.** A worktree carries a
   candidate parser exactly when `factory/verify/factory_yaml.py` exists under it.
   Foreign repos and pre-CLI worktrees therefore pay no speculative `uv run` cost.
3. **Residual operational sequencing rule, not a constitutional rule.** The
   repository's own `factory.yaml` may gain a new top-level key only after the
   parser that accepts it has landed and the worker has been restarted on it.
   This is the same sequencing rule that got `landing_branch` into the live
   manifest (438cfd0) and is already documented at `factory.yaml:37-43`; it is
   deliberately not promoted into the constitution because the defect class has
   one occurrence and the code fix removes the deadlock.

---

## D-041 · Squash-merge titles must come from the PR title (decided)

Decided 2026-08-13, recorded at landing of spec `029-salvage-landing-grammar` US1.
A one-commit squash merge whose subject carries the PR title is the landing grammar's
assumption (D-034). GitHub's default `squash_merge_commit_title` is
`COMMIT_OR_PR_TITLE`, which titles the merge from the first commit and breaks that
assumption. Onboarding now gathers the repo's `squash_merge_commit_title` through the
REST repo endpoint (because `gh repo view --json` has no field for it) and fails the
`squash_title` finding unless the value is exactly `PR_TITLE`. An unreadable/absent
setting fails closed, matching the `factory_yaml` finding's precedent. The remedy is a
single call: `gh api -X PATCH repos/<owner_repo> -f squash_merge_commit_title=PR_TITLE`.
The landing reader's parse end (`_LANDING_RE`, `_HISTORICAL_LANDING_RE`) is unchanged;
salvage subjects remain refused, now proved against the verbatim PR #28 subject and its
epic-anchored twin.

1. **Repo-scoped setting, repo-scoped read.** `squash_merge_commit_title` lives on the
   repo object, not on branch rules. The new `GhClient.merge_settings(owner_repo)`
   reads `gh api repos/<owner_repo>`; `onboard_target_repo` extracts the value and
   passes it to `evaluate_repo`.
2. **No new model field.** `TargetRepoProfile.passed` is already the conjunction of its
   `findings`; the `squash_title` finding's detail carries the observed value and remedy,
   so the epic-start onboarding gate inherits the check with no new wiring.
3. **No new dependency, activity, or store.** The change reuses the existing `GhClient`
   boundary, the existing `_profile_from_gh_failure` path, and the existing `Finding`
   model.

---

## D-040 · The agent's `HOME` is the factory's per-node home, not the operator's (decided)

Decided 2026-08-12, recorded at landing of spec `018-agent-home-isolation` US3.
The adapter stopped inheriting the worker's `HOME` because that surface carried the
operator's Claude Code session state (`~/.claude.json`, projects, plugins) into every
agent child. The fix is not to deny the child a home, but to give it one the factory
owns.

1. **Per-node home under `FACTORY_ROOT`.** `factory.workgraph.adapter.home_path`
   returns `.factory/homes/<epic>/<node>`, keyed like the worktree and the pid file.
   The directory is created at attempt start; retries share one home, and concurrent
   nodes of one epic never share one. The home is passed to the child as `HOME`
   through `attempt_env`, built from `AttemptContext.home_path`; `HOME` is removed
   from `PASSTHROUGH_ENV`, so it is a constructed value, not an inherited one.

2. **Seeded from factory constants only.** The only value the factory writes into
   the home is git identity (`user.name`/`user.email` from the existing salvage
   constants). The CLI writes its own `.claude.json`, plugins, projects, sessions
   and backups from fresh defaults on a bare writable home, so the factory does not
   copy anything out of the operator's home.

3. **Boundary: this isolates what an agent loads, not what it can reach.** There is
   no filesystem sandbox; `--dangerously-skip-permissions` is unchanged; and an agent
   that goes looking can still read anything the worker user can read, including files
   outside its home. Filesystem confinement remains the open scope of
   `hardening/agent-sandbox`.

---

## D-039 · A scheduler pass failure is a notice, not an escalation (decided)

Decided 2026-08-11, recorded at landing of spec `031-scheduler-failure-notify` US2.
The 009/004 operator-channel precedent is that a fact to be told (manual
intervention, a question) uses a notice without buttons or deadline, while a
decision to be asked uses an escalation. A roadmap pass failure is the former:
the operator cannot retry or kill the scheduler from a Telegram button without
walking into Temporal, and no expiry sweep could choose a safe default. The
notice therefore carries the failure text verbatim and the consecutive count,
with no inline keyboard, no offered choice, and no response deadline. The durable
fact lives in the `roadmap_failures` record, written before any send is
attempted, so a down notifier loses only the message. The workflow execution
still ends FAILED in Temporal: the notice is best-effort, and a failure inside
the reporting path is logged and discarded so the pass's own exception remains
the recorded cause.

---

## D-038 · Attempt keys are bracketed per iteration, including across a parked question (decided)

Decided 2026-08-11, recorded at landing of spec `010-interpreter-bugfixes` US2. The
interpreter had three sites that minted a virtual attempt key; only the judge's
site in `_score_diff` used `try/finally`. The agent-key and recovery-key sites
called `_teardown` once per hand-enumerated exit path, so any raise on a path the
author missed leaked a 24-hour key and dropped the ledger row.

- The bracket is per-iteration of the `while True:` ladder, not around the loop:
  one mint, one teardown, one attempt. The three explicit teardowns in the agent
  path and the two in the recovery path were removed; the judge's existing
  bracket was left untouched.
- A parked question is non-terminal: the node stays `WAITING_OPERATOR` and the
  epic pauses, but the attempt that asked the question is finished. Its key is
  torn down before entering the long `wait_condition`, and the next attempt after
  an answer or expiry mints a fresh key. This keeps the ledger honest while leaving
  the worktree in place for the resumption.
- A bracketed teardown still lets the original exception propagate: the reaper
  records it as `KILLED`/`terminal_reason`, and cancellation remains distinct from
  failure (`except Exception`, not `BaseException`).

## D-037 · The `ergane` CLI supersedes the four legacy console scripts and their divergent exit-code tables (decided)

Decided 2026-08-10, recorded at landing of spec `019-operator-cli` US5. The four
legacy console scripts — `factory-epic`, `factory-roadmap`, `factory-doctor`,
`factory-usage` — were replaced by the single `ergane` front door. Two landed
contracts disagreed on exit codes: `specs/001-usage-tracking/contracts/cli.md`
said usage errors are `2` and a missing ledger is `3`, while
`specs/005-workgraph-interpreter/contracts/cli.md` said user errors are `1` and
transport is `2`. 005's scheme was only reachable by overriding argparse in every
CLI; 001's scheme is what argparse does by default, and it leaves `3` free for
transport. The unified contract is therefore:

- `0` — success, including empty-but-valid answers.
- `1` — operator-fixable error (bad spec, unknown epic, declined prompt).
- `2` — usage error, argparse's own unmodified code.
- `3` — a service the factory talks to did not answer (Temporal, proxy, ledger).
- `130` — `Ctrl-C`.

005's scoping clause that told operators to reach for the `temporal` binary for
signals is also superseded: `ergane build` and `ergane roadmap` carry typed
versions of `pause_epic`, `resume_epic`, `kill_epic`, `question_answered`,
`escalation_resolved`, `pause_roadmap`, `resume_roadmap` and `promote_spec`.
The landed contract files (`specs/001-usage-tracking/contracts/cli.md` and
`specs/005-workgraph-interpreter/contracts/cli.md`) keep their original text;
this entry records the supersession.

---

## D-036 · Landing attribution: declare the branch and read history honestly (decided)

Decided 2026-08-09, claimed at landing of spec `020-landing-attribution`. Two independent
defects had the same symptom: the reader that decides which spec work remains pointed at the
wrong branch *and* did not understand the merge commits git wrote before the factory owned the
merge queue.

1. **The landing branch is declared once.** `factory.yaml` gains an optional `landing_branch`
   key defaulting to `"main"` when absent, so no existing target repository is forced to change.
   `capture_base_ref`, `push_branch`, `land`/salvage fetch, `landed_command`, `_build_baseline`,
   and `drift_for_spec` all read this single declaration; worktree preparation and the roadmap's
   `CloneResult` keep reporting what the clone had checked out, because those are observations,
   not decisions.

2. **Pre-queue merges are read as history, not as observed attributions.** `landed_facts`
   recognizes `Merge branch 'factory/<epic_id>/<node_id>' into <branch>` in the same `git log`
   pass it already uses. The story key is inferred from the node id by upper-casing, which is
   valid only because the deriver sets `id=story_key.lower()` (factory/workgraph/derive.py:184).
   The fact carries its own `LandedKind.HISTORICAL` because collapsing it into `OBSERVED` would
   lie about provenance: the subject came from git, not from the attribution contract.

3. **This adds no writer.** The historical grammar is closed: exactly three commits in this
   repository's history use it, all from spec 006, and every landing since has gone through the
   merge queue. FR-005 is a reader that must understand history the factory already wrote; it
   does not create a second contract the factory will continue writing.

---

## D-001 · Intent layer: OpenSpec, vanilla grammar (given + decided)

OpenSpec is the system of record for intent. We will eventually fork its schema to add a
`workgraph.json` artifact that requires tasks + design, but **v1 parses vanilla OpenSpec** —
the user runs stock OpenSpec today, no customizations. Criteria parsing is fully mechanical
(no LLM): the parser keys on `## ADDED|MODIFIED|REMOVED|RENAMED Requirements` →
`### Requirement: <name>` (body must contain `SHALL`/`MUST`) → `#### Scenario: <desc>` →
`- **GIVEN|WHEN|THEN|AND**` bullets. `openspec change show <id> --json` is available as a
structured alternative.

## D-002 · Orchestration: Temporal, one generic WorkGraph interpreter (given)

Self-hosted Temporal. A single generic interpreter workflow executes a JSON DAG per epic.
Nodes carry spec refs, acceptance criteria, persona, budget, and dependency edges. No
codegen'd workflows — the interpreter reads graph data, keeping us on the right side of
Temporal determinism/versioning.

## D-003 · SDK language: Python (decided)

Interpreter, activities, criteria parser, and judge are Python. Rationale: the work is
overwhelmingly LLM-glue and text parsing; Temporal's Python SDK has a determinism-enforcing
workflow sandbox; activities shell out to `claude`/`git` anyway so worker performance is
not a differentiator. Alternatives considered: Go (best-tested SDK, worse LLM ergonomics),
TypeScript (one JS toolchain, weaker LLM tooling).

## D-004 · Repo layout: single Python monorepo, one `factory` package (decided)

This repo (`ergane`) **is the factory**. Layout: a single importable package `factory/`
with subpackages `workgraph/`, `activities/`, `budgets/`, `verify/`, `mergequeue/`,
`worker/`; plus `docs/`, `tests/`, and `personas.yaml` at the root. (The interview specced
flat top-level dirs; they live under one package so imports are `factory.budgets` rather
than a top-level `budgets` squatting on generic names.)

## D-005 · Package manager: uv (decided)

`uv` with a committed lockfile. Approved dependencies for component 1: `temporalio`,
`httpx`, `pyyaml`; dev: `pytest` (+ `pytest-asyncio` as part of the pytest stack for async
tests). Any further dependency requires explicit approval first.

## D-006 · Temporal deployment: local dev server, durable (decided)

Local: `temporal server start-dev --db-filename .temporal/dev.db` (SQLite persistence —
default start-dev is in-memory, a footgun). Namespace `factory`, task queue `workgraph`.
Docker-compose (server + postgres + UI) reserved for a later prod deployment.

## D-007 · Git host + merge mechanics: GitHub native merge queue (decided)

GitHub is the source-control and merge system. Target repos are **public**, which makes
GitHub's native merge queue available on any plan. Flow: on inner-loop pass, open PR →
`gh pr merge --auto` to enqueue → GitHub serializes, rebases (`gh-readonly-queue/...`),
re-runs required checks against the rebased tree, merges on green. Temporal's merge role
shrinks to: enqueue → await outcome → escalate (or route to `debugger`) on conflict/red.
Supersedes the earlier lean toward a custom Temporal-driven queue; a custom queue is only
revisited if a private-repo-on-Free target ever appears.

## D-008 · Judge placement: inner loop, pre-CI (decided)

The LLM-as-judge is part of the agent's inner verification loop, running in our sandbox
**before** any PR exists — alongside the deterministic gates (test/lint/typecheck).
Merge-queue required checks are **deterministic only**. Consequence: judge cost is bounded
to inner-loop attempts and never multiplied by merge-queue requeues/batch-bisection.

## D-009 · CI discovery: committed `factory.yaml` per target repo (decided)

Each target repo declares `runtime` (container image) and explicit `test` / `lint` /
`typecheck` commands in a committed `factory.yaml`. Deterministic beats auto-detection for
verifier gates.

## D-010 · First target: separate sample repo, never the factory itself (decided)

First E2E target is a separate, trivial, public sample coding repo (created when we reach
E2E; needs adding to session GitHub scope then). `ergane` stores the factory and stays out
of its own blast radius — no dogfooding until the loop is stable.

## D-011 · Escalation surface: Telegram with inline-button approvals (decided)

A single lightweight notifier service (long-polling, so no public webhook needed) sends
escalations as Telegram messages with `InlineKeyboardButton`s (`callback_data` e.g.
`bump:node-42`). Button presses arrive as `callback_query` updates and are translated into
Temporal signals that unblock the waiting node. Temporal Web UI is the operational
dashboard for now; a custom dashboard is deferred. Note: LiteLLM's native alerting speaks
Slack/webhook only — Telegram traffic always flows through our notifier.
(`python-telegram-bot` will be proposed as a dependency when the notifier is built —
not part of component 1.)

## D-012 · Routing: persona-first, model is an attribute (decided)

Nodes carry a `persona`, not a model tier. A registry (`personas.yaml`) resolves each
persona to `{agent, model, fallback, skill, permission scope, budget default, breach
policy, needs_worktree}`. `model_tier` survives only as a derived hint for cost-aware
fallback. Catalog v1 — six personas:

| persona | role | backing skill(s) | write scope |
|---|---|---|---|
| `architect` | design.md, interfaces, domain model | codebase-design, design-an-interface, domain-modeling | docs only |
| `implementer` | code from spec delta + tasks | implement, tdd | full worktree |
| `verifier` | run deterministic gates, parse criteria | none (deterministic) | read + run |
| `judge` | LLM-as-judge vs acceptance criteria | code-review | read-only |
| `debugger` | diagnose verify failures, drive retry | diagnosing-bugs | full worktree |
| `researcher` | gather docs/context | research, grill-with-docs | read + web |

"Reviewer" is folded into `judge`; no `spec-author` persona yet (specs are human-authored).
Model names in `personas.yaml` are placeholders the operator edits to their real LiteLLM
aliases — code never hardcodes a model.

## D-013 · Budget denomination: uniform dollars (decided)

All budgets are USD. LiteLLM only computes `spend` for priced models — Anthropic is priced
out of the box; local vLLM/Ollama report $0 unless priced. Therefore synthetic
`input_cost_per_token` / `output_cost_per_token` are registered in the proxy's
`model_list` for every local model, so one `max_budget` per key enforces uniformly.
Budget defaults live on the persona; overridable per node at dispatch.

## D-014 · Key lifecycle: one LiteLLM virtual key per node (given + decided)

Dispatch → `POST /key/generate` with `max_budget`, `key_alias = "<epic>:<node>"`,
`metadata = {node_id, epic_id, persona}`, `models` = persona's allowed models, `duration`
as a TTL backstop. Spend read via `GET /key/info`. Teardown → `POST /key/delete` +
ledger write. The LiteLLM **master key** is provided by the operator, lives only in the
worker host's env (`LITELLM_MASTER_KEY`), is read only inside activities, and never
appears in workflow state, activity payloads, or logs (Temporal persists those).
Validated assumption: the operator already routes Claude Code through this LiteLLM proxy
to Ollama and Anthropic in daily use (`ANTHROPIC_BASE_URL` + virtual key).

## D-015 · Breach policy: soft-warn 80% / salvage-always / per-persona kill-or-escalate (decided)

- **Soft-warn** (all personas): activity polls `/key/info` on its heartbeat (~30s); at 80%
  of `max_budget`, one Telegram warning; node continues.
- **Hard floor** (LiteLLM-enforced): at 100%, the proxy 400-blocks further spend
  (`ExceededTokenBudget`). The wrapper detects this in agent output, classifies the
  termination `BUDGET_BREACH` (distinct from `AGENT_ERROR`), SIGTERMs with 30s grace, and
  **always salvages** — commits whatever exists in the worktree to the node branch so no
  work is lost (Bernstein graveyard pattern).
- **Then per-persona policy:** `hard-kill` (verifier, judge, researcher — cheap work):
  node fails, notify only. `escalate` (implementer, debugger, architect — expensive work):
  Telegram buttons **[Bump +50% & resume] [Reroute cheaper] [Kill]** → Temporal signal;
  bump = `POST /key/update` with raised `max_budget`, resume in the same worktree.
  No response within 1h → kill (worktree already salvaged).

## D-016 · Budget alerts: poll, don't reconfigure the proxy (decided)

v1 relies purely on spend-polling via `/key/info`. No changes to the already-deployed
LiteLLM proxy's `general_settings` (webhook/Slack alerting) — fewer moving parts.
Proxy-side alerting may be revisited later.

## D-017 · Build order (given)

1. **Per-node budgets** — key issuance/teardown as Temporal activity middleware, breach
   policy, ledger. 2. **Verification gating** — verifier node type, criteria parser, judge
   rubric, retry-with-feedback, escalation. 3. **Merge queue** — last, most
   environment-dependent. Small vertical slices; every component gets tests before moving on.

## D-018 · Agent adapter: narrow, swappable, Bernstein-informed (given + decided)

Activity wrapper is agent-agnostic: inputs `(prompt, worktree, model config via env,
session id)`; immediate output is process outcome + termination classification only.
The **diff is read from the worktree** and **usage from the LiteLLM ledger** — never from
the adapter — so Claude Code can be swapped for pi.dev/OpenCode without touching
orchestration. Termination classes are a shared enum; exit-code/stream parsing is
per-adapter. One isolated git worktree per node; sandboxed containers.

## D-019 · Verification shape (for component 2; direction settled in interview)

Two-tier, per Bernstein: always-on deterministic gates first (exit-code-based, from
`factory.yaml`), bounded LLM judge second (verbatim retry feedback, hard retry cap,
cheap-tier model via `judge` persona). Anti-rubber-stamp: a non-no-op node whose diff is
empty fails verification regardless of gate output. Downstream edges unlock only on pass.

## D-020 · Factory development is spec-first via GitHub Spec Kit (decided)

The factory's own development uses GitHub Spec Kit: constitution in
`.specify/memory/constitution.md`, one spec per build-order component under
`specs/###-component-name/` (spec → plan → tasks → implement). The component-1
implementation scaffolded during the design session was reverted in favor of specs —
no implementation code exists until its spec's plan/tasks are approved. This does
**not** touch D-001: OpenSpec remains the runtime intent layer the factory consumes;
Spec Kit governs how the factory itself gets built.

## D-021 · Component 1 pivots to usage tracking; budget enforcement deferred (decided)

Supersedes the enforcement scope of D-013/D-015/D-016 (their design is preserved, not
discarded). The operator wants spend **tracked, not enforced**: per-node token detail
(input, output, cache read, cache write), rolled up by persona and epic, and
attributable to a piece of work (the node's OpenSpec requirement ref). Component 1 is
now `specs/001-usage-tracking/` — per-node virtual keys survive as the attribution
primitive but are minted **without** `max_budget`; polling is observability-only; the
SQLite ledger records token breakdowns and USD-when-priced. Caps, breach policy
(soft-warn / hard-kill / escalate), and the bump/reroute/kill escalation flow are
parked fully-designed in `specs/004-budget-enforcement/` (Status: Deferred,
unscheduled) with a reactivation checklist. Synthetic local-model pricing (D-013)
becomes optional until enforcement is reactivated. Constitution amended accordingly
(v2.0.0).

## D-022 · `python-telegram-bot` approved for the notifier (decided)

Approved during spec 002 clarification (2026-07-24) per constitution III. The Telegram
notifier (long-polling, inline-button escalations → Temporal signals, built with
component 2) uses `python-telegram-bot` rather than a hand-rolled Bot API client on
`httpx`. Constitution roster updated (v2.1.0).

## D-023 · Input grammar: Spec Kit feature specs replace OpenSpec deltas (decided)

Supersedes D-001's choice of intent format (the intent-layer *role* survives; the
grammar changes). The factory consumes Spec Kit feature specs
(`specs/<feature>/spec.md`) instead of vanilla OpenSpec change deltas. Rationale:
the factory's own development already speaks Spec Kit (D-020); one grammar for both
the factory and its targets removes a format boundary, and — decisive for D-024 —
makes Ergane's own `specs/` backlog directly parseable as factory input. The parser
keys on the Spec Kit template grammar (user stories with priorities, numbered
**Given/When/Then** acceptance scenarios, `FR-###` functional requirements); there
is no upstream CLI/JSON emitter, so the in-factory markdown parser is the sole
mechanical path, and Ergane's own specs double as real-world fixtures. Blast
radius: 002 US1 (parser, fixture corpus, `DeltaOperation`/rename machinery
removed), architecture §2, judge rubric's REMOVED-by-absence rule. Everything
downstream of the `CriteriaSet` normalization seam is untouched.

## D-024 · Self-hosting: Ergane builds itself after a minimal bootstrap (decided)

The end goal is stated: after a small hand-built kernel, Ergane is its own factory.
The bootstrap kernel — 001 usage tracking, 002 verification gating (amended per
D-023), and a minimal 005 WorkGraph interpreter — is built by a ralph loop (fresh
headless session per task, tasks.md checkboxes + git as the only durable state),
which is the hand-cranked prototype of the node loop the factory industrializes.
First self-hosted epic: `specs/003-merge-queue/`, dispatched by the factory against
this repository, with the human operator acting as the merge queue until 003 itself
lands. Crossover milestone: a verified 003 branch with zero human-written code.
Supersedes the "factory never operates on its own repository" constraint and the
D-017 build order: (1) 001 ✅ → (2) 002 → (3) minimal 005 → (4) 003 via the factory.
Constitution amended (v2.2.0).

## D-025 · The DAG is compiled from the spec: `## Work Graph`, plus two config fields (decided)

Settled during spec 005 clarification. Three additive surfaces, no forks and no new
dependencies.

**`## Work Graph` — an additive grammar extension, not a template fork.** D-002's
`workgraph.json` is never hand-authored and never inferred: the epic's own spec
carries an optional `## Work Graph` section whose first fenced YAML block declares,
per user story, `depends_on` (story ids), `implements` (FR keys), and an optional
`timeout` override. `factory-epic derive` compiles that section into
`workgraph.json` — one node per story (D-023's granularity), node id = lowercased
story key, `requirement_keys` = the story key plus its `implements` FRs, edges from
`depends_on`. Derivation is a pure function (spec text in, `WorkGraph` out) and
cross-validates against the same `load_criteria` parser the verifier uses: every
story needs a declaration and vice versa, every `implements` key must be an FR the
spec declares, every `depends_on` must be a declared story, and the graph must be
acyclic — any violation names the offending story and emits nothing. Rationale:
dependency order between stories is authoring knowledge that only the spec's author
holds; it is *not* mechanically recoverable from prose, and guessing it is exactly
the LLM-in-the-orchestrator that principle IV forbids. Forking
`.specify/templates/` to add the section was explicitly refused — the operator stays
on the upstream Spec Kit upgrade path, and a spec missing the section fails
validation rather than the template enforcing it. The compiled artifact stays
inspectable and diffable next to the spec it came from; specs without the section
remain valid Spec Kit specs that simply cannot be dispatched yet.

**Persona `timeout` (`personas.yaml`).** An attempt's wall-clock bound is an
operator-editable registry value (principle VII), not a constant in code: an
optional positive integer of seconds, forbidden on `agent: none` personas the same
way `model` is. Resolution is persona-first at dispatch — a node's `## Work Graph`
override wins when declared, else the registry — and a producing node whose persona
resolves no timeout fails WorkGraph validation at epic start, before any key is
issued. Deliberately *not* resolved at derive time, which would bake registry values
into a compiled artifact that goes stale the moment the operator edits the registry.

**`factory.yaml` `standards` (schema stays v1).** A target repo may name one
committed standards document (Ergane's own points at
`.specify/memory/constitution.md`); prompt assembly then carries a read-and-obey
directive naming the path, and `prepare_worktree` fails the dispatch loudly if a
declared file is absent from the worktree. It lives in `factory.yaml` because
standards are a property of the *repo*, not of who works on it, and because a
committed file is adapter-agnostic — no reliance on `CLAUDE.md` auto-loading. The
path is referenced rather than inlined: the agent reads it in-worktree, and the
prompt never drifts from the document the gates see.

## D-026 · `key_alias` carries the persona; one judge key per scoring job (decided)

2026-08-05, from the operator-side review of ralph run 3. Component 1's alias
becomes `{epic}:{node}:{attempt}:{persona}` — persona is key *identity*, not
metadata. The defect was live-only: 005 mints the judge's key inside the
implementer's still-open bracket (the implementer's termination isn't known until
verification ends), LiteLLM refuses a duplicate alias while its key lives, and
the ledger upserts on the alias. A persona-blind alias therefore failed the mint
on every scored node — and had the ordering differed, the judge's teardown would
have silently overwritten the implementer's ledger row (SC-003 corrupted rather
than broken). Same decision, same unit: the judge's parse re-asks are retries of
one scoring job, so `_judge` mints one key for the whole job instead of one per
re-ask — one bracket, one ledger row per scoring. The interpreter suite's fake
proxy now enforces live-alias uniqueness so the guarantee is structural rather
than scripted; the ledger schema is unchanged (the alias is opaque TEXT).

## D-027 · "The attempt's work" is worktree-vs-base-ref, not worktree-vs-HEAD (decided)

2026-08-05, from the first live epic smoke. 002's R7 defined the diff the judge
scores — and the output check's "did the node do work" — as worktree-vs-HEAD,
deliberately: the design assumed the agent leaves its work uncommitted and the
salvage commit lands after verification. 005's FR-012 prompt then handed the
agent the inner ralph contract, which says commit as you go — and Claude Code
does. Live consequence: the committed implementation vanished from the judge's
diff (HEAD had moved with it), the only visible "work" was the gate run's
`__pycache__`, and the judge — correctly, on what it was shown — failed a node
whose gate was green. The same HEAD definition also let a fully-committed
attempt read as "no work" and let committed out-of-scope changes evade the
write-scope check. `worktree.diff` and `diffcheck.check_output` now take the
prepared worktree's `base_ref` (the node's branch point) and measure everything
since it: committed, staged and untracked alike. Ignored files still stay out —
a target repo's `.gitignore` is what keeps generated noise from the judge, and
the smoke's scratch repo now carries one like any real repo.

## D-028 · The landing's outcome lives in workflow state; reconciliation is polling-only (decided)

2026-08-06, settling US1 of the merge-queue epic (spec `specs/003-merge-queue/`). Four
decisions landed together because they are one posture — GitHub's queue is the source of
truth, and the factory only reads it:

1. **No landing store.** A landing's history (`outcomes`, `enqueued_at`, `recovery_cycles`,
   PR identity) is workflow state on its `Landing`, read back through the workflow's query
   surface. Rationale: the poll already reads GitHub; a SQLite landing table would duplicate
   that read with its own consistency problem, and unlike the verification evidence store
   (§6.1) there is no evidence to preserve — the queue history is GitHub's, not ours. A
   store becomes worth it only if US3's preflight or a future operations UI needs offline
   facts, and that is a new requirement, not this one.
2. **`depends_on_merged` grammar extension (FR-009).** A node can now declare it waits for
   a sibling to *merge* (not merely pass) via a second dependency edge set, so verified-but-
   unlanded work never unlocks a dependent. The existing `depends_on` (pass-based) set stays
   valid; the two sets are checked for overlap, and cycles run through their union. Existing
   graphs without the new field parse unchanged.
3. **Polling-only outcome observation.** No webhook, no `check_suite` event subscription
   (the D-011 no-public-endpoint posture again). The poll/classify loop is a pure function
   of the PR's current state, so a late landing reconciles as `MERGED` rather than being
   re-read as closed or dequeued, and classification is replay-identical under Temporal
   (SC-001).
4. **`LandingConfig` knobs.** The operator's landing surface is one config field on
   `EpicInput`: `merge_method` (passed verbatim to `gh pr merge --auto --<method>`),
   `poll_interval_s`, `stall_after_s` (SC-002's bound), `max_recovery_cycles` (FR-006).
   None of these is a constant buried in the workflow.

The interpreter's landing phase, the classifier, and the four landing activities are
exercised under time skipping and against a `FakeGh`; a `@pytest.mark.live_merge` smoke
drives one real branch through the sample repo's queue behind `FACTORY_SAMPLE_REPO` so a
broken queue assumption surfaces at run time, not at 3am.

## D-029 · Usage observation rides the agent heartbeat; visibility moves to the CLI (decided)

Decided 2026-08-06/07 (Bryan), recorded at landing per 006's T001. The interpreter's
per-30s `wait_condition` timeout + `poll_usage` loop cost ~11 history events per
interval (~1,320/hour/attempt) to keep a spend figure whose only consumer was the
teardown fallback. The trade was whether to keep any figure between polls at all.

1. **The heartbeat carries observation.** The adapter's monitor loop already beats
   every second for liveness; it gains a bounded usage read on the old `poll_interval_s`
   cadence and carries the newest `UsageSnapshot` as heartbeat *details* — mutable
   server state, zero history events. A failed read leaves the previous snapshot and
   never kills the beat: liveness and spend share a channel, and spend must not be able
   to kill liveness.
2. **Three delivery paths to teardown, each tested for a non-NULL spend.** Normal
   completion on `AdapterResult.last_snapshot`; timeout via
   `TimeoutError.last_heartbeat_details` off the caught `ActivityError`; kill by
   **return-on-cancel** (operator decision 2026-08-06, superseding the plan's first
   draft): the adapter catches cancellation and *returns* a KILLED `AdapterResult`
   carrying the snapshot, because reading heartbeat details off a cancelled activity's
   error is unverified in the installed SDK. A NULL spend row now means "never
   measured", a strictly stronger claim than the polling loop could make.
3. **Mid-attempt visibility moves to the CLI (decided 2026-08-07, after the judge
   failed a green-gated attempt on exactly this).** Deleting the poll deleted the only
   mid-attempt spend surface; the replacement must not reintroduce history events, and
   the workflow cannot read its own activity's heartbeat (`workflow.info()` has no
   pending-activity accessor in the installed SDK). `factory-epic status` reads
   `describe()`'s pending-activity heartbeat details — a client-side RPC, no history
   event — and renders live spend as a sibling of the query document, never merged
   into it.

## D-030 · The fan-out cap is `max_concurrent_nodes` on `EpicInput`, supplied at `factory-epic start` (decided)

Decided 2026-08-07 (Bryan), recorded at epic 007's US5 landing. The scheduler
widens from one node at a time to N behind an operator-set cap, and two naming
questions had to be settled before the field landed.

1. **`max_concurrent_nodes`, not `max_workers`.** "Worker" already names the
   Temporal worker *process* — the host process that polls a task queue and runs
   activities — so a `max_workers` knob would collide with that established
   meaning and read as "how many worker processes." The thing being bounded is
   the count of in-flight `_run_node` tasks inside one workflow execution, which
   are nodes of the work graph, so the name says what it counts. The cap sits
   above the worker process, not beside it: one worker runs N concurrent node
   tasks through the SDK's deterministic event loop.
2. **On `EpicInput`, not in `factory.yaml`.** `factory.yaml` is a property of the
   *target repo* — its runtime image, its gates, its standards file — and the
   number of agents a host can carry is a property of the *host*, not of the repo
   being built. Putting host capacity in `factory.yaml` would make the same repo
   dispatch differently from two hosts, and would couple a deployment fact to a
   file the target repo owns. `EpicInput` is the epic's dispatch argument, supplied
   per `factory-epic start`, so the operator who knows the host sets the cap when
   they start the epic — and an epic moved to a bigger host is restarted with a
   bigger cap, not re-derived.

The cap defaults to `1`, which is what makes fan-out opt-in (SC-002): an epic that
does not name the flag runs exactly as the sequential loop did, and the existing
suite is green against the default. It is validated in the CLI (positive integer;
`0` and negatives rejected, never coerced) and again in the workflow, because
`EpicInput` can be constructed without the CLI. The fleet-visibility story (US5)
is a consequence, not a separate mechanism: `epic_status` was already a per-node
document, so the renderer's only widening was attributing each pending
`run_agent_attempt`'s heartbeat to the node its `activity_id` names rather than to
"the" running node — the cap is what makes several of those pending at once.

## D-031 · 009 supersedes D-002's "one workflow" — the roadmap scheduler is the factory's second workflow type (decided)

Decided 2026-08-07 (Bryan), recorded at epic 009's US3 landing. D-002 named a
single generic WorkGraph interpreter the factory's one workflow; 009 adds the
roadmap scheduler, so the factory now has two workflow types and D-002's "one"
no longer holds. The decision to record is the supersession itself, and the
two naming questions it settles.

1. **D-002 is superseded on the count, not the architecture.** The epic remains
   the unit of work and `EpicWorkflow` remains the generic interpreter D-002
   specified — `RoadmapWorkflow` dispatches dispatchable specs *as* child
   `EpicWorkflow` runs, ABANDON on parent close (SC-004), so the roadmap is a
   scheduler one level above the interpreter, not a replacement for it. D-002's
   "one generic WorkGraph interpreter" is still true of the epic; what changed is
   that it is no longer the only workflow type. The worker registers both names
   (`WORKFLOWS = [EpicWorkflow, RoadmapWorkflow]`) because Temporal dispatches by
   name over the one queue.
2. **The bound is `max_concurrent_epics`, not `max_workers` or `max_requests`.**
   "Worker" names the Temporal worker *process* (D-030's precedent one level
   down), so a `max_workers` knob collides with that meaning. "Request" is the
   D-021 trap — children are *dispatches*/*children*, never *requests* — and the
   knob never branches on `cost` or `tokens`. The thing bounded is the count of
   in-flight child epics, so the name says what it counts. It defaults to `1`
   (fan-out is opt-in), is validated in the workflow (a positive integer; `0`,
   negatives, and bools rejected, never coerced), and rides the carry-over across
   continue-as-new.

Continue-as-new (FR-007) fires at quiescence — zero children open, after a child
concluded this run — carrying the run's state in an explicit `RoadmapCarryOver`
input (landed, parked, promotions, paused, the bound). The boundary is safe only
at that moment: no completion event can be lost across it because no child is in
flight, and the new run restores the carry-over and re-reads everything else —
which is what makes "a restart re-reads the world and does not double-dispatch"
true for free. The operator surface (FR-008) models the epic's one level up:
`pause_roadmap` parks dispatch between epics (the in-flight child finishes),
`resume_roadmap` releases it, `promote_spec` treats a named draft as ready on the
next pass (the file remains the authority of record; the signal covers the gap
until its next edit), and `roadmap_status` reports every spec's state, the
running child, parked findings, the pause flag, attested-vs-observed landings
(`landed_kind`/`satisfied_as`, FR-003's two kinds), and the bound in force.
Terminating the roadmap never terminates a child in flight (`parent_close_policy`
ABANDON, SC-004) — the child survives and finishes under its own contract.

## D-032 · The operator-question channel: a free-text sibling to the button escalation (decided)

Decided 2026-08-06 (Bryan), recorded at epic 008's US2 landing. Escalations
(§9) are button presses — a small fixed enum (`RETRY`/`KILL`/`PAUSE_EPIC`)
that cannot carry free text. When an agent's final message ends in a
`## OPERATOR QUESTION` marker it is asking something a button cannot answer,
so a **sibling channel** carries the question out and the free-text reply back.
The two were the two live shapes: send the question as a Telegram message and
answer into the *next* attempt's prompt (v0 — US1+US2), or keep the asking
attempt alive and ferry the answer back into the same process (v1 — US3).

1. **v0 first; v1 explicitly deferred behind it.** The bridge, the expiry
   semantics, and the retry-feedback prompt slot all exist, so v0 is nearly pure
   reuse; the ferry adds adapter machinery whose value depends on how often
   questions actually occur — a frequency nobody has measured yet, one live
   occurrence in. A fresh dispatch carrying the answer recovers everything
   except warm process context, and warm context is worth paying for only if
   questions turn out to be common. US3 is the optional v1 optimization,
   sequenced behind 006-US1's monitor-loop changes so the two features edit the
   adapter's loop sequentially.
2. **A sibling `questions` table, not the `escalations` table.** The
   escalations `resolution` is CHECK-pinned to `RETRY`/`KILL`/`PAUSE_EPIC`/
   `EXPIRED`; a free-text answer has nowhere to live in a pinned enum, which is
   the whole reason the sibling table exists. The two channels share the
   bridge's discipline (row-before-send, signal-before-resolve, expire as the
   backstop) and never touch each other's table.
3. **Routing by message id, never by recency (FR-008).** A free-text reply threads
   back to the question by the Telegram `reply_to_message_id` the send returned,
   not to the most recent open question. With two questions open, recency would
   route a reply to the wrong one regardless of the thread; the message id is
   the one fact about a question that can only be known after Telegram accepts
   it, and it is the reply-routing key.

The answer reaches the next attempt verbatim under a dedicated `## Operator
answer` prompt section, distinct from the `## Prior attempt evidence` the marker
rode in on, and an answered question costs **no ladder slot**: the QUESTION
attempt breaks the ladder loop before appending to `record.history`, so
`_attempts_spent` excludes it — the next attempt is the same attempt number,
now carrying the answer. An unanswered question expires (default 8h) and is
reclassified as a burned FAIL that *does* consume a slot, so the node un-parks
and the epic finishes without operator action (SC-003).

## D-033 · One hole in FR-012 — the QUESTION marker parks, never grades (decided)

Decided 2026-08-07 (Bryan), recorded at epic 008's US2 landing (FR-010). D-018
keeps `AdapterResult` narrow and FR-012 forbids any agent-reported signal from
reaching node state — the rule that stops an agent from grading itself, and the
reason `transcript_path` is documented as "evidence, never an input to a
decision." A question marker read out of the agent's final message **is** an
agent-authored signal reaching state, and this decision does not pretend
otherwise: it amends the rule with the narrowest possible hole rather than
routing around it.

1. **Exactly one signal exists, with exactly one effect.** The `## OPERATOR
   QUESTION` marker is the one agent-authored signal that may reach node state,
   and its only possible effect is to park the node `WAITING_OPERATOR` and page
   the operator. It can never produce, influence, or substitute for a verdict:
   gates and judge are not consulted for a QUESTION attempt because there is
   nothing to grade, and a marker on an attempt that *also* claims completion
   changes nothing about how that completion is judged.
2. **The distinction that keeps the rule's purpose intact.** FR-012 exists to
   stop agents from awarding themselves outcomes, and "I cannot proceed without
   the operator" awards nothing — it is the one statement whose truth the
   speaker is the sole authority on. The hole is scoped to that statement and
   nothing wider: park-only, never a verdict.

See spec 008 § "Decision: one hole in FR-012" for the surfaced reasoning; this
entry claims the D-number at landing, as 008's spec said it would ("this spec
claims two entries at landing: the channel itself, and the FR-012 amendment").

## D-034 · The roadmap reconciles instead of ignoring: delta derivation supersedes hand-authored remainder graphs (decided)

Decided 2026-08-08, recorded at epic 016-delta-derivation US4 landing. The
007 and 009 splits were continued by hand-trimming remainder `workgraph.json`
files (2026-08-07), twice violating D-025's rule that a workgraph is never
hand-authored. US2's `derive_delta` already computed the remainder from git
facts and pinned fingerprints; US4 closes the loop by making the roadmap use it
universally. The decision to record is the supersession itself.

1. **Hand-trimmed remainder graphs are retired from the runbook.** The two
   2026-08-07 remainder files remain banked as fixtures (`tests/fixtures/remainders/`,
   commit `8d57b86`) so SC-002 can replay them as ground truth, but no operator
   step ever trims a remainder again. The roadmap and the `factory-epic` CLI both
   derive through the same delta path; a re-readied partially-landed spec
   dispatches its computed remainder, and an amended landed spec dispatches only
   its delta.

2. **Attribution is a two-ended contract.** The landing squash subject is
   rendered by `factory.mergequeue.messages.pr_title` as
   `<epic_id>/<node_id>: <story title>`; GitHub appends `(#<pr>)`, and
   `factory.workgraph.landed._LANDING_RE` parses the same shape. The renderer
   and the reader are the two ends of one contract — a change to either side
   must change both, and the regex anchors on `epic_id` so commits from other
   epics do not leak into a spec's baseline.

3. **No store and no new dependency.** Landed facts, pinned fingerprints, and
   deltas are computed from git and the corpus on demand, every time. Drift is
   a read-only signal (`amended`) rendered by `compute_readiness`; the workflow
   reads it through the `drift_for_spec` activity because workflow code never
   shells git (constitution IV). The existing `DeriveInput` already carried
   `target_repo`, so `derive_spec` needed no new argument — only a new baseline
   read inside the activity.

---

## D-035 · Detection is durable, remediation is work: the factory-doctor ledger (decided)

Decided 2026-08-07 (Bryan), recorded at epic 015-factory-doctor landing. The
2026-08-07 audit produced 27 findings on a review page that scrolls out of
memory; the doctor gives them a durable home and a mechanical path into the
factory's own build order. The decision is the five calls from spec 015 §
"Decision: detection is durable, remediation is work".

1. **The ledger is the durable home of triage.** Findings live in
   `.factory/doctor.db` with identity, recurrence, and status, not in chat
   artifacts or runbook memory.

2. **The doctor is CLI verbs, not a workflow type.** A scheduled `check` may
   arrive later, but the core surface (`report`, `list`, `resolve`, `check`,
   `promote`) needs no long-lived process to be useful.

3. **Probes detect; they never remediate.** An orphaned key is deleted by an
   operator or by an epic the finding becomes — a diagnostic tool that mutates
   the system under diagnosis becomes a disease. This is enforced structurally:
   the `factory/doctor/` package imports no key-revocation, worktree-removal,
   or process-control surfaces.

4. **Promotion writes `draft` and stops.** The deriver guarantees the scaffold's
   structure before anything is renamed into place; a human owns the prose and
   the readiness flip. The loop closes through the roadmap grammar: a promoted
   finding whose spec attests `state: landed` resolves automatically on the
   next doctor invocation, and a re-report afterward files as `regressed`.

5. **Severity and status are closed sets; category is open.** Recurrence
   arithmetic and exit codes compute over severity and status, so they are
   grammar. Categories are open taxonomy; refusing a new taxonomy word would
   make the ledger resist exactly the findings it exists to collect.

---

## D-036 · A scheduler that dies says so: roadmap failure reporting is evidence-first and throttled (decided)

Decided 2026-08-09 (Bryan), recorded at epic 021-roadmap-operability US4 landing.
A roadmap run that raises inside its scheduling loop must reach the operator
through the existing notification surface, carrying the failure text verbatim and
the count of consecutive failures, without one message per failure (FR-009); a
successful pass resets the count and reports recovery. The failure must be
recorded durably regardless of whether the notification was delivered (FR-010).

1. **The boundary catches what the loop cannot.** `RoadmapWorkflow.run` wraps the
   scheduler body in a try/except that records the failure and pages the operator
   before re-raising. This covers failures the run can observe; it does not cover
   continue-as-new, termination, or worker death, which remain the heartbeat's job.

2. **The count lives in the evidence store, not workflow state.** Consecutive
   failures are keyed by roadmap workflow id in the verification store so they
   survive workflow restarts and continue-as-new. A different failure text resets
   the count to one; a successful run resets it to zero.

3. **Notifications are throttled, not batched.** The first failure always pages;
   subsequent identical failures page only when the count is a multiple of three,
   so the operator receives a message carrying the current count rather than one
   message per failure.

4. **The row is written before the send is attempted.** `record_roadmap_failure`
   inserts an escalation row and updates the count before `send_escalation` is
   called. A notifier that is down loses the message but not the fact. The same
   `escalation_id` is handed to `send_escalation` so production does not create
   duplicate rows.

5. **A notifier failure is not retried on the roadmap path.** The run-boundary
   notification uses a single-attempt retry policy. Delivery failures are data,
   not errors: the workflow records the fact and raises the original scheduler
   exception, leaving the next scheduling decision to the operator rather than
   stalling on the notifier.

6. **No credential reaches the failure surface.** The failure text is derived
   only from the exception; the escalation carries no token, chat id, or key.

## D-037 · The judge sees the diff and nothing else: acceptance criteria must be provable from it (decided)

Decided 2026-08-13 (Bryan), recorded after 027-gate-suite-fake-time US2 failed two
attempts on criteria no diff can satisfy. Promoted to Principle VIII; the ledger key
is `verify/criteria-that-reach-outside-the-diff-are-unjudgeable`.

The judge receives the story's diff and the criteria snapshot. It does not receive the
base tree, the commit message, the implementer's terminal, or the running system. A
criterion that asks about anything else is unprovable by construction, and the failure
mode is the expensive one: correct, complete work is rejected, and every retry is spent
re-proving something that cannot be proven.

1. **Four exhibits, three of them costly.** 038's US1 was rewritten mid-epic after the
   judge demanded fixture files that had deliberately been landed to the base branch
   (they could not appear in the diff), then failed a criterion phrased about
   pre-existing base state. 027/US2 then failed twice: S1 required the attribution to
   appear "in the commit message"; S3 required a mutation to be made, observed red, and
   **reverted** — the revert erases the only evidence it happened. Gates passed both
   times. The judge was right each time; the specs were wrong.

2. **The obligation sits with the spec author, not the agent.** An implementer handed an
   unsatisfiable criterion cannot recover, and the retry ladder converts that into three
   attempts and an escalation. Refinement is where this is caught, which is why the rule
   is normative rather than advisory.

3. **Runtime evidence becomes a committed artifact.** Where a story genuinely needs a
   measured duration, a red-then-green mutation transcript, or a suite total, the story
   commits that evidence as text the diff carries, with tool output pasted rather than
   described. This keeps the operator's ability to demand real measurement without
   asking the judge to see a terminal.

4. **Criteria snapshot once per epic (D-033's neighbour).** A spec edit cannot rescue a
   running epic — the criteria were snapshotted at dispatch. An unsatisfiable criterion
   discovered mid-flight therefore costs a kill and a relaunch, not an edit, which is
   the second reason the check belongs at refinement time.

---

## D-045 · Test-time isolation from the live evidence store is enforced, not conventional (decided)

Decided 2026-08-13, claimed at landing of spec `030-test-suite-store-isolation` US2.
The suite previously relied on per-file fixtures to keep test writes out of the live
`.factory/verification.db`. That convention decayed three times, and the measurement
was fresh `roadmap_failures` rows in the live store from a run whose operator believed it
was isolated. The boundary now lives in two places: a session-scoped autouse fixture in
`tests/conftest.py` that redirects `FACTORY_ROOT`, `FACTORY_VERIFICATION_DB_PATH`, and
`FACTORY_LEDGER_PATH` into pytest's tmp base before any test body runs, and a guard in
`factory/verify/store.py::connect()` that refuses to construct a store outside the tmp
tree while `PYTEST_CURRENT_TEST` is present.

1. **The fixture is the convention; the guard is the enforcement.** The fixture can be
   weakened by a future edit and bypassed with `delenv`. The guard cannot, because it
   sits at the single choke point every evidence-store writer already routes through.

2. **The guard fires before any filesystem side effect.** `connect()` previously called
   `mkdir(parents=True)` before `sqlite3.connect`; the refusal now happens before both.
   A refused call leaves no directory and no database file.

3. **One explicit operator-set door stays open.** `FACTORY_EVIDENCE_STORE_ALLOW_REAL` is
   the only way a test process may open a real shared store. `tests/test_live_notify.py`
   sets it when the operator supplies `LIVE_NOTIFY_DB_PATH`, so the sanctioned live
   smoke against a shared bridge store keeps working by deliberate action, never by
   accident.

4. **Production is byte-identical to the pre-guard behavior.** The sentinel
   `PYTEST_CURRENT_TEST` is never set in production (the worker, the notify service, the
   CLI), so those paths never meet the guard, see no new error message, and perform no
   new I/O.

5. **No new dependency, activity, or schema change.** The guard uses `tempfile`, `os`,
   and the existing `PYTEST_CURRENT_TEST` sentinel; the store's contract and callers are
   unchanged. The finding key is `hardening/test-suite-writes-to-the-live-evidence-store`.

## D-046 · The forge is an adapter, and GitHub is the reference implementation (decided)

Decided 2026-08-16 by the operator, on the observation that clients will run Ergane
against Azure DevOps and other forges, not only GitHub. This entry records the
direction; the spec that implements it is `049-forge-seam`.

Today GitHub is not a dependency, it is an assumption. `EpicWorkflow._onboard_target`
is a structural gate at every epic start, and the judgment behind it,
`mergequeue/onboard.py::evaluate_repo`, is written in GitHub's own vocabulary: the
repository must be **public**, a **merge queue** must be enabled on the default
branch, `squash_merge_commit_title` must be `PR_TITLE`, and every declared gate must
appear as a **required status check**. A target repository on a forge that has no
merge queue, no repository visibility in that sense, and no such setting cannot pass
a gate whose questions do not apply to it — not because it is unready, but because
the questions are the wrong ones.

The coupling is concentrated rather than diffuse, which is what makes this tractable:
ten non-test modules touch a GitHub concept, and three of them carry most of it —
`mergequeue/gh.py`, `mergequeue/wiring.py`, and `activities/merge_activities.py`.
`mergequeue/onboard.py` holds the judgment. The remaining six touch it two to four
times each.

1. **The shape is 041's, deliberately.** `041-escalation-workflow` US1 landed a
   transport adapter with Telegram as its reference implementation: two operations, a
   registry keyed by name, and settling kept on the factory's side of the seam. The
   forge seam is the same move against a different boundary, and reusing the shape is
   cheaper than inventing a second one — the registry, the config key, and the
   "reference implementation, not the only one" framing are all already precedented.

2. **The workflow already depends on an abstraction; the activities do not.**
   `EpicWorkflow` consumes `TargetRepoProfile.passed` and its findings, never a
   GitHub fact, so no workflow change is implied. The leak is at activity and CLI
   level — `gh pr create`, `gh pr merge --auto`, `gh pr view`, the rulesets API — and
   that is where the seam belongs.

3. **`evaluate_repo`'s questions must become forge-neutral, and this is the hard
   part.** "Is the merge queue enabled" is a GitHub question; "does the forge gate
   merges on named checks, and are the declared gates among them" is the question
   underneath it. Renaming without re-asking would move the coupling rather than
   remove it.

4. **GitHub stays the reference implementation and keeps working unchanged.** A
   seam that requires re-provisioning this repository — whose own landing path is
   `gh pr merge --auto` onto a real merge queue — is a failed seam. Byte-identical
   behaviour for a GitHub target is an acceptance condition, not an aspiration.

5. **Nothing landed is reverted.** `034-ergane-init` US3 landed `--wire` against
   GitHub's rulesets API on this same day. It becomes the GitHub implementation of a
   wiring operation rather than a mistake — the seam is drawn around it, not through
   it.
---

## D-047 · The environment overrides the declaration: `LITELLM_*` win over `config.toml` (decided)

Decided 2026-08-16, claimed at landing of spec `048-declared-control-plane` US1.
`ergane install` has written `~/.config/ergane/config.toml` since 033, and until this
story no code on the dispatch path read it: `LiteLLMClient.from_env` took
`LITELLM_PROXY_URL` and `LITELLM_MASTER_KEY` straight from `os.environ`, so an
operator who completed the interview was told a variable the interview never
mentioned was not set, about an endpoint they had just declared. The two are now
joined by one resolver, `factory/controlplane/resolve.py`, and the direction of the
join is this entry.

1. **The environment wins; the declaration is the fallback.** Where both sources
   speak, `LITELLM_PROXY_URL` and `LITELLM_MASTER_KEY` decide, and the config file is
   not opened at all for a value an override already supplied.

2. **Why that direction, and not the other one.** This repository's own worker runs
   from an environment loaded by `scripts/ergane-env.sh`, with no control-plane config
   behind it. A change that required re-provisioning the machine the factory is built
   on in order to keep building would be a failed change, not a migration. The
   override direction is what makes the first consequence of joining the two sources
   "nothing on this host moves".

3. **It is revisitable, and inverting it is a story.** Once `ergane install` is the
   normal way Ergane arrives on a host, config-first is the better precedence: a
   declaration the operator wrote should not be quietly beaten by a variable some
   shell profile exports. Inverting it then is a migration with its own spec, its own
   superseding entry, and its own answer for hosts that export both — not a refactor,
   and not a knob.

4. **A resolution carries a variable name, never a credential.** The config already
   held the *name* of the variable holding the key (principle V, enforced by the
   parser's `_reject_secret_shape`), and the resolver preserves that shape end to end:
   its value objects hold names and a URL, and the credential is fetched at the last
   moment by whoever needs it. FR-003 and SC-005 are therefore true by construction
   rather than by care at each call site.

5. **A *missing* config degrades; a *broken* one refuses.** `factory/registry.py` and
   `factory/notify/adapter.py` swallow `ControlPlaneConfigError` wholesale because a
   repo registration must work on an unprovisioned host. The dispatch path must not:
   an operator told `LITELLM_PROXY_URL is not set` when the real problem is a typo in
   their config will export a variable, and conclude the config does nothing — the
   belief 048 exists to end. Where nothing resolves, the refusal names *both* routes.

6. **Resolution happens at a CLI boundary or in an activity, never at workflow scope.**
   The endpoint was already a declared workflow input, which is what made this story
   cheap and what keeps constitution IV intact. 039's guard catches an `os.environ`
   read at workflow scope and would *not* catch a file read, so this is a rule the
   diff keeps rather than one a guard enforces.

This closes the first consequence of
`install/the-config-install-writes-reaches-nothing-that-builds`; the second — `direct`
mode verifying green while unable to dispatch — is US2's, with its own entry.

---

## D-048 · `direct` LLM mode is refused at the parser, not made to dispatch (decided)

Decided 2026-08-16, claimed at landing of spec `048-declared-control-plane` US2.
`ergane install` offered `llm.mode = "direct"` — per-persona `base_url`, `model`
and `api_key_env` — and `ergane install --verify` passed it more cleanly than it
passed `gateway`: the direct probe performed a real round trip using only declared
values and reported PASS on a host with no `LITELLM_*` variable set at all. It was
also the one mode that could not run a single attempt. The parser now refuses it
where it is declared, under the rule slug `llm_direct_not_supported`.

1. **Why it cannot dispatch, and why that is not a bug to fix.** Every LLM-consuming
   node runs on its own model-constrained, TTL'd virtual key, issued at dispatch and
   revoked at teardown — constitution principle V, and the primitive that ties every
   token to a node, persona and epic without agent cooperation. `issue_attempt_key`
   mints that key through the LiteLLM admin API, and there is no second route to an
   attempt's credential. A per-persona provider endpoint has nothing to mint, nothing
   to revoke and nothing to attribute.

2. **The alternative considered: make `direct` reach dispatch.** Rejected. It means
   building a second per-attempt attribution mechanism beside the virtual key — an
   epic in its own right, and one that amends a NON-NEGOTIABLE principle rather than
   extending it. A bugfix spec is not where that decision gets made. Resurrecting the
   mode is a future epic with its own superseding entry, not a knob.

3. **Refused where it is declared, not discovered at the first attempt.** Refusing at
   install costs one message. Discovering it at dispatch costs an epic, a failed key
   mint and an operator's afternoon — and today it did not even fail loudly, because
   the probe passed.

4. **The token stays in `KNOWN_LL_MODES`.** Deleting it would make the refusal read
   "supported modes are 'gateway'", which tells an operator they made a typo when they
   made a reasonable choice. This follows `temporal.mode = "managed"` exactly
   (`RULE_TEMPORAL_MANAGED_NOT_IMPLEMENTED`): recognized by name so the refusal can
   name the reason and the route, refused because the thing behind it does not exist
   yet. Two subsystems, one shape.

5. **What a user who wanted `direct` is told**, at the moment they ask for it:

       `llm.mode = "direct"` cannot be dispatched against: every attempt runs on its
       own model-constrained, TTL'd virtual key minted at the LiteLLM proxy, and a
       per-persona provider endpoint has no such key to mint, revoke or attribute.
       Put a LiteLLM-shaped gateway in front of the provider and declare
       `llm.mode = "gateway"`

   That is strictly better than a green verification they cannot build against.

6. **The apparatus is removed, not left unreachable.** `LLMDirectPersona`, the
   persona reader, the persona renderer, the interview's persona questions and seed,
   and the verify probe's direct branch are gone. Dead code that no branch reaches is
   a mode that can be switched back on by accident; a committed test walks the AST of
   the three modules and fails if any of it returns.

7. **The interview needed no rule of its own.** `_ask` renders the candidate document
   and validates it with `parse_controlplane_config`, so the parser's refusal is the
   interview's refusal on the same day. What install had to give up was the *offer*:
   the question now reads `llm mode (gateway)`.

This closes the second consequence of
`install/the-config-install-writes-reaches-nothing-that-builds`; the first — the
declared endpoint reaching no build — is D-047's.

---

## D-050 · Pasted evidence is charged to the diff budget: stories are sized for evidence and code together (decided)

Decided 2026-08-22, claimed from the ledger rather than from a spec landing: finding
`verify/the-standards-demand-committed-evidence-and-never-name-the-diff-ceiling`,
raised after it cost both stories of epic 079 their first attempt on the same night.

D-037 established Principle VIII: the judge sees the diff and the criteria and nothing
else, so a story needing runtime evidence commits that evidence as an artifact the diff
contains. What that principle never said is that the diff it is filling has a hard
ceiling. `DIFF_INPUT_LIMIT` (`factory/verify/diffbounds.py`) refuses any story diff over
64 KiB in the deterministic check, *before* the judge runs. A grep for `size`, `bytes`,
`limit`, `ceiling` or `oversiz` across all 128 lines of the constitution returned
nothing: the binding standards channel demanded the evidence and never named the budget
it was spent from.

The measurement, from the epic that paid for it. Both first attempts of 079 were refused
with gates green, `hygiene_violations` empty and `judge_verdict` null — the judge was
never called:

| story | gates | diff | limit |
| --- | --- | --- | --- |
| 079/us1 attempt 1 | PASS — 4151 passed, exit 0 | 83,384 B | 65,536 B |
| 079/us2 attempt 1 | PASS — 4178 passed, exit 0 | 74,490 B | 65,536 B |

For us2, 21,920 of those 74,490 bytes — 29% — were the two evidence artifacts Principle
VIII requires (`us2_press_evidence.py` at 12,967 B and `us2-a-pressed-button-lands.md`
at 8,953 B). Without the mandated evidence the diff is 52,570 B and lands. The cost was
roughly 71 minutes of agent build time and two 5.5-minute gate runs, spent on code the
gates had already passed.

1. **The ceiling is stated where the obligation is stated.** Principle VIII now names
   64 KiB and its enforcement point, so the standards file an agent is told to read and
   obey no longer demands an artifact without naming the budget it consumes.
2. **Evidence and code share one budget.** A story is sized for both together. One whose
   evidence cannot fit beside its implementation is split *before* dispatch — the split
   is a refinement act, not a discovery made after a build is already spent.
3. **The obligation stays with the spec author.** Consistent with D-037: a criterion that
   cannot be met is a defect in the spec, not in the agent that failed it. A story scoped
   past the ceiling is the same kind of defect.

This does not change the limit, the checker, or the refusal's behaviour — all three
already worked exactly as designed. What changes is that the binding channel now says so.
Recovery was never the gap either: `factory/workgraph/prompt.py` does carry the refusal
and its largest-files listing into the retry prompt, which is why both 079 retries then
passed. The wasted first attempt was the whole bill, and stating the ceiling up front is
what stops paying it.

Constitution version bumped from 2.4.0 to 2.5.0.

## D-051 · A governing value is declared, never ambient: the landing base comes from `factory.yaml`, not from a checked-out branch (decided)

Decided 2026-08-24, claimed from the ledger rather than from a spec landing. Two finding
keys — `mergequeue/landing-base-follows-the-operator-checkout` (2026-08-17) and
`merge/landing-base-comes-from-the-target-repos-checked-out-branch` (2026-08-24) — turn
out to describe one mechanism, seven days apart. Because the key drifted, each was filed
as a first occurrence and the ledger never showed a recurrence at all.

`open_landing_pr` derived its `--base` from `prepared.default_branch`, which is whatever
branch the target repository happens to have checked out at dispatch. `factory.yaml`
declares the landing branch (`ergane-buildout`) and was never consulted. GitHub's own
declared default is also `ergane-buildout`, so the value did not come from `gh repo view`
either — it came from the ambient state of a clone.

The three observations, each a node that had already passed every gate and its judge:

| date | node | base it was opened against | outcome |
| --- | --- | --- | --- |
| 2026-08-17 00:56Z | 053/us1 | `attest/023-042-landed` | PR #187 could never enter the queue; the landing poller read the absence as `DEQUEUED_BY_HUMAN` and killed us1, cascading to us2 and us3 before either was dispatched |
| 2026-08-17 19:16Z | 035/us3 | `operator/apache-2-license` | same shape; recovered by retargeting the PR over REST and re-deriving with `--delta` |
| 2026-08-24 16:50Z | 088/us3 | `spec-routing-plan` | 6 commits and 1,480 insertions — the complete container deliverable — refused with `GraphQL: Head sha can't be blank, Base sha can't be blank` |

The third one is the reason this is a principle and not a bug report. `spec-routing-plan`
is an operator working branch that was never pushed to origin, so the failure surfaced as
a `gh` error about blank SHAs: a message that names neither the branch, nor the
declaration that was ignored, nor the fact that a base was chosen at all. The cause was
seven days old, and the error pointed nowhere near it.

1. **The declaration owns the value.** A value that decides where work goes is read from
   the file, registry or record that declares it. `factory.yaml` owns the landing branch;
   the persona registry owns the model; the compiled workgraph owns the node's identity.
   Ambient process state — a checked-out `HEAD`, a working directory, an inherited
   environment variable — is never the source, because it is right in every clean
   checkout and wrong only in the configuration nobody tried.
2. **An absent declaration is refused, not defaulted.** Falling back to ambient state
   converts a missing configuration into a plausible wrong answer that fails later and
   elsewhere. The refusal names the declaration it wanted.
3. **This is generalised deliberately.** The landing base is the instance that has been
   measured three times, but the same shape produced
   `workgraph/a-stale-node-worktree-from-another-target-repo-is-silently-reused` (a
   worktree path resolved from `factory_root` while its git registration belonged to a
   different clone) in the same week. Spec 107 closes both instances; Principle IX is
   what binds the next one.
4. **A drifted finding key hides a recurrence.** The promotion bar is "has bitten twice",
   and the ledger is what makes that a fact rather than a recollection. Two keys for one
   mechanism each reported a single occurrence, so nothing crossed the bar until the
   notes were read side by side. Prefer an existing key over a better-worded new one.

Constitution version bumped from 2.5.0 to 2.6.0.

---

## D-052 · The install demonstration stays free; the demo compose project is where money is opted into (decided)

Decided 2026-08-26, during 110-US1. Program decision 7 drew a line that `ergane
install` has honoured since: its closing demonstration scaffolds a throwaway repository,
validates it, derives it, and **stops** — no dispatch, no agent, no key, so anybody may
run the installer without it costing anything. Epic 110 puts a driver in the demo
container that goes further, and this entry records where the line moved to and why it
did not move for install.

1. **Install's demonstration is unchanged and stays free.** It runs in a tempdir, ends
   at derive, and prints the next command. Nothing in this epic adds a spend to that
   path, and the demo driver reuses its steps (`_demo_manifest_text`, `_git_init`,
   `scaffold_spec(demonstration=True)`) rather than a second copy of them.
2. **The exported credential is the opt-in.** `container/compose.demo.yaml` requires
   exactly one variable, `UPSTREAM_MODEL_API_KEY`. Exporting it is a deliberate act by
   somebody who has read what the project does; nothing infers consent from the mere
   presence of a container. `ERGANE_DEMO=1` selects the demo, but with no key the
   gateway serves nothing and the dispatch fails before it bills.
3. **The spend is bounded to one story.** The driver dispatches with
   `--halt-after-pass`, so the demo ends at a passing story and its statement rather
   than at a landing. One story is the demonstration; a queue of them is a bill.
4. **Two sentinels, because there are two promises.** `prepared` is written only after
   the sandbox probe succeeds, so a host problem the stranger can fix leaves nothing
   behind and a restart retries. `dispatch-attempted` is written before the dispatch
   verb, so a crash in the window after the key was spent cannot re-spend it. One
   sentinel for both would make a retryable host problem indistinguishable from money
   already gone — the failure this epic's first attempt was refused for.

This narrows nothing and supersedes nothing: install behaves exactly as decision 7 left
it, and the new spend lives only where an operator exported a key to reach it.

## D-053 · A persona names its CLI and its credential route as two fields (decided)

Decided 2026-09-06, alongside spec 154 (`an-agent-names-its-cli-and-its-route-separately`).
D-018 promised the coding-agent CLI is swappable — a second agent is a class and a
lookup, not an orchestration change. The machinery for that promise was written and never
connected: `adapter_for` is a real registry lookup that raises on an unknown name, and a
single production call site passed it a constant. Connecting it surfaced that the field
being looked up, `agent:`, was carrying two meanings at once. This entry records why the
field was split rather than extended, and supersedes D-018 without editing it — the log
is immutable by construction.

1. **`agent:` meant a CLI and a credential route simultaneously.** Its live values were
   `claude-code` (a CLI), `subscription` (a credential route), and `none` (neither). Every
   predicate that read it — `is_llm`, `routes_through_gateway`, `needs_virtual_key`, the
   gateway-env and credential-seeding branches, the usage-expected check, the evidence
   route column — tested a superset of what it meant, and each new CLI would have forced
   another sentinel into the same grammar. Adding Codex on two credential routes
   (gateway and a ChatGPT sign-in) is the change that could no longer be expressed by one
   axis.

2. **The split, not a fourth sentinel.** `agent:` now names the CLI; `route:` names the
   credential path (`gateway` / `subscription` / `none`). Predicates collapse to
   single-axis comparisons and stop growing with the number of CLIs. A `route:` of
   `codex` on `gateway` and a `route:` of `codex` on `subscription` are two registries
   entries that differ in one field, not two new sentinels the predicates must each learn.

3. **Legacy registries keep loading.** `route:` is optional; when absent it is derived
   from `agent:` — `claude-code`→(`claude-code`,`gateway`),
   `subscription`→(`claude-code`,`subscription`), `none`→(`none`,`none`) — and an explicit
   `route:` always wins. The derivation is pure and total because a running epic froze its
   persona snapshot at dispatch and a worker restarted mid-epic must re-read an unedited
   registry into an identical persona. `personas.example.yaml` and every installed copy in
   the wild are the legacy manifests this is for.

4. **The unknown agent is refused at load, not silently run.** Before this entry a persona
   declaring `agent: codex` loaded cleanly, was treated as gateway-routed, had a virtual
   key minted, and ran Claude Code — the `adapter_for` guard existed but was unreachable
   from production because the persona's value never reached it. That is finding
   `interpreter/an-unknown-agent-silently-runs-claude-code` (critical). Spec 154 closes it:
   the load validates the named agent against the adapter registry, and the dispatch path
   passes the persona's own value to the lookup.

This narrows nothing that was promised and widens one list: Principle VII's persona
resolution gains `route`. Environment Constraints' agent seam, which read "Claude Code
first; pi.dev/OpenCode later," now reads in the operator's settled priority order —
Codex, then pi.dev, then OpenCode, with Copilot last, deferred because its GitHub-token
credential shape is the outlier the abstraction should not be designed around.

## D-054 · A test asserts on the difference a run made, never on ambient host state (decided)

Decided 2026-09-07, after the defect recurred. `verify/the-closing-step-residue-test-fails-inside-the-operator-gates-own-scratch-worktree`
stands at two occurrences, twenty days apart, and both were the same mechanism:
`tests/test_ergane_install_closing_step.py` globs the whole of `tempfile.gettempdir()`
for directories whose name contains `ergane`, and asserts none of them holds a `specs/`
subdirectory. Any checkout of this repository holds one.

1. **The rule.** A test asserts on what the run under test did. Where it must prove a
   run left no residue, it captures the matching state *before* the run and asserts on
   the set difference. Principle II carries this now, so every dispatched attempt is
   held to it.
2. **The first fix was a dodge, and that is why this entry exists.** `023df4c` (PR #357)
   closed the 2026-08-25 sighting by renaming `gate-commit`'s own scratch directory from
   `/tmp/ergane-gate-XXXXXX` to `/tmp/factory-gate-XXXXXX`. That moved the gate out of
   the scan and left the assertion intact, so the finding correctly stayed open. On
   2026-09-07 an operator scratch worktree at `/tmp/ergane-push-133` — created to
   cherry-pick a commit onto origin without rebasing under two live epics, which is the
   procedure this repository documents — failed the gate on a commit touching only
   `specs/`. Renaming the namespace does not fix a test that reads the namespace.
3. **The test's own comment already said the right thing.** It reads: "the stronger
   check is that no *new* directory survives." The code never implemented it. A comment
   describing the correct assertion is not the correct assertion.
4. **Why this is constitutional rather than a finding.** A host-dependent test does not
   fail where it is written; it fails in somebody else's unrelated gate run, and the
   diff that failed explains nothing. That cost is paid by whoever is holding the floor,
   which is the shape of defect the constitution exists to prevent.

This supersedes nothing. It narrows Principle II, which previously said only that a
feature without tests is not done and was silent on what a test may read.

## D-055 · A citation is resolved by its symbol; the line number is a hint (decided)

Decided 2026-09-08, after `refinement/a-landing-silently-invalidates-every-spec-anchor-below-it`
reached four occurrences. The sibling row
`refinement/the-symbol-anchor-tier-only-fires-on-a-prose-convention-the-existing-corpus-does-not-use`
stands at two, and the two are one mechanism seen from opposite ends.

1. **The rot is structural, not editorial.** This factory lands into the files its own
   specs cite. A spec is refined against one tree and dispatched against another, and
   nothing between those two moments tells the operator the coordinates have moved.
   Measured 2026-09-08: one merge of 111 lines into `factory/roadmap/workflow.py` moved
   all 128 of spec 131's citations of that file and took it from zero validate refusals
   to forty-five, with no edit to the document.

2. **Tooling cannot close it, and appearing to close it is worse.** 072's symbol check is
   real but binds only when the path and the symbol share a line; markdown wraps at eighty
   columns, so the common case goes unchecked. Four specs reporting **zero refusals**
   carried 52 citations pointing outside the symbol they named — the worst of them naming
   `_query_status` while pointing at an unrelated function's definition a hundred and
   twenty lines away. A green `ergane spec validate` is a check on the paths, not on the
   anchors, and an operator who reads it as the latter ships a spec that will send an
   agent hunting at full price.

3. **The rule is therefore about reading, not writing.** Authors will keep producing stale
   numbers however careful they are, because the staleness is created after they finish.
   What can be made reliable is how a number is *read*: symbol first, line as a hint,
   refusal when the symbol is gone.

4. **What this does not do.** It does not excuse an author from re-anchoring before
   dispatch. That remains the refinement duty, and re-validating immediately before a flip
   rather than at the end of a pass is the operator practice this entry assumes. It
   changes what an agent does when the duty was imperfectly discharged — which, on the
   evidence, is always.

Supersedes nothing. Widens Principle IX's refusal-over-fallback rule from values a program
reads to coordinates an agent reads.


## D-056 · Usage completeness is distinct from measured counters (decided)

**2026-09-10.** An operator-approved accounting repair supersedes the usage
parts of D-018/D-021 and the original component-1 teardown contract.

LiteLLM used provider response IDs as spend-log primary keys. Ollama reused
`chatcmpl-1` through `chatcmpl-999`; its request rows were discarded while daily
usage and key spend continued increasing. A successful spend-log read therefore
never established completeness. Gateway teardown now preserves independent cost
and partial token measurements, retries delayed writes within a bound, and
confirms only stable, consistent detail. Repeated teardown preserves better
measurements. Historical rows remain explicitly legacy until reconciled.

Subscription routes have no gateway key. Their structured Claude/Codex session
telemetry is now an approved usage source, parsed inside activities after archive,
with dispatch-route, execution-time and attempt attribution. It does not influence
workflow decisions or expand AdapterResult. Repeated Claude message blocks and
Codex cumulative counters must not be added repeatedly. Interrupted or truncated
telemetry is partial. Subscription charges remain unknown; proxy prices are
labelled estimates. Measured subtotals and completeness are reported separately.

The migration is additive; old Temporal payloads remain valid, and read-only CLI
calls do not migrate stores. No new dependency, enforcement rule, or model route
is introduced. Historical writes and deployment during active attempts are outside
the repair rollout.

## D-057 · Governance separates account execution from landing (decided)

**2026-09-14.** An operator-approved governance amendment narrows account-backed
execution without changing landing eligibility.

`agent:` names the runner and `route:` names the credential route. A
subscription-routed Codex attempt uses no LiteLLM virtual key; account usage not
present in supported current-attempt evidence is unknown, not zero. The
independent gateway judge and Claude/gateway rollback remain.

The only approved account-backed cell is an exact declaration of
`bryantharpeorg/paperpelican` whose observed repository is organization-owned
and private, whose declared route is `subscription`, and whose run is frozen at
`halt_after_pass: true`. It has no landing eligibility: proposal, push, PR,
ruleset, queue and landing mutations are refused before they are attempted.
D-007/D-049 and the organization-owned-public merge-queue predicate remain
unchanged.

## D-058 · Retrospective telemetry is a terminal projection, not a verdict input (decided)

**2026-09-16.** Epic #606 adds a durable offline observability bundle for factory
retrospectives and dashboards.

The workflow records only the lifecycle transitions that no existing authority owns.
At terminal state, one activity joins that stream with the verification store, usage
ledger, attestation journal and landing state, then atomically publishes a versioned
bundle under the runtime root. This does not reverse D-028: GitHub remains the landing
source of truth, and the bundle is a read model rather than a landing store.

Unknown usage and latency remain null. Prompts, model outputs and gate output do not enter
the bundle; workflow inputs carry structural reason classes rather than raw diagnostics,
and bounded activity-side fields pass through the worker's registered-credential redactor.
A failed export is visible in
the epic status and never changes a node verdict, graph edge or epic outcome. A Temporal
patch marker preserves replay of histories that predate the new terminal activity. No new
dependency, service, schema migration or model route is introduced. Schema v1 retains runs
until an operator explicitly archives or removes their directories; it performs no silent
pruning.

## D-059 · A declared subscription scorer is keyless and fails closed (decided)

**2026-09-19.** The operator selected Sol/high through an existing ChatGPT
subscription, prohibited OpenAI API keys, and approved native factory integration.
This supersedes the gateway-only **scorer** restriction in D-057; it does not
supersede any producing-node route, private execution cell or landing restriction.

The registry may explicitly declare `judge` as Codex/subscription, with one model,
reasoning effort, read scope, no worktree, no fallback and a timeout of 1–600
seconds. The workflow freezes these fields and refuses a subscription scorer for
targets not observed private. Gateway remains the default and older histories
retain their route through a Temporal patch marker. No model alias is hardcoded.

Codex is only a completion transport at the existing scoring seam. It receives
the same ordered criteria, measurements and diff; the current strict scenario
parser and bounded re-asks remain. Its constructed environment carries no provider
keys; saved ChatGPT login is enforced; user configuration and repository tooling
are disabled in a scratch directory with read-only sandboxing. It cannot launch
a producing node, perform a forge mutation or replace a deterministic gate.

A completed tool-free turn is required. Codex 0.154's exact pre-turn notice that
its disabled Code Mode host is unavailable is an expected capability denial,
not a scoring failure. Only that exact startup notice is recognized; errors
during the turn, tool events, incomplete events and nonzero exits are refused.
An unavailable scorer remains recorded as UNAVAILABLE and cannot yield a
subscription PASS. The workflow does not automatically redeliver a failed native
scoring activity; malformed-verdict re-asks retain their declared bound. Timeout
and cancellation stop the invocation's process group, including descendants.

Launch and evaluation evidence share the real invocation identity, tested
revision, backend, route and criteria fingerprint; evaluations also retain the
declared effort and supported token counts. Missing account usage and cost stay
unknown. No raw stderr, reasoning transcript or credential file is recorded.
Only synthetic tests enter the public Ergane repository. Live account-backed
scoring stays on the trusted operator host for private work, outside CI.

## D-060 · The 0.7 diff refusal and judge input rise together to 96 KiB (decided)

**2026-09-25.** The operator approved an immediate bounded stopgap after epic 219
repeatedly spent green gates while its implementation and committed evidence sat
against the coupled 64 KiB refusal and judge-input boundary. Ergane now explicitly
declares `diff_refusal_bytes: 98304`, and the current judge input budget is the same
98,304 bytes. No model, route, persona, retry count or acceptance rule changes.

This supersedes D-050 only as to the active byte amount. Principle VIII still charges
code and committed evidence to one bounded diff and still requires the spec author to
size that combined work before dispatch. The judge continues to disclose any actual
abridgement, and the deterministic refusal remains authoritative above the declared
ceiling.

This is deliberately coupled and temporary. Planned spec 225 must supersede it with
separate preferred, hard-refusal and complete-evidence budgets, including its early
refusal and no-abridged-PASS controls. That later implementation requires its own
constitution version and immutable decision entry; this decision does not pre-approve
its activation, a model change or a route change.

## D-061 · Three Ergane builder attempts may use the dedicated Sol subscription (decided)

**2026-09-27.** The operator explicitly approved an amendment to Principle XI and
D-057 for the exact organization-owned private `bryantharpeorg/ergane` target:
the next three authorized implementation attempts may use the Codex runner,
subscription route, `gpt-5.6-sol` and `xhigh`, through the existing dedicated
factory owner `codex-production`. The approval includes normal protected landing.
It is not a permanent default, a new account, a scorer switch, or permission to
reuse the interactive operator's credential. Prior D-057/D-059 entries remain
unchanged and govern every other execution/scoring cell.

The deterministic gates, independent gateway judge, exact-source verification,
required check and native merge queue remain binding. No direct merge or
unverified landing is allowed. The PaperPelican non-landing cell is unchanged.
Account usage unavailable from supported evidence remains unknown, not zero.

Approval is not activation. Before the first producing attempt, verify the
exact dedicated-owner/client/model/effort route, land the required code and
policy, and prove enforceable three-attempt accounting across retries and
recovery. Changing a per-epic persona snapshot does not establish expiry; no
fourth subscription attempt is authorized. Preserve the prior gateway route
for rollback and require a fresh safe worker boundary for deployment.

This exception does not activate hosted CI, authorize a pilot or retention,
expand release selection, dispatch deferred 219-US4, answer an escalation,
or authorize promotion, tags or public release. Those boundaries remain separate.

## D-062 · The size refusal is an emergency safeguard, not a story budget (decided)

**2026-09-28.** The operator replaced the factory's planning treatment of the
diff ceiling after 220-US2 repeated the failure mode D-050 was meant to prevent.
Its implementation and required controls assembled to 95,733 bytes, only 2,571
bytes below Ergane's 98,304-byte refusal. The factory then measured 101,351 bytes
because its empty scratch index fabricated a 5,583-byte deletion for an unchanged
base-tracked file matched by current ignore rules. The exact output check ran only
after 8,017 tests had passed. Pruning towards the ceiling, a measurement defect and
an expensive late refusal had become one recovery loop.

1. **The ceiling is a last defence, not an allocation.** A story is the smallest
   coherent independently verifiable behaviour. Before dispatch, its author must
   show that implementation, required tests, negative controls and bounded evidence
   fit comfortably because of the work's actual shape. “Below the ceiling” is not
   a sizing argument.
2. **Growth reopens decomposition.** A story that grows materially is reviewed
   again. Repeated pruning until it barely passes is evidence that this review was
   missed. Independent responsibilities are split while every acceptance
   requirement remains owned somewhere.
3. **Quality is not the relief valve.** Required tests and negative controls stay.
   Duplicate scaffolding and verbose committed evidence are reduced; complete raw
   logs live outside the judged patch. Cosmetic compression that harms readability
   does not make an oversized design sound.
4. **The early measurement is the factory's measurement.** Before the expensive
   complete suite, and again immediately before return, an implementer runs the
   same output-size and hygiene code over the same frozen base, ignore rules,
   assembled representation and declared limit that verification will use. Raw
   patch bytes, file-size sums and a convenient current `HEAD` are not substitutes.
5. **A refusal points upstream.** First inspect decomposition and measurement.
   Raising a ceiling is a separately justified operator decision, never the routine
   recovery path.

This supersedes D-050's framing of the active limit as a story's “diff budget”; it
does not erase D-050's incident evidence or D-060's temporary 96 KiB runtime value.
It changes no limit, model, route, persona, retry count, release selection or worker
deployment. The operator separately authorized the narrow incident correction now:
seed the scratch index from the frozen base, honor Ergane's declared output-first
order with a post-gate recheck, and expose that identical pinned preflight to the
implementer. Landing and worker activation remain separate verified actions.

Spec 225 remains the 0.8 implementation for independent preferred, hard-refusal and
complete judge-evidence budgets. It must consume this correction as its baseline,
not reimplement it, and still owns warning semantics, independent evidence capacity,
no-abridged-PASS controls and model-fit qualification.

Constitution version bumped from 2.12.0 to 2.13.0.

## D-063 · Hosted shadow qualification preserves the serial landing gate (decided)

**2026-09-28.** Supersedes spec 185's exact single-job/unchanged-job-list
assertion only to permit explicitly declared shadow correctness jobs. The
required `test` job remains the unchanged full serial ubuntu-latest job with its
60-minute whole-job deadline on pull_request, native merge_group and
ergane-buildout/main pushes, and its unchanged locked setup and
`uv run pytest -q` suite. The 30-minute and missing-deadline negative controls
remain. No active aggregate gate, required context, ruleset or landing authority
changes.

Additional shadow jobs must be disabled unless the repository variable
`CI_SHADOW_QUALIFICATION` is exactly `enabled`, are only the explicitly declared
serial-control, collection, partition and shadow-result jobs, and require
collection before at most four simultaneous workers and aggregation only after
all workers terminate. Each hosted partition uses one internal parity execution
worker; no nested four-by-four fanout is allowed. Run/attempt-specific artifacts,
short retention and independent job conclusions are required, but shadow
timing cannot establish faster actual landing while the serial `test` job gates
the queue. Correctness activation remains a separate Operator-approved
qualification window. Spec 185 and its accepted landing evidence remain
historical and unchanged byte-for-byte.

## D-064 · Proven planning-only changes run bounded planning checks (decided)

**2026-09-29.** The operator approved one narrow successor to D-063's
unconditional full serial treatment for proven planning-only changes on PR,
native merge-group and protected-push events. The unchanged `test` job continues
to own the 60-minute deadline, `ubuntu-latest` host, locked dependency setup,
declared permissions and triggers. A bounded router may select supported
planning checks only when the complete exact event-bound diff is planning content
and the tested checkout is valid. The allowlist is direct trio files under one
`specs/<feature>` directory; the fixed release directory's `release-packages.json`
and `release-dag.json`; and direct Markdown planning documents in that directory.
Code, tests, helpers, standards, manifests, locks, CI/configuration, unknown
paths, renamed/type/mode/symlink changes, mixed changes, unreadable or empty
diffs and malformed, stale or dirty identities select literal unfiltered
`uv run pytest -q`.

Planning checks must use the supported validator, task-aware derivation, existing
content fingerprints and actual corpus/release reconciliation, and must fail the
same required check on missing content/hash, changed landed identity, dangling or
cyclic dependency, inconsistent edges, source-derived count disagreement or
invalid schedule membership/order. No skipped route can succeed. D-064 is not a
general impact engine, dependency/credential/ruleset expansion, 228 adoption, 221
pilot activation, release authority or shadow activation; dormant 220 controls
remain. D-063 and historical evidence are immutable. Hosted latency claims still
require a separate observed planning-only run.

## D-065 · Planning landing facts are pinned to the event base (decided)

**2026-10-04.** Planning refinement may change only stories that the supported
landing reader finds unlanded at the event's exact validated base commit. The
reader is reused unchanged with `fetch=False`, its reference is checked against
that commit through its own resolver, and conflicting SHA-shaped refs (including
local branches and tags named `origin/<SHA>`) are ambiguous and refused. Shallow
ancestry, unreadable commits, failed lookups and malformed or unreachable returned
identities fail the named planning check; an empty landing set is meaningful only
after a valid history read. An absent exact-base tree entry permits new-spec
admission; an existing unreadable base spec does not.

Every base story key must remain present. A story genuinely landed at the base
through observed attribution, historical merge, rescue attribution or existing
attestation keeps its criterion, implemented-requirement and Work Graph
fingerprint even when it shares a requirement with an unlanded story. Moving
branches, candidate-only history and candidate frontmatter cannot add or erase
those frozen base facts. Unlanded fingerprints may be refined under the otherwise
unchanged D-064 validator, corpus, release, graph and schedule controls.

This is a planning admission correction only. It changes no landing branch,
workflow activation, selector, shared landing library, model, credential,
runtime policy, release authority or accepted story. Existing full fallback and
identity controls remain immutable.

## D-066 · One finite 237 integration may reach its independent judge whole (decided)

**Date**: 2026-10-05

**Decision**: Authorize a separately admitted, operator-owned complete-input grant
for US1 of the 237 integration at the exact
`/home/admin/ergane-ops/0.7/targets/ergane-buildout-230-clean` target. Its assembled
output ceiling is at most 524288 bytes and its complete diff-plus-formatted-gates
allowance at most 786432 bytes. Ordinary defaults remain 98304 bytes. This does
not implement spec 225's general policy or authorize another story's exception.

The grant freezes the exact feature, base, trio and write-scope fingerprints,
workflow identity, worker revision, finite producing allowance and reservation
slot, expiry, independent model/provider identity and separately qualified full
message capacity receipt. Dispatch claims it durably; activity execution binds
the actual run, producing invocation, candidate tree and complete patch digest.
The independent scoring invocation consumes its own replay-protected record.
Unknown worker identity, stale or conflicting inputs, expiry, replay, actual
upstream clipping and insufficient capacity refuse. Candidate manifests and
ambient switches cannot create authority. No source-marker string is clipping
proof. Complete UTF-8 patch assembly and actual gate formatting are counted
before expensive tests and again before scoring; system/criteria/user bytes are
counted separately for provider fit, without pretending bytes are tokens.

**Rationale**: The returned private 237 partial source occupied 97296 bytes while
policy and lifecycle work remained unfinished. Raising only its output ceiling
would permit a verdict over elided code. One finite, identity-bound integration
exception preserves the required controls while making complete review explicit.
The original Astra reservation remains consumed 1/1, all Sol history remains,
and no reservation is refunded by this decision. A new producing reservation
requires its own separate authorization.

**Boundary**: This small 238 bootstrap must pass the unchanged ordinary reader,
full serial deterministic checks and independent judgment. Large 237 use waits
for separately reviewed acceptance, actual provider qualification and exact
worker activation. An unavailable judge cannot supply acceptance under this
grant; ordinary gateway outage, abridgement, route and retry behavior stays as
it was. No deployment, protected publication, native merge-group result or
future Kimi agreement is implied by builder evidence. The runtime, manifest,
existing decisions, release selection and unrelated permissions are unchanged.

## D-067 · Complete bounded parallel verification succeeds the retained serial policy (decided)

**Date**: 2026-10-06

**Decision**: The 237 integration prepares one full local parallel verification
command inside the existing bwrap gate. Fresh source/lock/inventory identities,
disjoint exhaustive assignments, independently observed process exits and raw
setup/call/teardown outcomes are required. At most four outer allocations run;
sequential test-owned children inherit their CPU allocation. An independent
subreaper retains process identities, sampled aggregate resources, per-process
address-space limits, actual costs and failures, and terminates owned children
on cancellation, timeout, producer loss and normal completion. No reduced suite,
hidden serial prerequisite, nested four-worker fanout or unexplained SIGTERM
recurrence can qualify adoption. Audited coupled process/supervision modules
run in an exclusive local allocation; hosted partitions have separate runners.

`test` remains the sole required protected context. PR and native merge-group
jobs preserve the accepted selector and planning-only checks; pushes and
ambiguous routes require complete parallel coverage. Every required dependency
must actually succeed for its own tested revision. Historical serial/shadow
assertions remain explicit fixtures, with separate successor controls. Exact
forward/inverse bytes, policy owners, selector immutability and protection drift
refusals remain mandatory. Pilot schema 2 explicitly binds full parallel push
protection without silently changing schema 1's serial contract.

**Boundary**: This declaration grants no deployment, publication, pilot,
attestation, producing retry or broader release. The independently reviewed
238 reader and D-066 supply only the already admitted finite 237 input exception;
ordinary 98304-byte defaults and all hygiene checks remain. Complete handoff,
independent native/Kimi and distinct protected delivery evidence must bind their
actual stages. All fourteen comparisons, four cold serial references, two warm
serial references, original ceilings and five matched landing pairs remain.
Costs unknown from supported evidence remain unknown. Sandbox work waits for
measured landing speed. Earlier decisions and historical failures are unchanged.

## D-068 · One admitted serial/eight-VM qualification succeeds repeated baselines (decided)

**Date**: 2026-10-06

**Authority**: The consolidated approval and standing operational-delegation
receipts staged in the canonical target's
`.factory/operator-admissions/237-delegated-recovery-20261006-01/admission.json`.
The current admission pins workflow `epic-237-delegated-recovery-20261006-01`,
base `36e0324f2fd9fa41dc7993800fa0cac4280178d3`, the landed trio, implementation
owners, producing invocation and complete-input grant. The Operator, rather than
candidate configuration, supplies and renews finite native authority. Prior
consumed reservations and failed evidence remain spent and attributable.

**Decision**: D-067's four-executor allocation remains the local maximum, with
four total CPUs shared by every owned child. Hosted verification instead uses
exactly eight standard two-CPU Linux VMs, one outer executor each, including
special groups within those eight. The sealed profile owns count and matrix;
planner, executor and consumers independently revalidate it. Sixteen jobs are
refused. Whole modules remain the default; any split requires its actual
independent process/store/scratch witness. Host-local conflicts need not couple
separate VMs; external conflicts require unique namespaces or serialization.
Historical setup/call/teardown costs retain their source, runner and raw hashes;
partial totals are unknown and failed-run hints remain diagnostic.

A frozen candidate first passes complete parallel development checks, then one
full local serial correctness preflight through the original recorder, before
independent full native verification and genuine Kimi agreement. A missing,
failed, stale or changed-source serial receipt blocks hosted submission. Builder
results cannot substitute for native or judge evidence. The qualification ref
then admits one concurrent full serial/eight-VM pair with matched cold dependency
policy, source, lock, Python and toolchain. Collection precedes both arms;
parallel never waits for serial timings. Aggregation follows both, re-reading
all raw phases, assignments, exits and independent GitHub job conclusions.
Missing overlap, mismatched images or unavailable final billing makes the
performance result inconclusive. No p95, warm-cache or delivery-cohort claim
follows from this pair.

**Accounting replacement**: Retire four repeated cold serial references,
conditional later serial builder/native baselines and two warm serial references.
The two planned full serial executions are the local correctness preflight and
the hosted reference. Targeted source/active/restored controls retain historical
coverage. Four consumed comparison cells remain; two of fourteen remaining
cells belong to this pair and twelve remain unallocated. The local serial is a
separate full-suite correctness intent, fully charged. Failures consume their
intent without refund. Eighteen comparison cells and twenty-four measured
executor-hours remain aggregate ceilings. The pair alone permits a nine-test-job,
eighteen-CPU peak, with collection and aggregation outside that peak. Initial
serial/pair/collection/aggregation reservation is 10.366667 executor-hours,
plus 2 focused-qualification hours and 0.25 admission/preparation hours; reconcile
actual charges before execution. The prior 1.6737946761733478-hour subtotal is
historical and does not represent complete recovery cost. Producer/native time,
child CPU, model usage and unavailable monetary costs remain separately recorded.

**Delegation and boundary**: The standing delegation removes the aggregate Astra
launch-count quota and old calendar launch cutoffs for this recovery. Fresh
per-invocation admissions, receipt renewal, scheduling, diagnosed retries,
necessary same-scope corrections, bounded qualification and normal protected
corrective delivery are operator-managed. This does not relax the native
2700-second outer/2400-second inner deadlines or existing 3600-second judge bound.
D-066's finite 524288/786432/800000-byte input boundaries and ordinary 98304-byte
defaults remain unchanged. No candidate declaration grants native acceptance.
Live CI/protection activation, five-pair pilot acceptance, 235, broader roadmap,
promotion and release/publication remain separate decisions. The five matched
ordinary-story criteria remain delivery ratio <=0.70, cost ratio <=1.20, median
PR-to-merge <=15 minutes, and assignment-to-merge objectives around two hours
median and four–five hours mean. Genuine protected PR, native speculative merge,
push and per-story attestation remain distinct receipts. Sandbox work waits for
proved landing speed; unexplained SIGTERM recurrence holds rollout.

## D-069 · 0.7 is parallel tests plus disk-backed sandbox temp; the stability plan becomes 0.8 (decided)

**Date**: 2026-10-12

**Decision**: Ergane 0.7 is the parallel test pipeline plus the Bubblewrap move
from RAM-backed to private disk-backed `/tmp` (spec 235). The two-week stability
plan in `docs/0.7-stability-release-plan-2026-09-15.md` is now the 0.8 plan.

What is in 0.7:

- The landed parallel CI pipeline (218–230, 234, 236–238).
- 235, the disk-backed sandbox temp story.
- 251, one new story that balances the hosted shards. It splits the three heavy
  test modules per test and refreshes the timing hints. Every test stays in the
  required `test` check.

Parallel CI correctness is accepted on the evidence already landed: complete
exactly-once partition execution (220, 234) and green merge groups. No further
qualification programme, shadow comparison or pilot admission is required for it.

Deferred to 0.8:

- 233 (generated activation).
- 239's remaining comparison and admission work.
- 222 (Q-0.7 qualification). An Operator release checklist replaces it: build
  the wheel, install into a clean environment, run the stack probe, run one small
  epic end to end, then write notes and tag.

The 241–249 maintenance fixes will run as ordinary stories without the 239
admission gate after 0.7 is tagged. They are not part of 0.7.

Tagging and publishing v0.7.0 remain separate Operator decisions.

**Why**: Measured on 2026-10-12, CI time grew from a median of 8.6 minutes in
late August to 40 minutes (46 at p90) by early October.

- 81% of today's 92 test-minutes come from tests that the CI/qualification work
  added to check itself.
- The eight partitions ranged from 2.4 to 27.5 test-minutes because whole-module
  grouping and stale timing hints prevent balancing.
- Meanwhile, none of the 14-day stability plan landed in 27 days.

Supersedes the 0.7 scope in D-066–D-068 where they conflict. Their verification
rules for already-landed work stand.

## D-070 · The local gate is sized for its host and weighted by hosted timings (decided)

**Date**: 2026-10-13

**Decision**: The factory's local handoff gate (`parallel_gate`) runs on a reviewed
local execution profile sized for the factory host, initially `local-12` (12 lanes,
12 CPUs on the 20-core, 121 GB host), instead of `local-4`. When no local timing
observation matches, the local planner weights groups from the committed hosted
observation as relative costs. Declared split modules apply to the local profile
too, except `test_233_activation_stage_regression`, which stays whole in every
profile. Spec 253 implements it.

The profile is still a committed, reviewed literal, never read from the host at run
time. "Runner size never comes from the host" now means a reviewed size per host
class rather than one fixed width. The gate command, its 2,400 s timeout,
exactly-once completeness and the exclusive coupled group's isolation are unchanged.

**Why**: Every recorded passing local gate took 1,713–2,311 s of its 2,400 s
budget, and timeouts at about 2,400 s cost whole ladder attempts on 235 and 251
(2026-10-12/13). The gate used 4 of 20 cores, ran its exclusive group as a serial
tail, packed with no real weights (about 82,222 s predicted per lane), and kept
`test_219_validator_parity` (about 1,430 s) indivisible. Hosted CI runs the same
tests 8 wide in about 739 s predicted.

Supersedes 251's FR-006 (local profile keeps whole-module grouping) once 253 lands.
## D-071 · The local handoff gate gets 3,600 s until 253 lands (decided)

**Date**: 2026-10-13

**Decision**: Temporarily raise the local handoff gate's deadline in `ergane.yaml`.
The gate command goes from `--timeout 2400` to `--timeout 3600`, and the gate
activity timeout (`timeouts.test`) from 2,700 s to 3,900 s. Revert both to the values
253 justifies once 253 (D-070) lands and a worker is deployed at its commit.

**Why**: 254's first attempt timed out at 2,405 s, alone on the floor. Two of three
concurrent lanes finished (1,747 and 1,486 s). The third held 3,643 tests,
including 235's new Bubblewrap tests and the wheel-building release tests, and was
killed at 2,400 s. The exclusive lane never ran. `local-4` packing is effectively
arbitrary (about 80,000 s predicted per lane), so the same tree packs the same way
and times out again. Recorded passing gates already ran 1,713–2,311 s. This
deadline is a stopgap for the 0.7 release, not a new policy.

Supersedes, until 253 lands, the 2,400/2,700 s values that tests 121, 184, 227 and
237 pinned.

## D-072 · 253 joins 0.7 as its end-to-end epic (decided)

**Date**: 2026-10-13

**Decision**: Spec 253 (the local gate uses the host it runs on, D-070) is part of
Ergane 0.7. It is dispatched from a clean install of the 0.7.0 wheel as the release
checklist's end-to-end epic, and `v0.7.0` is tagged on a commit that includes it.
The 0.7.0 release notes gain a line for it.

**Why**: The Operator chose to finish 253 for the release because it is the
remaining test-speed improvement and gives the checklist a real end-to-end epic.

Amends D-069's 0.7 scope and D-070's "runs after the 0.7 tag".

## D-073 · The release publishes on the tagged commit's green test check (decided)

**Date**: 2026-10-13

**Decision**: `release.yml` publishes a version tag only when that commit's required
`test` check has concluded `success`. It no longer waits for the serial
complete-regression workflow (`regression.yml`), which keeps its weekly schedule and
stops gating the release until it is repaired. The `v0.7.0` tag moves to the commit
that carries this change, because nothing was published from its first position.

**Why**: The regression gate was added on 2026-09-27 (219 US4, #700) and has never
passed in any of its four runs. Its single-runner suite no longer fits its 60-minute
limit: the 2026-10-12 run was 31% done when cancelled, and the first `v0.7.0` run was
cancelled the same way. When every test passed (2026-10-05: 8,233 in 39 minutes), its
evidence check still exited 1. Its evidence upload was refused for a `..` path segment,
so no run ever kept the evidence that would explain that exit. This change fixes the
path. The required `test` check is the parallel suite that every merge to the landing
branch already passes in the merge queue, and D-069 accepted it as 0.7's test evidence.

Supersedes 219 US4's release gating. Repairing `regression.yml` so it fits its limit and
its evidence check can pass is 0.8 work; making it a release gate again would need a new
decision.

## D-074 · A forge call that fails while a verified node lands is unknown (decided)

**Date**: 2026-10-13

**Decision**: While a verified node's pull request is being opened, enqueued or
polled, a failed forge call is read as unknown. It is never read as KILLED,
MERGED or an Operator's dequeue. The factory keeps trying on the landing's poll
interval. When the failures have run continuously for a bound, it pages the
Operator through the existing escalation child with the forge's last reason,
offering RETRY (watch for another bound) beside the usual endings. The bound is a
new landing dial, `forge_unavailable_after_s` (`--forge-unavailable-after-s`),
defaulting to 1,800 seconds. The rule does not branch on the forge's error kind.
Spec 256 implements it.

**Why**: Epic 166's US1 was killed on 2026-09-11 by a 38-second GitHub blip that
exhausted one activity's three-attempt retry budget. GitHub merged its pull
request 30 minutes later. Reproduced on 2026-10-13: three failed reads kill a
verified node; a failed enqueue is recorded as `DEQUEUED_BY_HUMAN`; and `gh` files
"error connecting to api.github.com" as `GH_REFUSED`, so the error kind cannot
tell an outage from a refusal. Thirty minutes covers that incident and most short
outages, while a refusal that never clears still reaches the Operator in half an
hour, with its reason.

Supersedes, for failed forge calls only, the landed behaviour that a landing poll
which raised past its retry budget ends the node KILLED (078-US3). A poller
stopped by any other exception still stops visibly. Onboarding's forge reads at
epic start (`temporal/a-transient-forge-blip-kills-an-entire-epic-dispatch`) are
deferred.

## D-075 · A launch that carries an answered question spends no builder slot (decided)

**Date**: 2026-10-13

**Decision**: A subscription builder launch that carries the Operator's answer
back to the node that asked continues the producing attempt that asked the
question. It is recorded on the launch allowance, in a resume list beside the
charged slots, before the child launches, and is never refunded. It does not
spend a slot. Pre-start retries of that launch are covered too, up to the
allowance's `limit` per answered question. Every other launch is charged as
before: recovery and debugger launches, the attempt after an expired question,
and retries of any other launch. The allowance's limit of three, its policy
digest and its owner, model, effort and target checks are unchanged. Spec 252
US1 implements it, together with keeping the answer on the node until a launch
that carries it actually starts an agent.

**Why**: On 2026-10-12, 235-US1 spent its three slots, asked a scope question
and was answered, and the answer then needed a fourth launch. The allowance
refused it twice, so the node ended `AGENT_LAUNCH_FAILED` without the approved
answer ever reaching an agent. The ladder already treats an answered question
as the same attempt (008, 167). Only the allowance charged it.

This interprets D-061 and constitution Principle XI's "three producing
attempts"; it does not amend them. Ending the per-epic allowance requirement,
and running subscription builders concurrently, still need a Principle XI
amendment. Spec 252 keeps both as deferred.

## D-076 · 0.8's scope is the stability plan plus 225; maintenance fixes ride along (decided)

**Date**: 2026-10-13

**Decision**: Ergane 0.8's scope is the stability plan's R1–R7 (D-069) and spec 225.
Those are the stories the 0.8 release waits for. The maintenance fixes 241–245, 248
and 249 are not 0.8 scope. They run as ordinary stories, and each ships in 0.8 only
if it has landed on the landing branch by the time 0.8 is cut. None of them holds
the release. Spec 252 (subscription launch friction) and any flaky-test fixes are
treated the same way unless the Operator names one as scope.

**Why**: D-069 freed 241–249 from the 239 gate after the 0.7 tag and said they are
not part of 0.7, but it never placed them in 0.8. Keeping them out of 0.8's exit
criteria keeps the release about stability, and still lets every fix that finishes
in time ship.

Amends D-069 by stating 0.8's scope. The stability plan's optional M1/M2 stories and
D-069's deferred 233, 239 and 222 remain undecided.

## D-077 · The ladder is the budget for subscription builders, whatever the model (decided)

**Date**: 2026-10-14

**Decision**: Constitution Principle XI is amended (2.17.0). Codex/subscription
becomes a standing builder route for the exact organization-owned private
`bryantharpeorg/ergane`, through the worker-declared dedicated factory
credential owner. Subscription-routed producing attempts are budgeted by the
verification ladder's own dials (attempts, debugger cycles, launch retries)
exactly as every other route is, whatever model and reasoning effort the
persona registry declares. The constitution pins no model. A per-epic launch
allowance remains available as an explicit opt-in cap, and it is never
required.

Unchanged:
- deterministic gates, the independent gateway judge, native merge-group
  checks and protected landing are all still required;
- account usage stays unknown where unavailable;
- the operator's interactive login is never reused;
- no other target, scorer or trust permission expands;
- D-057's PaperPelican non-landing cell, D-059's scoring exception and D-075
  stand as written.

Supersedes D-061's bounded three-attempt trial, its "no fourth subscription
attempt" clause and its `gpt-5.6-sol`/`xhigh` pin.

**Why**: The Operator's instruction on 2026-10-14 was: "the ladder is the
budget regardless of what model it's pointed at". The subscription is now the
normal builder route. Every ordinary epic needed a hand-armed allowance
capped at three launches, a second budget overriding the ladder's own dials;
235-US1 died of it on 2026-10-12. The pinned model had already drifted: the
live registry runs `gpt-6.1-sol`. Spec 252's deferred US2, ordinary dispatch
taking its owner from `ERGANE_CODEX_OWNER_PATH`, is no longer blocked.

A pool of several dedicated owners, 252's US3, is not authorized here.

## D-078 · Independent diff admission and complete judge evidence limits (decided)

**Date**: 2026-10-15

**Decision**: Constitution Principle VIII moves to 2.18.0. Three named values
have independent responsibilities:

- **65,536 bytes preferred** assembled change size: larger admitted work carries
  an informational warning that never decides a verdict.
- **Repository hard refusal**: `diff_refusal_bytes` declares any positive integer
  independently of the judge evidence limit. Undeclared repositories and Ergane
  retain **98,304 bytes**. Admission uses the canonical assembled scratch-index
  diff, including the complete file listing and untracked work.
- **131,072 bytes complete judge evidence**: the assembled diff plus every
  formatted gate block's UTF-8 bytes and its newline separator. Ordinary prompt
  assembly carries both whole with `truncated_input` false. Overflow refuses
  before transport, naming diff, gate, total and limit bytes, as non-retryable
  `INCOMPLETE_REVIEW_INPUT`, never `JUDGE_UNAVAILABLE` and never a complete-review
  PASS. No additional judge pass is introduced.

Supersedes D-060's coupling, retaining its 98,304-byte repository default.
D-062's measurement, early output-first refusal, preflight and decomposition
rules stand. The legacy `prepare_diff` and abridgement record retain their
96 KiB default for direct callers; ordinary scoring no longer uses elisions.
The separately admitted D-066 grant branch and D-066–D-068 remain unchanged.

A pure committed fit check uses every complete message's UTF-8 bytes as a
conservative byte-level BPE token upper bound, a stated chat-template allowance
and `MAX_OUTPUT_TOKENS` against an explicitly supplied input window. A sufficient
synthetic window passes; unknown and insufficient windows refuse. It selects
no model, route, fallback or persona and is wired into no live path. The largest
parser-rendered base-corpus criteria and maximum admitted diff exercise it; no
real judge context window is declared by this decision. The Operator's release
canary must establish the current model's actual fit.

Landing is not activation. The Operator must prove the floor empty and perform
the supported exact-revision worker refresh before later dispatches. Required
deterministic gates, independent judgment, native merge-group checks and D-076's
0.8 scope remain unchanged. This grants no live-worker edit or attempt restart.

**Why**: A repository refusal ceiling and a judge evidence allowance govern
different things. Charging gates to a 96 KiB diff allowance clipped an otherwise
admitted maximum diff. Separate accounting permits complete review of admitted
work, and explicit overflow prevents an incomplete review from supplying PASS.
The preferred size remains guidance for coherent decomposition, never a target
for cosmetic shrinking or removal of required tests and negative controls.

## D-079 · A target may bring its own personas (decided)

**Date**: 2026-10-29

**Decision**: A target may have its own persona file, kept on the operator's side
beside the registry: `personas.d/<target directory name>.yaml`. For that
target's epics, each persona the file names replaces the registry's entry of the
same name whole, so no field of the shared entry carries over, a route or a
launch allowance included. Every persona the file does not name is the
registry's. A target with no file sees the registry unchanged. A file that is
present but invalid refuses the epic at start instead of falling back. Epic
start, the roadmap's builder requirements and preflight, the CLI preflight,
`spec validate` and `build ship` all read the registry through the same
target-aware view, so validation, readiness and dispatch agree. Keying is by the
target repository's directory name, so a clone in a differently named directory
does not pick the file up.

Unchanged:
- model names stay in operator-edited files and never move into a target
  repository (Principle VII);
- the routing snapshot an epic records at start is still what replay reads;
- Principle XI's route scopes, D-077 included, are untouched: a target file
  can choose a route, but it confers no authority a route lacks for that target.

**Why**: The Operator's instruction on 2026-10-29 was that each target building
with Ergane should be able to have its own personas. One host-wide registry gave
every target Ergane's builders. plate-solver's first epic,
`epic-012-targets-and-push-to`, was refused at owner resolution because the
shared implementer, closer and debugger carried a launch allowance pinned to
Ergane's trial clone. The debugger rung always resolves the persona named
`debugger`, so renaming personas inside a target could not avoid it.

## D-080 · The subscription builder route also covers plate-solver, which stays public (decided)

**Date**: 2026-10-29

**Decision**: Constitution Principle XI is amended (2.19.0). D-077's standing
Codex/subscription builder route, through the worker-declared dedicated
factory credential owner, also covers the exact organization-owned
`bryantharpeorg/plate-solver`. That repository is public and stays public, so
its visibility is not checked. Its organization ownership is, as the forge
observes it, never inferred from the slug.

The extension rests on two facts the Operator holds:
- every pull request to `bryantharpeorg/plate-solver` is the Operator's own;
- agents read only merged content: a node's worktree, spec and standards come
  from the target's landing branch, never from an open pull request, an issue
  or a fork.

Unchanged:
- the verification ladder is the budget, and a launch allowance is an opt-in
  cap that is never required;
- deterministic gates, the independent gateway judge, native merge-group
  checks and protected landing are all still required;
- account usage stays unknown where unavailable;
- the operator's interactive login is never reused;
- the one dedicated owner `codex-production` serves both targets, and 252's
  pool of several owners stays unauthorized;
- `bryantharpeorg/ergane` still requires observed private visibility;
- no other target, public or private, and no scorer or trust permission
  expands;
- D-057's PaperPelican non-landing cell, D-059's scoring exception, D-075 and
  D-079 stand as written. A target persona file still confers no authority a
  route lacks for that target.

Spec 252's FR-019 and US2 scenario 7 are widened to match before US2 is
dispatched. An allowance-free subscription Codex launch that carries the
epic's owner is admitted for the organization-owned private
`bryantharpeorg/ergane` or the organization-owned `bryantharpeorg/plate-solver`,
and refused for every other target.

**Why**: The Operator's direction on 2026-10-29 was that GPT-6.1 Sol on
Codex/subscription is the primary builder for both Ergane and plate-solver.
Under D-077 only Ergane could use that route, so plate-solver's builders could
run only on the gateway. The Operator ruled that plate-solver stays public:
"every PR there is mine, and agents only read merged content." D-077's private
requirement keeps content nobody reviewed out of a subscription-credentialed
run. On plate-solver, the Operator's ownership of every pull request and the
merged-only agent input do the same job.

## D-081 · The factory's output measurement is the factory's own; builders get no CLI (decided)

**Date**: 2026-10-30

**Decision**: Constitution Principle VIII is amended (2.20.0). D-081 supersedes
rule 4 of D-062, "The early measurement is the factory's measurement", for
every future attempt. The factory runs its exact output-size and hygiene check
itself, natively, over the same frozen base, ignore rules, assembled
representation and declared ceiling each time it measures, and no other
measurement counts.

The implementer:
- is told the base, the write scope and the ceiling, and sizes the work to fit
  comfortably;
- is never given the factory's CLI, and never runs it as a stand-in: not from
  `PATH`, a host cache, a deployment tree or another checkout, nor, on Ergane's
  own repository, the worktree's own copy;
- treats a raw `git diff` or a file-size sum as an estimate, never the
  measurement.

Until every attempt is rendered by a factory carrying spec 269, a prompt may
still name an `ergane check output` command. The implementer does not run it,
says so in its evidence, and relies on the factory's native check.

Unchanged:
- D-062 rules 1, 2, 3 and 5: the ceiling is a last defence, growth reopens
  decomposition, required tests and negative controls stay, and a refusal
  points upstream. Raising a ceiling is still a separately justified operator
  decision.
- The native check, its inputs, its place in each target's declared `verify`
  order, its refusal and its feedback.
- `ergane check output` remains an Operator and release verb.
- Every limit, model, route, persona, retry count and verification step.

Spec 269 removes the command from the attempt prompt and states the base,
scope and ceiling instead. Histories recorded before it keep their original
prompt.

**Why**: Since #709 (2026-09-28) every attempt prompt has carried a literal
`ergane check output` command, and the agent sandbox provides no `ergane`.
- On Ergane's own repository the command ran the worktree's unfinished copy of
  the CLI, so the "exact" check was the code under construction, not the
  factory's.
- On every other target there was nothing to run. On 2026-10-30, plate-solver's
  epic-012 us1 ran a cached `ergane_cli` 0.8.0 wheel it found in the host's
  `~/.cache/uv`. Its us2 parked on a question asking the Operator to expose the
  deployed CLI.

D-062's purpose was early feedback over the factory's own bytes. The
builder-side run never gave that outside Ergane, and inside Ergane it gave it
only by running unreviewed code. The factory's native check already measures
every returned change. A target that declares `verify: [diff_check, gates,
judge]`, as Ergane does, has an over-ceiling change refused before any gate.
The Operator's direction on 2026-10-30 was: "I don't want the builders to have
the cli." Findings
`workgraph/attempt-prompt-tells-builders-to-run-an-ergane-cli-they-do-not-have`
and `cli/build-answer-lists-no-questions-for-an-epic-prefixed-id` were filed
the same day. Spec 269 fixes the first.

## D-082 · An organization-owned internal repository can host the native merge queue (decided)

**Date**: 2026-11-01

**Decision**: The constitution's Environment Constraints are amended (2.21.0).
A target repository is organization-owned and can host GitHub's native merge
queue: public, internal, or private under GitHub Enterprise Cloud. Internal
visibility joins what both eligibility doors admit: readiness at every epic
start, and `ergane init`'s wiring.

- An internal repository needs no plan read. GitHub offers internal visibility
  only to organizations owned by an enterprise account, so the visibility is
  itself the plan fact.
- Its organization ownership is still read from the forge, never inferred from
  the visibility.
- The visibility finding stays a fast refusal, not the proof that a queue
  exists. Readiness still reads the queue rule, the required checks,
  autonomous landing and the landing title on the landing branch.

Unchanged:
- every existing eligibility cell and its exact finding, refusal and remedy
  text, including D-007's private remedy and D-049's four predicate cells;
- Principle XI and D-057, D-059, D-077 and D-080: no subscription builder,
  scorer or account-execution target is added. `bryantharpeorg/ergane` still
  requires observed private visibility, and `bryantharpeorg/plate-solver`'s
  visibility is still not checked;
- deterministic gates, the independent gateway judge, native merge-group checks
  and protected landing.

Spec 270 makes the code change. The Environment Constraints line it replaces,
"target repos are public", was already stale: Ergane's own repository is
private, in an Enterprise Cloud organization.

**Why**: The Operator's direction on 2026-11-01 was: "the way the repo is
configured today, it doesnt support github internal repos. only public and
private." The same day, readiness refused `INTERNAL` even under an `enterprise`
plan: `describe_repository` reads the plan only for `PRIVATE`, and
`_readiness_visibility_finding` passes nothing else. Wiring's
`repository_can_host_merge_queue` admitted organization-owned `PUBLIC` only.
GitHub makes the merge queue available on public and private repositories under
Enterprise Cloud and on public repositories owned by organizations, and internal
repositories exist only under an enterprise account. `bryantharpeorg` is
enterprise-owned and permits internal repositories, so the factory's own
organization can prove the change live.

## D-083 · The Refinement Record's size bound rises from 64 KiB to 96 KiB (decided)

**Date**: 2026-11-19

**Decision**: `RECORD_LIMIT_BYTES` rises from 64 KiB to 96 KiB. A record over
96 KiB is refused as before, with a named refusal and no truncation.

Unchanged:
- the 256-story bound, and every structural and coverage refusal;
- the YAML-shape refusals that stop a small record expanding into an unbounded
  object graph;
- Principle VIII's diff and judge-input bounds (D-060, D-078), which this bound
  never shared.

**Why**: The Operator's direction on 2026-11-19 was: "For 64kb. Increase it to
96 or whatever." Two plate-solver drafts reached the bound after their design
reviews: 037-imaging-run at 65,440 B over 93 scenarios and 036-tracking-from-subs
at 65,015 B over 113 scenarios. Each still has a review round to fold. Spec 198
set the bound on review metadata only (198 plan.md, US2), and no other code reads
it.

The record is not outside model input, though. Prompt assembly pastes the whole
plan, record included, into every attempt's prompt, and each prompt is recorded
in the epic's workflow history. So the cost of a larger record is 32 KiB more
per attempt at most. That is small next to the plans that carry these records:
257 KiB and 266 KiB.

## D-085 · A Claude Code builder on the subscription route may declare its effort (decided)

**Date**: 2026-11-23

**Decision**: `reasoning_effort` is no longer Codex-only. A `claude-code`
persona on the subscription route may declare one of Claude Code's own levels
(`low`, `medium`, `high`, `xhigh`, `max`), and `ClaudeCodeAdapter` passes it as
`--effort <level>`. A level outside that set, and any effort on a Claude
gateway persona, is refused at the registry and again at the adapter.

Unchanged:
- every Codex rule, the judge's rules and `launch_allowance`;
- a persona that declares no effort, whose argv is byte-for-byte what it was.

The one test this replaces is the `claude-code`/`subscription` case of
`test_effort_does_not_silently_change_an_unqualified_route`
(`tests/test_builder_reasoning_effort.py`). It asserted the refusal this
decision lifts. `tests/test_claude_builder_reasoning_effort.py` now pins the
acceptance, and the refusals that remain.

(D-084 is taken by spec 271's open pull request, #920.)

**Why**: The Operator dispatched spec 142 with Claude Haiku 5.5 as the builder on
2026-11-23 and found it running at `medium`, the model's own default, against
Sol's `xhigh`. Nothing in the factory could say otherwise: the adapter passed no
effort and the registry refused one. The Operator's direction was: "i want to
restart it with effort extra high … operator PR to do that small tweak to effort
level then restart".

## D-086 · A work graph fans out unless an edge carries something (decided)

**Date**: 2026-11-23

**Decision**: Five changes to how a spec's story graph is drawn and run.

- **An edge names what it carries.** A spec opts in by declaring `consumes`
  on any story, and then declares it on every story. In an opted-in spec,
  every edge is a merge-edge that names the artifact the dependent consumes:
  a path, or a path and a symbol. The parent's task slice must name that
  artifact. A pass-edge is refused, because it puts none of the predecessor's
  code in the dependent's base. Both spec scaffolds opt new specs in. A spec
  that does not opt in compiles as before. Both scaffolds, and the
  refine-spec skill, tell the author not to add an edge for caution.
- **A contract story** (`kind: contract`) lands interfaces, types and stubs
  for its consumers. At least one story must consume it, and only by symbol.
  Its files are frozen for every story that waits on its merge. Such a
  story's prompt names them, a change to one is asked under
  `## OPERATOR QUESTION`, and an attempt whose diff changes one is refused.
- **069's slice-contention inference advises by default.** It orders a pair
  only when the target's manifest declares `slice_contention: order`. This
  changes 069's FR-007, which made the ordering edge mandatory. A spec may
  declare `slice_contention` in its frontmatter, and its declaration wins
  over the manifest's. `derive_workgraph`'s own default still orders. A manifest that cannot be
  read is not a declaration (constitution IX). Where two slices overlap,
  derivation and validation refuse, naming the manifest. They do not fall
  back to advice.
- **A collision that 069's free rebase cannot settle reruns only that node.**
  That is a free sync that conflicts, or a free-rebased tree the queue then
  rejects for its own checks. The node's branch is archived, and the node
  reruns from its first rung on the landing branch's current head. The rerun
  spends one of the landing's free rebases, carried into its next landing,
  and nothing from the ladder or the recovery cycles. A node is rerun at
  most once. This sits behind the patch marker `collision-rerun-v1`. A
  set-aside that fails pages the Operator offering only `KILL` and
  `KILL_EPIC`, because by then the tree is gone.
- **The graph's shape is stated.** `spec validate`, `spec derive` and
  `build status` report its width, its longest chain and its fan-out ratio.
  For `build status`, `epic_status` carries each node's edges as compiled.
  `spec validate` also names a file that three or more stories name and wait
  on each other over, where one contract story would shorten the longest
  chain by two or more stories. That is advice; nothing adds a story.

Unchanged:
- 069's free rebase, its bound and its rejection classifier;
- 258's ejection reading;
- the debugger's conflicted-sync recovery, wherever the rerun does not apply;
- `concurrent_with`, and the Refinement Record's disposition rules. Under
  advice, a `merge_order` disposition is satisfied by a declared merge-edge.
  The refine-spec skill and its packaged fixture are updated to say so;
- every landed and open spec.

Spec 272 makes the code change.

**Why**: Bryan asked on 2026-11-23 for a breakdown that favors parallel
fan-out, in four parts:
- a contract-first story;
- edges that name the artifact consumed, or else stay parallel;
- 069's ordering edges off by default, with collisions handled after the
  fact;
- a reported width.

He answered the Operator's proposed defaults with "agree with all of your
defaults". The Operator then narrowed five of them while drafting:
- the rule is opt-in per spec;
- a pass-edge is refused even with a name;
- a contract story is consumed only by symbol;
- the spec has four stories and no contract story of its own;
- an unreadable manifest refuses rather than advises.

Bryan confirmed all five the same day, before this entry landed ("Confirm
all five").

On 2026-11-24, before this entry landed, Bryan brought a second prompt for
wider fan-out. The Operator proposed folding four of its parts in, and Bryan
answered "Ok yes": the spec-level mode, the fan-out ratio and contract hint,
the caution sentence, and the frozen contract files. That made five stories.
The prompt's other parts were left out:
- its middle strictness level, which is `consumes` declared on the edge,
  since 069 refused to read "creates" out of prose;
- a contract story added automatically;
- a contract the planner writes during refinement, on which Bryan has not
  ruled;
- consumers stacked on an unmerged contract, which neither edge expresses;
- a lighter gate for an interface-only contract.

Counted that day across the 243 other specs in the tree, authors had written
396 merge-edges and 20 pass-edges, and none says what it carries. The rule is
opt-in because 70 specs had not landed, 46 of those declare edges, and 13 of
the 46 are `ready`. A mandatory rule would refuse every one of them.

A pass-edge is refused rather than allowed to carry a name, because the name
would be false. The dependent's base is cut from the landing branch before
the predecessor merges (`CONTEXT.md`, **Pass-edge**).

The ordering edge is a pessimistic lock. A file named in two task slices is
not a collision, and since 069 a collision that does happen costs a free
rebase, not an attempt. What 069's free path could not settle went to a
charged debugger cycle, which reconciles two trees. A fresh attempt on the
new head starts from the code that landed instead.

## D-089 · Antigravity is a third builder runner, on the subscription route, one attempt at a time (decided)

**Date**: 2026-12-06

**Decision**: A persona may declare `agent: antigravity`. Ergane then runs
Google's own `agy` binary headless in the node's worktree, with the prompt on
stdin as stream-json and the result read from stream-json on stdout. The runner
has one route, `subscription`, and takes Gemini models only. Ergane never
reads, copies or refreshes the Antigravity login. `agy` fetches it from the
desktop keyring over the session bus.

At most one Antigravity attempt runs on a host at any moment, under a lease of
its own, separate from every Codex lease. A second attempt waits or is refused
as busy, and is never charged an attempt.

Before each attempt takes the lease, Ergane reads `agy usage --output-format
json`, which spends no model turn. A missing login stops the node with a reason.
An empty Gemini bucket takes no lease and charges no attempt. The node waits
until the bucket's reset time, or six hours if that is sooner, and tries again.

Inside bwrap, `agy` reaches the keyring through a per-attempt `xdg-dbus-proxy`
that passes only `org.freedesktop.secrets`. Its socket is bound read-only at the
sandbox's `/run/user/<uid>/bus`. No other runner's sandbox gets a bus.

Unchanged:
- every Claude Code and Codex rule, route and lease;
- the judge, which stays on its own persona;
- every persona that names no Antigravity runner, whose launch is
  byte-for-byte what it was.

(D-087 and D-088 are taken by the open pull requests for specs 273 and 274,
#939 and #940.)

**Why**: Bryan asked on 2026-12-06 for "antigravity as a coder agent as well",
with a "similar single lease like codex has ideally. Think they ban you for
doing multiple." Google's Antigravity Additional Terms, read that day, permit
"using the Antigravity CLI in headless mode" and "calling it as a tool or
subagent from another harness". They forbid using Antigravity's OAuth tokens
outside the official runtime and pooling an entitlement across users. They say
nothing about concurrent sessions, so the one lease is prudence rather than a
term. Running the unmodified binary keeps Ergane inside what the terms permit,
and reading no token keeps it outside what they forbid.

The quota check is there because the measured quota is small for a builder.
On 2026-12-06, about 100,000 tokens of probes took the account's Gemini buckets
from 100% to 98%, while a Codex builder attempt on Ergane reads about 4.8
million prompt tokens. An empty bucket must stop a launch before it spends an
attempt.

The proxy is there because `agy` cannot log in without the bus, and the whole
bus would also reach the user service manager that runs the worker. The
residual risk is accepted, not removed. The Secret Service API is the
keyring's own API, so a builder can ask the unlocked login keyring for any
secret it holds, not only Antigravity's. Bryan sees this before any
Antigravity persona is added to the worker host.

## D-090 · A builder leaves the full declared gates to the factory's run after it stops (decided)

**Date**: 2026-12-06

**Decision**: A builder runs its story's focused development checks and its
development command, then stops. It does not run the complete declared gates
itself. The factory already runs them on the worktree as soon as the builder
stops, and that run is the handoff gate, as before. A task that tells a builder
to run the declared gates is satisfied by the factory's run. New scaffolds and
the refine-spec skill end a story at its development command.

This supersedes one sentence of 198 FR-001: the advice that a builder run "the
complete declared handoff gates" when its slice is ready. The rest of 198
stands:
- focused checks while editing;
- reruns after a relevant change or failure;
- no full gate after every task;
- `checks.handoff: declared_gates` and `checks.independent:
  declared_pipeline`, enforced by the refinement record exactly as before.

Unchanged: the factory gate, the judge, the pull request's CI and the
merge-group build.

**Why**: Bryan asked on 2026-12-06 to slim down "multiple rounds of full
regression tests in the pipeline". Each Ergane story ran the full suite four
times: the builder's own `parallel_gate`, the factory gate, the pull request's
hosted run and the merge-group build. Only the last gates landing. The
builder's run cost about 10 of a Sol attempt's 23 minutes on 270 US1, and 46 of
about 50 minutes for Haiku on 142, which ran it twice. It sits on the critical
path of every attempt and competes for the worker host's CPU with every other
node's gate.

The trade is accepted with a measurement. On 142 US1 the builder's own run
caught an enum-pinning test before the factory gate did, and without it such a
miss costs a failed gate and a retry. Spec 276's SC-003 watches the
first-attempt gate pass rate over the next ten stories, and the Operator
reports to Bryan if it falls below 70%. Refinement owns the size and reach of
each story's development command.

The pull request's hosted run is left to a later spec. Cutting it changes a CI
workflow that is frozen by a sha256 contract and pinned by six test modules,
and a defect there breaks the required check for every pull request.

## D-091 · A stale hosted timing hint is flagged, not failed (decided)

**Date**: 2026-12-06

**Decision**: `tests/test_251_balanced_shards.py` no longer fails when the
committed hosted timings cover fewer than 95% of the collected test modules. It
raises `HostedCoverageWarning`, which names the counts and the refresh command,
and the run continues. It still fails when no hosted timing observation is
declared at all. Every other assertion in the module stands, including the
extra spec's growth allowance, and the 780 s budget stays a flag.

The 95% of 251 US1-S4 remains a property of each refresh. `ingest_junit` still
refuses a refresh that misses any node of its run or that has a failed case.

**Why**: On 2026-12-06 the floor failed four pieces of correct work, each at
501 of 528 modules: 275 US1, 276 US1 and 276 US2 in the factory gate, and #941
in hosted CI. A committed hosted observation is complete for its own run, so
coverage under 100% only ever counts modules added since the refresh. Adding a
test module is the normal way to deliver a story. #944's refresh could not
reach the 276 nodes, because a node's worktree base is pinned when the worktree
is made. Each node that hit the floor cost a builder question and an operator
answer, and two moved their tests into modules that already had timings.

A module with no hosted timing is already planned safely. The planner charges
it the hosted unknown-group estimate, and every test still runs exactly once.
Only shard balance suffers, which the 780 s flag reports. Bryan asked for this
fix on 2026-12-06, so that a missing timing degrades the balance, not the gate.
That extends his 2026-10-15 ruling on the 780 s budget, for the same reason: a hard
bound failed builders' handoffs over a check outside their writes.

Until spec 277 lands, the Operator refreshes the hosted timings after a batch of
landings and counts a spec's new test modules at refinement.

## D-084 · An attempt carries only its own story's Refinement Record entry (decided)

**Date**: 2026-11-19

**Decision**: An attempt's plan section carries `plan.md` whole except its
Refinement Record. The record carries its top-level keys and the attempt's own
`stories` entry, as the author's own lines. Every other story's entry is left
out, and the plan section's preamble says so. 005's clarification, "full
plan.md", no longer covers the record. It still covers the rest of the plan.

- The cut is a slice, not a summary. No kept line is re-serialized, reordered
  or reworded, and the cut must re-parse to the record with `stories` reduced
  to that one entry.
- A record that cannot be cut that way fails assembly loudly, naming `plan.md`
  and the story. The offline assembly check runs the same cut, so
  `ergane spec validate` and the dispatch preflight refuse it before any key is
  issued. Nothing falls back to the whole record.
- A history recorded before the change renders its original prompt. The cut
  sits behind a new workflow patch marker.

Unchanged:
- the rest of the plan, the story section, the task slice and every other
  prompt section;
- the judge's inputs (D-037), which never included the plan;
- D-083's 96 KiB bound and every Refinement Record refusal.

Spec 271 makes the code change.

**Why**: The Operator's direction on 2026-11-19 was "Yes, draft it", answering
whether to draft the first of two options the plate-solver seat offered that
evening, with Bryan's approval of the asking. An attempt is verified
against its own story only, but every attempt carried every story's record
entry, both in its prompt and in the epic's workflow history.
Plate-solver's 035 finished with 8.1 MiB of history against Temporal's 10 MiB
warning. Cutting every record in Ergane's and plate-solver's `specs/` to one
story at a time gave 177 cuts across 50 plans, and every cut re-parsed exactly.
The largest removed 47.6 KiB of a 199.4 KiB plan. The seat's second option,
slicing plan prose by story tags in its headings, was not taken: a missing or
wrong tag would silently drop context an attempt needed.

## D-088 · Ergane fetches a landed story's CI evidence and rolls up a landed spec itself (decided)

**Date**: 2026-12-05

**Decision**: For a target that turns packets on, Ergane writes its own CI
evidence into the attestation journal. No seat writes there.

- **Intake at epic end.** For each node of an epic that ends `MERGED`, the
  worker asks the target's forge which runs tested the landed change:
  - the newest run of each workflow on its proposal;
  - the newest run of each workflow on its landing.

  It attaches each run's verdict, plus the artifact files the target's
  `packet.intake` rules match, under the category each rule names, then
  re-exports the story packet. This happens only when the target declares
  intake rules.
- **Through the forge seam.** The forge gains two reading operations:
  `landed_change_runs` and `download_run_artifact`. Nothing outside the
  forge's own modules speaks GitHub. This reverses the packet guide's
  statement that the CLI never fetches a URL.
- **A refusal is data.** Intake attaches nothing for a story whose runs did
  not all succeed, or whose matched artifacts have expired. It never changes
  a node's state or an epic's outcome.
- **Rollup on landing.** When the roadmap reaps a child that turns a spec
  landed, and that child was dispatched with packets on, it builds the
  rollup's input from the journal, the packet folders and the landed facts.
  It writes the spec packet into the spec's `_spec` folder.
- **Back-fill.** The Operator runs the same two functions for earlier stories
  and specs, with `ergane attestation intake` and `ergane attestation rollup
  --spec`.

Unchanged:
- native packet collection and finalization at each node's end;
- the rollup's one-spec-revision rule;
- `require_complete`, which is still read only at export.

Spec 274 makes the code change.

**Why**: Bryan made this the priority on 2026-12-05. Every landed story
should get a complete packet automatically and every finished spec a rollup,
"with no seat writing into Ergane's journal". The plate-solver seat had shown
the shape with glue scripts outside Ergane that write the worker's live
journal. A dry run on 069 US9 passed `attestation verify --strict`, and the
export refused while the SBOM was missing.

Intake runs at epic end rather than right after each merge:
- A node's task holds its slot until it returns. The scheduler wakes only
  when a task finishes.
- A merge-queue run can still be running jobs that aren't required when the
  merge happens.
- Waiting inside the node would delay its dependents. At epic end the runs
  are done.

Ergane-side fail-closed was left out on Bryan's ruling. The target's own
required GitHub check is the before-landing gate.

## D-094 · The operator becomes stateless, in four phases, starting with a wake that only records (decided)

**Date**: 2026-12-06

**Decision**: The Operator stops being one long-lived session. It becomes:
- a model-free wake that records Ergane's floor every two minutes;
- rows in `operator.db`, outside git, for what the Operator knows and was granted;
- short headless operator turns that act only through fixed scripts, within `operator/bounds.yaml`.

Any session in the operator checkout can then act within the bounds, so no
session is appointed and nothing is handed off. `operator/STATELESS-DESIGN.md`
describes the design. It is built as factory specs, one per phase:
- **Phase 0, spec 280.** The wake, in dry-run. It records snapshots and
  classified events, and acts on nothing.
- **Phase 1.** Asks, grants, queued actions, work and claims become rows, and
  the packet goes.
- **Phase 2.** The seat check is removed first. Then turns act, under
  `dontAsk` with an allowlist of wrapper scripts and no MCP servers: deadline
  turns for escalations first, then queued actions, then other events.
- **Phase 3.** The handoff skills, the seat memory and the packet are retired.

The wake reads only, imports only the standard library, and runs from the
current worker version's deployed tree. It records only Ergane's epics, chosen
by each epic's `target_repo` origin and never by id or spec number. Installing
its timer and repointing the session hook are Operator actions on Bryan's word.

**Why**: Every watcher lived in the seat's session, so when the session ended
nothing watched the floor. An escalation expires after an hour and expiry kills
the node: 269 US1 on 2026-10-31 and plate-solver 063 us15 on 2026-12-05 died
that way, unseen. Ownership was a session id, which made every new session a
handoff. The packet was one shared file, rewritten whole and near its 16 KiB
bound. Bryan asked on 2026-12-06 to "get to more of a stateless operator so I
dont have to do handoffs". He approved this design that evening ("i approve of
the design"), with no MCP server for now, and asked for it to be broken into
specs. Phase 0 only records, so one night of its events can be compared with
the away-log before anything is allowed to act.

## D-095 · Operator turns run on the Claude subscription, capped and checked in code (decided)

**Date**: 2026-12-08

**Decision**: Phase 2 of D-094, spec 282, runs operator turns headless, under
these limits:
- **The account.** Turns run on the Claude subscription, never an API key.
- **The usage ceiling.** Ordinary turns stop once the week's usage reads 50%
  or more. Deadline turns, for escalations and questions that expire, are
  exempt.
- **The caps.** 6 ordinary turns an hour, 60 a day, 30 minutes a turn and 10
  minutes a deadline turn.
- **The model.** Opus 5.5 at `--effort xhigh`.
- **Queued rows.** Running a granted queued row unattended needs a bound,
  `run_granted_queued_row`, which Bryan lands in `operator/bounds.yaml`. The
  daemon does no `git fetch`.
- **Telegram.** Operator asks reaching Telegram is a spec of its own.

The bounds are enforced in `operator/act.py`, which checks every press,
answer and queued run before it acts, rather than left to the model. The tool
allowlist in `operator/turn-settings.json` is proven by one real turn, a
release check, not by a unit test, because no test runs `claude`.

**Why**: D-094 left these limits open, and spec 282 could not be refined
without them. Bryan agreed with the Operator's recommendations on 2026-12-08
("yes agree with your recommendations. Opus 5.5 Extra as the model?"). The
caps and the ceiling keep unattended turns from spending the subscription that
the builders share. Deadline turns are exempt because an unanswered escalation
expires after an hour, and expiry kills the node.

## D-096 · PyPI publication is a switch, off unless the repository says so (decided)

**Date**: 2026-12-08

**Decision**: The release workflow publishes to PyPI only when the repository
variable `PUBLISH_TO_PYPI` is exactly `true`. Without it, a version tag still
requires the tagged commit's green `test` check (D-073), still refuses a tag
that disagrees with the declared version, still builds and validates the wheel
and sdist, and still creates the GitHub release with the canonical notes.
Nothing reaches PyPI. A version released without PyPI stays off it. A later
PyPI publication takes the next version number, with the variable set before its
tag is pushed, because a tag's run can be re-run only within GitHub's 30-day
window and the trigger admits only a tag push. The switch is a condition on the
`Publish to PyPI` step; the step, its trusted-publisher action and its place
after validation stay. Spec 283 makes the change and moves the release identity
to 0.9.0, which is released without PyPI.

**Why**: Bryan asked for an internal release on 2026-12-08 ("I want to cut a
release to whatever the next version should be but not publish it to pypi").
The repository is private, so its GitHub release reaches only people with
access to it. Commenting the step out, which Bryan first suggested, would fail
`tests/test_release_path.py`, which requires the step, and would need a code
change every time the choice changes. A switch keeps the tested release path
whole and makes each release's choice a setting.

## D-097 · Operator state is written to operator.db as it happens, and the brief shows every open item and nothing finished (decided)

**Date**: 2026-12-09

**Decision**: Bryan set these requirements on 2026-12-09, in his words:
- "I don't want handoff files. The new Ergane design replaces the operator with
  database state, and that's the path I want."
- "I want to be sure that any time a session is ending or going idle, it also
  writes its current state into Ergane's database, so nothing is lost between
  sessions. ... for example writing each decision, answer and grant to the rows
  as it happens, with SessionEnd and Stop hooks as a backstop."
- "I don't want any information to not show up. I also want it to show only
  current, active information, and the brief must not keep growing over time:
  things pop off when they're finished. ... no hidden cap, a short line per open
  item, finished asks, spent grants and closed work dropping out on their own,
  and stale items flagged for me to close or keep."
- "The brief measures its own size as it's built. If it passes a configurable
  percent of the total available context window, it prints a loud warning at the
  top. The warning shows which sections or kinds of items take the most context,
  with sizes, and lists stale items that could be closed. Nothing is hidden or
  dropped because of the warning."
- "Like /context shows how a context window is filled, I want a command or skill
  I can run on demand that prints everything in the Ergane session brief ... It
  should show every section and item, with each section's size, and work with
  any provider, not only Claude Code."

Spec 285 is drafted to meet these requirements. The draft put seven design
choices to Bryan as open questions in the spec's plan: whether a prompt's text is stored, how long prompt records are
kept, what the done check reads, what fires the size warning, whether writing a
row reconciles a session, whether the brief may write two derived files, and
whether every prompt is recorded or only the Stop and SessionEnd hooks run.

Bryan answered all seven on 2026-12-09. He took the draft's default for the
first five and the seventh: no prompt text is stored; a reconciled prompt is
kept 30 days; the done check makes live reads; only the percent of the window
fires the size warning; only `reconcile` reconciles a session; and every
prompt is recorded through `UserPromptSubmit`. To the sixth, whether the brief
may write two derived files, he said yes, on a condition, in his words:
- "for further clarification. if its more efficient for you to pass via a temp handoff file from db to session tahts fine, i dont want to have to use them myself"
- "as long as its in a temp directory and is an ephemeral file"

So the brief's two files are ephemeral, in a private temporary folder rather
than under `~/ergane-ops`. They are plumbing from the database to the session,
which reads them. Spec 285's FR-022 holds the details.

The Operator steps spec 285 names wait on Bryan's word once it lands. None is
decided here:
- his edit to `operator/bounds.yaml`, so that `how_to_ask` and `keep_records`
  name `rows.py` and its verbs instead of the packet, made before the `Stop`
  hook is wired;
- wiring the session hooks and the brief's three parts into the operator
  checkout's `.claude/settings.local.json`;
- a `CLAUDE.md` line for recording each decision, answer and grant as it
  happens, keeping current or closing the work rows the session records or
  touches, and reconciling before a turn ends;
- retiring or rewriting the installed `ergane-operator-handoff` skill;
- installing the brief's inspection skill.

**Why**: The brief hid rows. On 2026-12-09 it showed 12 of 16 open asks and 3
of 4 open work rows. Its own cut at 12,000 characters was already past Claude
Code's 10,000-character limit on a hook's context, beyond which the context
becomes a file path and a 2,000-character preview. A decision reached
`operator.db` only if the session wrote it before it ended. The operator packet
has been frozen since its import into rows, and the bounds still say to record
asks in it.

## D-098 · A test never spells out a third-party tool's message (decided)

**Date**: 2026-12-11

**Source**: Bryan, 2026-12-11

**Decision**: The constitution's Principle II is amended (2.22.0). A test or
check does not assert on, or match against, the human-readable wording of a
message from a tool Ergane does not own, git first of all. That wording changes
between releases and locales. A test keys instead on something the tool
guarantees:
- its exit status;
- a documented machine-readable mode, such as `--porcelain`, `-z` or a
  documented error code;
- or, where the point is that the tool's message reaches Ergane's evidence, the
  message itself, asked of the tool at test time under the same argv and
  environment and asserted to arrive verbatim, as #894 does.

What Ergane writes itself, such as its markers, its refusals and the paths it
names, stays Ergane's to assert on. This supersedes nothing. It narrows
Principle II beside D-054, which already keeps a test off ambient host state.
This entry rewrites no existing test that asserts on a tool's wording.

**Why**: The same assertion failed twice, once on each of two git releases.
- **084/us1, #282, 2026-08-22.**
  `test_an_unreadable_snapshot_is_evidence_not_a_clean_worktree` asserted that
  the gate's output tail carries `/nonexistent-ergane-084`, the missing gitdir
  that git echoes for a dangling gitfile. Git 2.43, where the story was built,
  echoed it. The merge-queue runner's git printed
  `fatal: not a git repository: (null)` instead, and the queue refused the
  branch on that one assertion. `d25ad8a7` narrowed the assertion to
  `fatal: not a git repository`, the part both releases printed. That was
  still git's wording.
- **Git 2.56.0, 2026-10-28.** Git 2.56.0 reworded the refusal for the same
  gitfile to
  `fatal: gitfile does not point to a valid repository: <worktree>/.git`.
  GitHub's runners were rolling to it: #893's full run had six of eight
  partitions on 2.56.0, and full-3, which holds this test, was one of them. The
  test failed there while the gate behaved correctly: `DIRTIED_WORKTREE`,
  failing closed, with a list returned. #894 (`6192e242`) runs the snapshot's
  own call, `git -C <worktree> add -A` under `scrubbed_env()`, and asserts that
  git's stderr arrives verbatim in the tail.

The first fix kept the part of git's message that had not changed yet, and the
next release changed it. The finding
`ci/a-test-that-spells-out-gits-own-wording-breaks-on-the-next-git-release`
recorded the second failure and named this rule as a candidate for the
constitution. The Operator asked Bryan on 2026-12-09 whether to promote it, and
he approved it on 2026-12-11.

A check that classifies a tool's output by its prose fails the same way. Before
078-US1 (#271), `tests/test_gh_argv_contract.py` called a `gh` argv refused only
when stderr held one of three phrases. `gh` 2.45.0 refused the poller's
`baseRefOid` field with `Unknown JSON field`, which matched none of them, and
the check reported acceptance (finding
`mergequeue/the-gh-argv-contract-test-classifies-a-rejected-json-field-as-acceptance-so-a-dead-poller-ships-green`).
078-US1 classifies by the exit status instead.

## D-099 · The operator serves every repository Ergane builds, starting with plate-solver (decided)

**Date**: 2026-12-09

**Decision**: Bryan set this requirement on 2026-12-09, in his words, when he
asked for the database-backed operator of specs 280 to 285 to be drafted for
other repositories:
- "Yes, draft it. that was the primary point of this was to help me with plate-solver ha. but it should work like this for ergane AND any other repo that ergane builds"

"It" is the operator those specs build: its bounds; its asks, grants, queued
actions and work as rows in `operator.db`; the brief built fresh from those
rows when a session starts; the session hooks that record each prompt, stop
and end; and the wake's events and bounded turns. D-097's rules still bind it:
no handoff files, and a file passed from the database to a session only when it
is ephemeral and in a temporary folder.

Spec 286 is drafted to meet this requirement. Its plan put ten design
choices to Bryan as open questions, each with the draft's default: one
database or one per repository; where another repository's bounds live; how
the scripts reach a host with no Ergane checkout; whether wiring is a separate
verb or part of `ergane init`; Codex hooks; whether a session sees other
repositories' asks; the order of plate-solver's move; whether lanes and turn
limits are shared across repositories; what another repository's turns may
do; and whether the hooks are merged settings entries or a Claude Code plugin.
No Operator step the spec names is decided here.

**Answers (2026-12-09).** Bryan answered all ten the same evening by picking
options. To the questions numbered 1 and 4 to 10 in spec 286's plan he picked
the draft's default, labelled "One shared (draft default)", "Separate verb
(draft default)", "No Codex hooks (draft default)", "Counts only (draft
default)", "Seat moves itself (draft default)", "One shared set (draft
default)", "Observe and ask (draft default)" and "Merged settings (draft
default)". To question 2, where another repository's bounds live, he first
wrote: "minus the path getting exposed, B sounds better? Your thoughts? coudl
we put the actual path in an environment variable/secret/etc?" Asked again, he
picked "In repo, env paths (Recommended)": "operator/bounds.yaml in each repo,
with no host paths: placeholders like ${ERGANE_OPS_DIR} filled from the
environment at read time. Plus a gate refusing any factory node diff that
touches operator/bounds.yaml. The policy text becomes public; it holds no
secrets." To question 3, how the operator scripts reach a repository's hooks,
he picked "Ship in the package": "Package operator/ into the wheel and run it
via an `ergane operator` verb, so a wheel-only host works. About one more story
(~30 KB)." How spec 286 builds on these picks is its plan's design, not part
of this decision.

**Answer (2026-12-10).** The draft then raised an eleventh question in spec
286's plan, numbered 11: which `ergane` runs every installed repository's
hooks, and install's and uninstall's `rows.py`, on a host where every `ergane`
is an editable install. It offered four options, (a) to (d), with (a) as the
draft's default. Bryan answered "A", picking option (a), "a stable `current`
link". How spec 286 builds on it is its plan's design, not part of this
decision.

**Answers (2026-12-12).** Two more questions followed at 5:42 AM, and Bryan
answered them in his words: "1. A" and "2. B. Go ahead and draft the follow up
spec as soon as you can". "A" picked option (A): another repository's
deadline-class events, its escalations and near-expiry questions, start turns
on the deadline lane under its rules, as Ergane's do, in place of the ordinary
lane the draft first gave them. "B" picked option (b): "land 286 with A+B, then
a focused follow-up spec", where (B) keeps an escalation or question a turn
candidate while it is still waiting, not only for an hour after the wake
first saw it. The follow-up is spec 289: checking each repository's actions
against its own bounds, and giving each repository its own turn limits inside
the shared usage ceiling. Until it lands, the "One shared set" and "Observe
and ask" picks above stand, and plate-solver stays on its packet seat.

**Why**: Everything the operator built so far serves the Ergane checkout only.
The brief injects only when a session's folder is that checkout, the rows have
no repository, the wake records every other repository's epics as `other` and
skips them, turns act only on Ergane's targets, and the only operator hook on
the host is the brief's hand-written entry in the Ergane checkout's untracked
settings.
plate-solver, the first repository Ergane builds other than its own, is run by a
seat whose state lives in an operator packet, a 757,698-byte README and 25
successor prompts: the handoff files D-097 replaces.

## D-100 · A subscription judge may run Claude Code as well as Codex, on any target, with a loud gateway fallback (decided)

**Date**: 2026-12-12

**Source**: Bryan, 2026-12-11

**Decision**: Constitution Principle XI is amended (2.23.0). Four things change
for the `judge` persona's subscription route, and nothing else:
- A judge may declare `agent: claude-code` on `route: subscription`, beside
  `agent: codex`. It is a completion transport at the same scoring seam: the
  same ordered criteria, measurements and diff, the same strict parser and
  bounded re-asks, a declared model and effort, a timeout of 1–600 seconds,
  read scope and no worktree. It runs the unmodified `claude` binary headless
  with no tool offered, no user, project or local settings file, no
  `CLAUDE.md`, no MCP server, no skill and no saved session, in an empty
  scratch home, one turn at most. It authenticates only with the
  worker-declared `CLAUDE_CODE_OAUTH_TOKEN` the subscription builders use.
  Ergane never reads, copies or refreshes the operator's interactive login,
  and never uses an API key.
- A subscription judge, Codex or Claude Code, may score any target Ergane
  builds; it no longer requires a target observed private. This supersedes
  D-059's "refuses a subscription scorer for targets not observed private";
  the words "for private work" in D-059's "Live account-backed scoring stays
  on the trusted operator host for private work, outside CI", whose rest
  stands (live account-backed scoring stays on the trusted operator host,
  outside CI); and the scorer clause in the lists of what D-077 and D-080 left
  unchanged.
- Either scorer, like the gateway judge, is the independent judge D-077 and
  D-080 require before a subscription builder lands. That holds for Codex
  subscription builders and for Claude subscription builders on the scorer's
  own account. No builder and judge pair is refused for sharing a runner or an
  account.
- A subscription judge may declare one gateway `fallback` model. When the
  subscription scorer's first scoring call of an attempt ends in an outage
  (its window exhausted or rate-limited, an authentication failure or a
  revoked or missing token, the CLI missing, crashing or exiting nonzero, its
  timeout or its output cap, as Ergane classifies it where the transport
  refuses, never from a tool's message text), the gateway judge scores the
  node with that model, in a scoring job of its own. An isolation refusal (a
  tool attempt, a second message or turn, a permission denial, read from the
  CLI's documented result fields even when it exits nonzero) never falls
  back: it stays UNAVAILABLE, a security signal, and is reported as a refused
  fallback. Neither does a re-ask that ends UNAVAILABLE, so an answer the
  scorer already gave is never discarded. The fallback is never silent: the
  verification record names the model that scored and the unavailable reason,
  the node's status shows it, and the worker logs a warning. Actual judge
  agreement is still required, so an unavailable or failing fallback cannot
  yield a PASS. With no fallback declared, an unavailable scorer stays
  UNAVAILABLE. This supersedes D-059's "no fallback" for a declared gateway
  fallback, and Principle XI's "without provider keys or fallback" to the same
  extent.

Unchanged:
- the gateway judge is the default; switching the live registry's judge is an
  Operator step decided at release;
- no judge's outage yields a PASS, and the subscription transports themselves
  try no other credential or provider;
- deterministic gates, native merge-group checks and protected landing; the
  judge never runs in CI;
- every builder route and target of D-077 and D-080, D-057's PaperPelican cell
  and D-079; account usage stays unknown where unavailable;
- no raw stderr, transcript, cost or credential is recorded.

**Why**: Bryan, 2026-12-11: "i want a claude code judge that works like the
codex judge. i also dont want to keep it to private only. we can expand to any
repos unless theres some security risk." Asked whether that means any target,
whether a subscription scorer counts as the independent judge, and what
happens when the shared window runs out, he answered "Yes", "Yes for both" and
"Loudly fall back". The judge reads only what Ergane assembles: a diff an
Ergane builder wrote, criteria from the target's landing branch and Ergane's
gate output, never an outside pull request, issue or fork. It holds no tool,
so the content can at most steer a verdict, which the gateway judge is exposed
to as well and the gates and merge-group checks still bound. Visibility
decides who else can read that content, not what the judge reads, and a pull
request carries only the judge's outcome. The private rule had already
drifted: D-059's own pilot, PaperPelican, now reads internal and is refused by
it. Bryan accepted the residual: on a target whose merged content others
write, enforcement that text triggers lands on the account that also runs
operator turns and the Claude builders. Spec 288 lands the code.

## D-101 · Each repository's operator acts under its own bounds and turn limits (decided)

**Date**: 2026-12-12

**Decision**: Bryan asked why plate-solver's operator is not treated just like
Ergane's, and said he expects each repository Ergane builds to be kept apart
from the others. Spec 286 gives every repository its own rows, brief, bounds
file, checkout and wake events, and keeps two things unequal: only Ergane's
turns may press an escalation button, answer a question or run a queued row
(286's decision 9, "Observe and ask"), and every repository shares one
ordinary turn at a time and one set of hourly and daily limits (286's decision
8, "One shared set"). On 2026-12-12 at 5:42 AM Bryan chose to land 286 first
and to put both into a focused follow-up spec, in his words:
- "Go ahead and draft the follow up spec as soon as you can"

Spec 289 is drafted to meet this, and supersedes 286's decisions 8 and 9 for
what it builds:
- each repository's turns press, answer and run queued rows only as that
  repository's own landed bounds allow, checked in code, and never as another
  repository's allow;
- each repository has its own ordinary turn and its own hourly and daily
  limits, inside the one usage ceiling, which stays shared because it is read
  for the one Claude account (D-095).

On 2026-12-12 at about 7:07 AM Bryan answered three questions the Operator put
to him from the review of spec 289's first draft, in his words:
- "1. Rec"
- "2. Yes"
- "3. Yes"

The first accepted the recommendation that spec 289, not 286, decide whose
epic the operator thinks it is: which repository an epic belongs to, and which
repository's GitHub repository a turn's bounds are read from, come from values
the operator records and no factory node can write, never from git
configuration in a target's `.git`, Ergane's own included. The second is that
Ergane's existing `escalation_buttons` entry allows both presses its scope
names, RETRY while the ladder has budget and node-only KILL when it has none,
so Ergane's bounds need no edit; a repository's bounds may name a narrower
set. The third filed the exposure that predates 289 as the finding
`hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is`.

Later the same morning Bryan answered three more, each by taking the
recommendation: "3. yes" and "4. yes" at about 10:55 AM, and "ok, yes,
recommended" at about 11:10 AM. Each repository runs at most two deadline
turns at a time, with no usage read. A session's brief reads another
repository's bounds from GitHub, as `act.py` does. plate-solver's move
waits for spec 289 and, on Bryan's later answer (2026-12-12, 7:22 PM, "3. B"),
also for the git-config hardening spec, landed and deployed: a node that can
write its target's `.git` can plant code git runs outside its sandbox
(finding `hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`).
And while Ergane's operator row has no recorded
target, every wake is recorded unavailable, with the command that records it,
so no Ergane escalation is lost and no repository's turn starts until it is.

How spec 289 builds these, its defaults, the names its bounds entries take,
the records it reads and its order of Operator steps included, is its plan's
design, not part of this decision. No Operator step is decided here.

**Why**: Spec 286 kept the two rules because `operator/act.py`'s press and
answer rules are coded from Ergane's own bounds, and a bound written as prose
cannot be checked in code, so another repository's turns could only observe
and ask; and because one ordinary turn at a time kept the host's actions
serialized. With plate-solver about to move off its packet seat onto rows,
that left its operator unable to do what its own standing approval already
allows, and let one repository's busy floor hold every other repository's
turns. Once two repositories' turns can act, which repository an epic belongs
to decides whose floor a turn acts on, so it cannot rest on a value a node of
either repository can rewrite.

**Number**: D-100 is spec 288's, whose entry landed with that spec on the
buildout branch at `324b4bf4` (#1019), so this entry takes D-101, the number
after it. The number was re-checked against the landed log at `2a573a7d`,
when 289 was rebased for its flip (289's plan, trap 1).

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

## D-125 · Four decision numbers name two entries each; this says which one a citation means (decided)

Decided 2026-12-23, during the bug bash of that date, under the operator's
general instruction to fix open bugs. The operator has not ruled on this entry
individually. It is bookkeeping: it supersedes nothing, and no older entry is
edited or renumbered.

1. **What each repeated number means where it is already cited.**
   - D-036 is both "Landing attribution: declare the branch and read history
     honestly" and "A scheduler that dies says so: roadmap failure reporting is
     evidence-first and throttled". No code, test or standard cites the number.
   - D-037 is both "The `ergane` CLI supersedes the four legacy console scripts
     and their divergent exit-code tables" and "The judge sees the diff and
     nothing else: acceptance criteria must be provable from it". Every citation
     in the tests, the docs and the constitution means the second.
   - D-045 is both "The sanctioned exception to "no human-written production
     code": explicit, visible, and counted" and "Test-time isolation from the
     live evidence store is enforced, not conventional". Every citation in the
     code, the tests and the docs means the second.
   - D-046 is both "Loop composition is declared data; environment-constraints
     wording amended" and "The forge is an adapter, and GitHub is the reference
     implementation". The constitution's 2.4.0 history note means the first. The
     code and the tests mean the second.
2. **A new citation of one of these four numbers adds the entry's title.** So
   does an entry that supersedes one of them.
3. **New entries go at the end of the file.** The descending block at the top,
   from D-049 down to D-036, is history and stays where it is. The numbers at the
   end are not in order either, so the last entry does not show the highest one.
4. **A new entry takes the number above the highest one in the file**, skipping
   any that an open draft already claims. `tests/test_decision_log.py` fails when
   a number is used twice. The merge queue tests the merged tree, so it also
   catches two pull requests that took the same number.

**Why**: "Take the next free number" could not be done by reading the end of the
file, and four numbers were taken twice before anything checked. A number that
names two entries can be neither superseded nor cited without guessing.

## D-126 · A compiled work graph is a local build output and is not committed (decided)

Decided 2026-12-23, during the bug bash of that date, under the operator's
general instruction to fix open bugs. The operator has not ruled on this entry
individually. It narrows one sentence of D-025 and leaves the rest of that entry
standing.

- `specs/<spec>/workgraph.json` is ignored by git in this repository. The 100
  copies that were committed are removed; git history keeps them, and
  `ergane spec derive <spec-dir>` writes a current one.
- D-025 said the compiled artifact stays "inspectable and diffable next to the
  spec it came from". It still sits there on the machine that derived it. What
  is reviewed and compared in git is the spec's `## Work Graph` section.
- `workgraph-remainder.json` files, which record how some early epics were
  dispatched by hand, and the graphs under `tests/fixtures/` stay committed.

**Why**: 100 of about 260 specs had a committed copy, and none had been added or
refreshed since September. At least twelve no longer matched their spec, and
none named a target repository path that belongs to this host. `ergane build
reset <epic-id>` acts on the path that file names when it is there, and compiles
the spec itself when it is not.

## D-127 · A readiness check sends no message unless asked, and `ergane init` spends no token (decided)

**Date**: 2026-12-23

**Source**: Made during the 2026-12-23 bug bash, under the operator's general
instruction to fix the open bugs. The operator has not ruled on this decision
individually.

**Decision**: The escalation check in the control-plane battery asks Telegram
two questions that send no message: which bot the token belongs to (`getMe`),
and whether that bot can see the configured chat (`getChat`). It passes when
both answer. It delivers a test message only when
`ergane install --verify --send-test-message` asks for one, and then the check
also fails if that message does not arrive. No other caller of the battery can
ask: `ergane init`, its `--wire` and `--check`, the write paths of
`ergane install`, and the engine upgrade never page anyone.

This replaces spec 033's third verification scenario, "a test message is
delivered through it and the finding names the transport and what was
delivered", for every run without the flag. The spec's text stays as it landed.
The deferral it records, that delivery and expiry are proven by 041's lifecycle
and not here, is unchanged and is still printed.

`ergane init`, `--wire` and `--check` also leave the LLM check un-run. It mints a
key and completes a token on every alias, so it stays with
`ergane install --verify` and with the write paths of `ergane install`. The
`control_plane` line in the readiness report names the check it left out and the
command that runs it, does not count it as passed, and still fails when nothing
ran at all. The escalation check stays in, because it now sends nothing.

**What it gives up**: seeing a chat does not prove the bot may post in it. The
finding claims only that the bot can see the chat, says no message was sent,
and names the flag that settles the rest. A repository can also read as ready
while a model alias is broken; `ergane install --verify` is the check that finds
that out.

**Why**: One operator repairing one install received eight messages in thirteen
minutes from checks meant to be run again and again. That trains an operator to
mute the only channel on which the factory asks for a decision. Draft spec 138
proposed keeping one delivery per install, remembered in a file beside the
config. An explicit flag removes the same harm with no record to write, key or
lose.

**Number**: The landed log ends at D-124 at `5d6ccb5a`. Each lane of the bug bash
was given its own number so that none collide, and this one was given D-127.

## D-128 · While a pull request is in the merge queue, the queue's checks decide its landing (decided)

**Date**: 2026-12-23

**Source**: The 2026-12-23 bug bash. The operator gave a general instruction to
fix open bugs; the operator has not ruled on this entry individually.

**Decision**: A landing whose pull request GitHub positively reports as being in
the merge queue is not rejected for a red required check on the pull request
itself. The poll keeps waiting, and the queue's own answer ends the wait: the
merge lands it, or an ejection event sends it down the route 258 gave that
event. Everything else reads as before:
- a merged, closed or conflicted pull request is decided first;
- a red required check on a pull request that is not queued, or whose
  membership is unknown, is still `CHECKS_FAILED`;
- the stall window still runs while the pull request is queued.

This narrows 258's FR-006, which kept a red required check ahead of every queue
reading, for the one shape where the queue reading is a positive one. A
cancelled or timed-out required check, which 247 ends the node on, also waits
while the pull request is queued.

**Why**: The two sets of checks test different things. The pull request's own
run tests the branch head; the merge group's run tests that branch merged with
everything ahead of it, and it is the one GitHub merges or removes on. On
2026-11-03 plate-solver's pull request 171 was in the queue when its own run
failed on an unrelated flaky test. The poll recorded that it was queued and
still paged the operator about a rejection; the queue merged the pull request
nine minutes later.

**Number**: The bug bash reserved D-128 and D-129 for its landing fixes, so
D-127 may still be open or in another change.

## D-129 · A landing whose recovery is spent can offer its verified tree again, when an operator says so (decided)

**Date**: 2026-12-23

**Source**: The 2026-12-23 bug bash. The operator gave a general instruction to
fix open bugs; the operator has not ruled on this entry individually.

**Decision**: When a red required check rejects a landing whose automatic
recovery is spent, and the worktree still holds the tree that passed its gates
and its judge, the page offers `RETRY`. There it means "offer that tree again":
the target branch's head is merged in, the tree goes back to the queue under the
verdict it already earned, and it goes on a new commit so the forge runs the
checks again. It issues no key, runs no agent and spends no attempt. One node
may have this twice.

It is offered from that one page. A recovery attempt that failed, a sync that
failed in the worktree or that conflicted, and a landing rejected for a conflict
still page with the endings only. If the target has moved so that the tree no
longer merges cleanly, the same press starts one recovery attempt, and the page
says so. If the target branch could not even be fetched, nothing has touched the
worktree: the press is not counted, and the same page is raised again with the
reason.

This adjusts 079-US1's FR-002, which offered `RETRY` on a landing page only while
a recovery cycle remained. Its rule holds: a button is shown only when pressing
it does something. What changed is that this page now has something it can do.

**Unchanged**: the first rejection on an unmoved base is still charged as the
node's own; silence for an hour still ends the node; D-044 still leaves the
judgment that a red is a flake to an operator, and nothing re-offers a tree
without one.

**Why**: A required check can fail for a reason that is not in the tree. On
2026-11-02 a security advisory published overnight failed one of plate-solver's
required checks twice, on a node whose change touched neither the dependency nor
its lock file. The page offered `KILL`, `PAUSE_EPIC` and `KILL_EPIC`, the hour
ran out, and six stories ended KILLED. The repository's own fix was a small pull
request, and the stories were then built again from the start.

**Left open for the operator**: whether silence on this page should pause the
epic instead of ending the node, as it does for a dead credential (095-US2).

## D-130 · A judge whose every reply is unreadable is unavailable, not a FAIL (decided)

**Date**: 2026-12-23

**Source**: The 2026-12-23 bug bash, under the operator's general instruction to
fix the open bugs. The operator has not ruled on this entry individually.

**Decision**: This extends D-124. When the judge has used all of its attempts
and the last reply still cannot be read as a verdict, the judge counts as
unavailable. The attempt was not scored, so on the ladder's verification it is
held for a re-score under D-124's rules and spends no attempt. The parse failure
is the reason the escalation names. The re-asks stay bounded as before, the
refusal is not retried by the activity, and it never starts D-100's gateway
fallback. This supersedes the rule in spec 002's judge contract that an
exhausted malformed reply is a FAIL.

Unchanged:
- an unreadable reply with judge attempts left is still a re-ask;
- a readable FAIL or RETRY still decides, on the last attempt as on any other;
- an unreadable judge never passes a story;
- a landing recovery, an operator's external completion and the complete-input
  path do not hold. There an unreadable judge fails the attempt, as an outage
  already does;
- an epic that had already scored a story before D-124's hold existed, and is
  still running, cannot hold and passes an outage on the gates alone. There an
  unreadable judge stays a FAIL verdict, so that the rule above about never
  passing a story is true of those runs too.

**Why**: On 2026-08-16 a model's trailing comma was recorded as a verdict
against spec 048's US3. The same diff, scored again, passed on every scenario. A
story was charged for the judge's own fault, and its next builder was told about
JSON instead of about its work. D-124 separated "could not look" from "looked,
and it is wrong" for an unreachable judge and left this case out.

**Number**: D-130 was reserved for this fix during the bug bash. D-125 to D-129
are left for work already in flight.

## D-131 · A story never changes another spec's criteria (decided)

**Date**: 2026-12-24

**Source**: The 2026-12-23 bug bash, under the operator's general instruction to
fix the open bugs. The operator has not ruled on this entry individually.

**Decision**: The output check refuses a story's diff that changes, deletes or
renames `spec.md`, `plan.md` or `tasks.md` of any spec beside the one it was
dispatched on. Spec 137 refused only the dispatched spec's own three documents.
It let another spec's pass, called refusing them "a different rule with a
different blast radius", and filed that gap as an open finding. This entry closes
it.

- A new spec directory is still allowed, so a story can be dispatched to write a
  spec. So is another spec's evidence.
- A document that changed only because the node merged the landing branch is not
  refused. One that the node then put back the way it was is.
- When a new spec overrides part of a landed one, the operator annotates the
  landed spec, not a story. In spec 130 two stories were told to add such notes
  to 011 and 073. That practice ends here, and the refine-spec skill says so.
- An operator's hand-back goes through the same check, so it cannot carry such an
  edit either. The operator makes it in a pull request of its own.

**Why**: `7d9f2079` (009, US2) landed edits to six other specs' `spec.md`. Those
documents are what other stories are judged against, so a story could make
another one easier and nothing would say so. Of the story commits since 2026-08-01
that changed another spec's documents, the last is from 2026-09-07, so the rule
would not have refused any recent story.

**Number**: D-131 was reserved for this fix during the bug bash.

## D-132 · A gateway judge's declared fallback scores when the judge cannot (decided)

**Date**: 2026-12-24

**Source**: The 2026-12-23 bug bash, under the operator's general instruction to
fix the open bugs. The operator has not ruled on this entry individually.

**Decision**: This extends D-100's fallback rule, which covered a subscription
judge only, to a judge that scores through the gateway. When the first scoring
call of an attempt ends in an outage, and the entry declares a `fallback`, that
model scores the attempt in a scoring job of its own, with its own key, retries
and re-asks. An outage here is what the scoring activity would retry: a gateway
or model that refuses, times out, or cuts its reply off, once those retries are
spent.

- It is as loud as D-100's. The verdict names the model that scored and why the
  first could not, the story's status line says so, and the worker logs a warning.
- Actual agreement is still required. A fallback that fails the work fails it, and
  one that is unavailable too leaves the attempt held under D-124. So does one that
  could not be asked: a gateway that is down issues it no key, and the page says so.
- `fallback: null` still means none: the outage is held for the operator. A fallback
  that names the judge's own model means none as well, because the same model would
  be asked twice.

Unchanged:
- a judge that answered is never second-guessed, so a FAIL, a RETRY and an outage
  on a re-ask start no fallback;
- an unreadable judge starts none either (D-130), nor does a missing key or a
  refused readiness check;
- the complete-input path asks the one model its grant names;
- an epic that had already met such an outage before this shipped keeps the old
  answer for the rest of its run, because its history has to replay.

**Why**: The registry accepted the field on a gateway judge, the install interview
asked for it, and nothing used it. The judge's key was even issued for both
models. An operator who had declared one saw every story held on an outage the
declared model could have scored through.

**Number**: D-132 was reserved for this fix during the bug bash.

## D-133 · The worktree's manifest parser runs in the gate sandbox or not at all (decided)

**Date**: 2026-12-23

**Source**: The 2026-12-23 bug bash, under the operator's general instruction to
fix the open bugs. The operator has not ruled on this entry individually.

**Decision**: This extends D-042, which has the gates ask a worktree's own
manifest parser, as a subprocess, before the worker's. That subprocess now runs
inside the same bubblewrap boundary as the gates. When the boundary cannot be
had, because bubblewrap is missing or the sandbox refuses, no process is started:
the worker's installed parser decides, and the reason is part of any
`CONFIG_ERROR` that follows. The worktree's Python is never run on the host
instead.

The rest of D-042 stands: a subprocess and never an import, the file-existence
probe first, and two separate streams, because stdout carries the protocol.

**Why**: The parser is a file in the directory an agent may write for its whole
attempt, and `uv run` also reads a `pyproject.toml` the agent may write. Run on
the host, either one gave the agent's code the operator's own access at the next
verification: ssh keys, git and `gh` credentials, everything under the home
directory. Every story in this repository took that path, because this
repository is the one that has such a file.

**What it gives up**: On a host with no working sandbox, a story that teaches the
parser a new key and uses it is judged by the worker's parser and refused. Its
gates could not have run there either.

**Number**: Each lane of the bug bash was given its own number so that none
collide, and this one was given D-133.

## D-134 · A sandboxed agent asks through one writable directory of its archive (decided)

**Date**: 2026-12-23

**Source**: Made during the 2026-12-23 bug bash, under the Operator's general
instruction to fix open bugs. The Operator has not ruled on it individually. It
follows the first story of the draft spec
`296-an-agent-can-ask-mid-attempt-and-carry-on`, which was not landed.

**Decision**: The question ferry (008) moves to a directory of its own,
`$ATTEMPT_ARCHIVE/ferry`.

- The sandbox binds that directory writable and no other part of the archive.
  The rest is the evidence the host judges the attempt by.
- `ATTEMPT_ARCHIVE` is an absolute path, because the agent's working directory is
  not the worker's.
- The host follows nothing it finds there. It reads a question only from a
  regular file, at most 16 KiB of it, and replaces whatever stands under the
  answer's name. Before a launch it renames aside what an earlier execution of
  the same attempt left.
- The prompt tells an agent to ask through the ferry first and to wait up to 30
  minutes, in a command that blocks. The `## OPERATOR QUESTION` marker stays as
  the fallback, and still costs the attempt.
- A ferried question that is still open when its attempt ends on the marker is
  handed on only if the marker asks it in the same words. Anything else under the
  marker is a new question: the operator is asked it, and the ferried one is closed.
  An answer is never carried over from one question to another.
- When an attempt ends in any other way, its open question is closed. An answer to
  a closed question is refused, because no agent is left to read it.
- `ergane build answer` hands an answer to the bridge's settling function when the
  question's row names the epic itself, which is what a ferried question's row
  does. It writes no row of its own, so spec 041's rule stands: one function
  settles a question row. A question that has its own workflow is still only
  signalled.

**Why**: Under the sandbox, no ferried question had ever reached the host. All 87
questions asked between 2026-10-29 and 2026-12-12 ended their attempt, and 75 of
those attempts had tried the ferry first. Answers took a median of 4 minutes,
so most of the cost was the fresh attempt that followed. The wait is long enough
for most answers and still ends. A ferried question answered by
`ergane build answer` was reported as sent and never reached the agent, because
only the bridge recorded the answer where the agent's monitor reads it.

**What it costs**: a builder that waits holds its place, and a Codex subscription
builder holds the host's one Codex owner, for as long as 30 minutes.

Waiting can also cost model calls. Codex's shell tool gives control back while a
command still runs, and each return is a call that carries the whole context.
Measured on 2026-12-14 with the pinned Codex and a wait of two minutes: 7 calls when
the prompt said nothing about it, and 4 when it told Codex to pass a long
`yield_time_ms`. The prompt now says that. A wait of 30 minutes was not measured, and
on Codex it may use more input than the fresh attempt it saves.

A builder that repeats its question in other words, or puts a heading in it, which
the prompt tells it not to do, makes the operator read it twice. An answer that
arrives after the agent last looked and before its marker is read is recorded and
not carried over: the question is asked again.

## D-135 · A `days:<n>` packet retention is a note, and Ergane never acts on it (decided)

**Date**: 2026-12-23

**Source**: Bryan, 2026-12-23, choosing the first of three options for the
finding `attestation/retention-days-is-recorded-but-never-enforced`.

**Decision**: `packet.retention` in a target's manifest takes `preserve` or
`days:<n>`. Ergane writes the value on each attachment and does nothing else with
it. No command, worker or schedule deletes an attachment because its days have
passed. The value tells the people who look after the evidence how long they mean
to keep it.

**Not chosen**: a command an operator runs to remove the bytes of expired
attachments, and refusing `days:<n>` in the manifest until something acts on it.
Either one needs a new entry.

**Why**: Spec 167's FR-009 says retention never silently deletes evidence, and
acting on the value would mean deleting audit evidence. An attachment's row
carries no date, so nothing could work out from the journal that its days had
passed. The guide called the value a "retention intent", which left a reader to
guess whether a cleanup would follow. Spec 274 had listed the question as open;
this settles it.

**Number**: D-135 was reserved for this decision during the 2026-12-23 bug bash.

## D-136 · Sandboxes are refused a connection to Temporal's two ports (decided)

**Date**: 2026-12-23

**Source**: The Operator chose this on 2026-12-23, from the options in the decisions
document prepared for that day's bug bash, answering the finding
`hardening/sandboxes-share-the-host-network-so-an-agent-can-drive-the-unauthenticated-temporal-frontend`.

**Decision**: The agent's sandbox and the gates' sandbox may not open a TCP
connection to port 7233, Temporal's API, or port 8233, its web page. This changes
spec 011's rule that a sandbox's network is out of scope, for those two ports only.
- A small launcher in this repository asks the kernel for the refusal, through
  Landlock, and then becomes `bwrap`. Everything the sandbox starts inherits it.
- All other network access stays as it was: the model gateway, model providers and
  package indexes.
- On a kernel without Landlock's port rules, which came with Linux 6.7, sandboxes
  start anyway. The readiness check reports it as a notice and the worker logs
  `SANDBOX_PORTS_OPEN` at every launch.
- No dependency is added. Temporal still asks for no login. That is later work, and
  this entry does not start it.

**Why**: Temporal asks no caller who it is, and every sandbox shares the host's
network. A builder, or a test it wrote, could signal, terminate or reset any factory
workflow with the Temporal client that Ergane's own dependencies install. Giving a
sandbox a network of its own would cut it off from its model and its packages.

**What it does not stop**: A process that sets out to get round it. This refuses the
connection that Temporal's own clients make. Only a login on Temporal keeps out code
that means harm.
- A Temporal declared on another port is not covered.
- Neither is an agent on the host runtime, which has no sandbox.

**What it costs**: The refusal is by port number at every address, so a repository's
gates cannot use a Temporal of their own on 7233 or 8233. Each launch takes about 50
milliseconds longer.

**Number**: D-136 was reserved for this decision during the 2026-12-23 bug bash.

## D-137 · A Codex subscription launch with no declared owner is refused (decided)

**Date**: 2026-12-23

**Source**: The Operator chose this on 2026-12-23, from the decisions prepared
during that day's bug bash. It replaces the Operator's ruling of 2026-10-14,
recorded in spec 252 under "Known gap", to keep the fallback for now.

**Decision**: A Codex builder on the subscription route runs only on the
credential its worker declares, through `ERGANE_CODEX_OWNER_PATH` and
`ERGANE_CODEX_BOOTSTRAP_SOURCE`. With neither set, or only one, the launch is
refused before anything starts. The refusal names both variables and says that no
builder uses the operator's own login. No builder launch looks for a login in
`$CODEX_HOME` or `~/.codex` any more, and that search is removed from the code.

This is about builders only. A judge on a Codex subscription is not changed: it
still runs `codex` with the worker account's own `HOME` and `CODEX_HOME`, so it
uses the login it finds there.

This narrows spec 252's FR-019, "a launch with no owner keeps today's
behaviour": such a launch no longer exists. Everything else in 252 stands. An
owned launch with no launch allowance is still refused on every target except
the two that D-077 and D-080 name.

**What it costs**: on any other target, a Codex subscription builder now needs
both a declared owner and an armed launch allowance. Before this, a worker that
declared no owner could run one there on the operator's login.

**Why**: Constitution Principle XI, D-077 and D-080 already say that a builder
never reuses the operator's login, and the code did not do what they say. A node
that refreshes a copy of the operator's login can sign the operator out, and
nothing takes the refreshed copy back. No deployed worker relied on the fallback:
each one declares an owner.

## D-138 · A judge outage holds a landing's recovery and a handed-back branch too (decided)

**Date**: 2026-12-23

**Source**: Bryan, 2026-12-23, choosing the first of three options for the finding
`verify/an-outage-of-the-judge-is-acceptable-degradation-on-one-code-path-and-a-story-failure-on-the-other`:
hold the story there too.

**Decision**: A judge that cannot score holds the work wherever it was asked. When
that happens in a landing's recovery, or for a branch an operator handed back, the
attempt waits on the hold D-124 gave the retry ladder: the same page, the same four
answers, the same three re-scores on silence and then a paused epic.
- A landing's recovery is charged one cycle when it starts, and every re-score
  belongs to that cycle. A `PASS` sends the same pull request back to the queue. A
  judge that answers `FAIL` spends the cycle, as before.
- `KILL` and `KILL_EPIC` on the hold end the landing, or the handed-back branch, and
  no second page follows.
- The rejected pull request can still merge while the work is held. It is read before
  each page, while a page is open, before silence pauses the epic and before each
  re-score. Once it has merged the hold ends and the story is `MERGED`; what a press
  said about the epic still applies. While the epic is paused nobody reads it, so a
  merge then is seen when the epic is resumed.

This replaces two clauses of D-124: the one that left external completion and landing
recovery to spec 194's US4, and the one under "Unchanged" that let those two keep
their own failure handling and spend a recovery cycle on an outage. It replaces
D-130's clause about the same two callers as well, so an unreadable judge holds there
too. 194 keeps its quiet-retry window and its capacity rule, and is re-refined against
this entry before it dispatches.

Unchanged:
- the ladder's hold, its limits and its page;
- the complete-input pipeline, which cannot be scored again under a new invocation
  and still fails on an outage;
- a run that met such an outage before this change replays as it went.

**Not chosen**: giving the recovery cycle back and offering `RETRY`, which would have
built the recovery a second time; and only saying on the page that the judge was down,
which would have left the story to end for it.

**What it gives up**: a held recovery keeps its execution slot, as a held attempt does,
and its pull request waits while the target branch moves on.

**Why**: The same outage used to mean two things. On the ladder it held the story and
asked. In a landing's recovery it counted as the story's failure: the recovery cycle
was spent, and with the default of one cycle the page offered no `RETRY` and ended the
story after an hour of silence. A handed-back branch was killed with no page. Neither
story had done anything wrong, and both had passed their gates.

**Number**: D-138 was reserved for this decision during the 2026-12-23 bug bash.

## D-139 · A repository may leave the changed lines of its generated files out of the review (decided)

**Date**: 2026-12-24

**Source**: Bryan, 2026-12-23, choosing the first of three options for the
finding `verify/the-diff-size-refusal-counts-generated-lockfiles-and-has-no-manifest-key`,
on one condition: the list is read from the landing branch and never from the
builder's own copy, so a builder cannot hide its changes from the judge. He
approved amending Principle VIII for exactly this.

**Decision**: Constitution Principle VIII is amended (2.24.0). A version 2
`ergane.yaml` may list path patterns under `generated_paths`, for files a tool
writes, such as a lockfile. The list is empty by default, and then every file is
counted and sent as before.
- A matching file stays in the judge's list of changed files with its line
  counts, and keeps git's header in the diff. Its changed lines are replaced by
  one line that says how many there were and how many bytes.
- They are taken out once, from the patch itself. The size check and the judge's
  prompt therefore still weigh the same bytes.
- What was left out is recorded with the attempt. The judge's prompt, the
  size refusal, `ergane build why` and `ergane build attempts` all say so.
- The worker reads the list when it prepares a node's worktree, from the manifest
  at the commit the remote itself reports for the landing branch. It reads no
  worktree, and not the target clone's `origin/<branch>`, which a node can move.
  In a clone with no `origin` a node can move every branch, so nothing is left out.
- A renamed file matches only when both of its names do. Every other check still
  reads the file whole, among them the one for conflict markers.
- A complete-input grant (D-066) still sends the judge everything.

**What it replaces**: D-078's rule that every admitted change reaches the judge
whole, for these lines only, and the "no exemption" clauses that carried it in
specs 092 (FR-008) and 225 (FR-004). The three limits keep their values. Ergane
still names no lockfile or package manager itself. Draft spec 136 proposed the
same key, but pinned the list from the target clone's checkout.

**Not chosen**: a built-in list of lockfile names, which would bring back the
language-shaped list spec 130 removed, and keeping the rule as it was.

**Why**: A story that adds one dependency to a JavaScript project can rewrite
161 KB of lockfile. Every file counted, so the story was refused at 98,304 bytes
on every attempt, and nothing the builder could do would shrink it. Raising
`diff_refusal_bytes` does not help, because the judge's own limit is 131,072.

**What it gives up**: The judge cannot see what is inside a listed file, so a
builder could put something there and only the size of the change would show. List
only files that a tool writes, and let a gate check that the tool would write
them again.

The landed manifest is read from the target clone's stored objects, and git does
not check one against its name when it reads it. A node that overwrites that
object could plant a list for the stories prepared after it. This is the gap
`factory/git_safety.py` already names, and a node that uses it can hide a change
directly, so the list opens no new way.

**Number**: D-139 was reserved for this decision during the 2026-12-23 bug bash.

## D-140 · Builders keep sharing their target clone's git storage until each has a clone of its own (decided)

**Date**: 2026-12-23

**Source**: Bryan, 2026-12-23, answering the finding
`hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`,
in his words: "i'd rather risk it if we have to reduce the builders that
drastically. i do not want longer builds."

**Decision**: Every builder working on a target goes on sharing that target
clone's git storage: its `objects`, `refs` and `logs`. As many run at once as the
manifest and the roadmap declare. No setting and no code changes with this entry.
- This replaces the interim rule of 2026-12-13, that one node runs at a time per
  target clone until a follow-up spec lands (spec 291's plan, "Bryan's answers",
  answer 1).
- A clone of its own for each builder is a requirement of the move to containers.
  The finding stays open until builders have one.

**The risk accepted**: While a builder runs, it can put a symbolic link in one of
those shared folders. Until Ergane removes the link, git run by anyone else in
that clone can write through it, into any file the worker's account can write:
another builder's salvage or sync merge, the worker's fetch, or the operator's
own git. What gets written is git's own reflog text or objects, so a file can be
damaged, and no way to run code was found. Ergane removes such links only when a
sandbox starts or ends in one of the clone's worktrees. This has only been shown
in a throwaway test, with a real sandbox and throwaway repositories, on
2026-12-12.

**Why**: The two concurrency settings multiply, so one node per clone means
setting both `max_concurrent_epics` and `max_concurrent_nodes` to 1. Ergane
declares 2 and 2, so its builders would go from four to one, and plate-solver
declares more. No code held the interim rule and the declared settings
contradicted it, so this entry makes the record say what the factory does.

**Number**: D-140 was reserved for this decision during the 2026-12-23 bug bash.

## D-141 · A Codex subscription builder may build any target (decided)

**Date**: 2026-12-24

**Source**: Bryan, 2026-12-24, in his words: "override the codex builder limitation.
that rule makes no sense anyways. just remove the rule overall."

**Decision**: Constitution Principle XI is amended (2.25.0). The rule that limited the
standing Codex/subscription builder route to named repositories is removed, with the
condition that `bryantharpeorg/ergane` be private. A Codex persona on the subscription
route builds any target Ergane is set up to build. The workflow no longer checks the
target's name, visibility or ownership before it hands a builder the credential owner.

This replaces, for builders on this route:
- D-077's "the exact organization-owned private `bryantharpeorg/ergane`" and its "no
  other target";
- D-080's list of two targets and its ownership check;
- D-082's and D-080's "`bryantharpeorg/ergane` still requires observed private
  visibility".

Unchanged:
- only the worker's declared, dedicated owner is used, and a launch with none is
  refused (D-137); the operator's interactive login is never reused;
- the verification ladder is the budget, and a launch allowance is an opt-in cap;
- deterministic gates, the independent judge, native merge-group checks and protected
  landing;
- agents read only merged content: a node's worktree, spec and standards come from the
  target's landing branch, never from an open pull request, an issue or a fork;
- D-057's PaperPelican cell, for a run that must never land, and every scorer rule.

**Why**: The Ergane repository becomes public on this date, and the rule would have
refused every Codex builder on it. The same rule had already needed an exception for
plate-solver. What it was meant to do, which is to keep content nobody reviewed away from
a run that holds the subscription login, is done by agents reading only merged content,
whatever the repository's visibility.

## D-142 · An automatic turn gives a story one RETRY, and then the page is Bryan's (decided)

**Date**: 2026-12-24

**Source**: Bryan, 2026-12-24. After epic 317's one story had taken nine attempts, Bryan
said that it "should have been capped by the workflow", agreed to a fix that lets the
automatic operator press `RETRY` only once per story, and then approved spec 320 for
building.

**Decision**: An automatic turn, which acts through `operator/act.py press`, gives a story
one `RETRY` in each run of its epic. A `RETRY` that a person pressed counts. It gives
another one only while the story waits for something outside itself:
- the story's newest attempt waits for a judge that could not be reached, and the page
  would not end the story if nobody answered; or
- that attempt passed, the page would end the story if nobody answered, and the page came
  at least ten minutes after the last `RETRY`.

Any other page is Bryan's. The turn records an ask and defers, the page stays open until
it expires, and then its silent answer applies. When a turn cannot tell whether an earlier
`RETRY` belongs to the current run, the page is Bryan's too. A turn still never presses
`KILL` on a page that offers `RETRY`.

Unchanged:
- what a person can press, and how often;
- the ladder: a page still offers `RETRY` after the attempts are used up;
- `operator/bounds.yaml`, whose scope text already says "RETRY while the ladder has
  budget".

**Why**: The ladder stops at its last rung and leaves the limit to whoever answers the
page. A turn answered every page, so nothing was left to stop a story that could not
pass. The cost of the rule is that a story which needed one more try waits for Bryan, and
ends with its work saved if nobody answers in time.

**In force**: when spec 320 has landed and a worker that carries it is deployed.
