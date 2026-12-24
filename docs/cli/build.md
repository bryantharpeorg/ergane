# `ergane build`

> start, watch and signal an epic

Verbs over one object: the epic. Everything is keyed by the **epic id**,
which is the spec directory's name — `072-a-stale-anchor-fails-validate-not-the-attempt`,
not a UUID and not a workflow run id. The workflow id Temporal prints, the same
name behind `epic-`, is accepted everywhere the epic id is.

```
ergane build ship                        <spec-dir> --target-repo PATH [dials] [--yes]
ergane build start                       <graph> [dials]
ergane build status                      <epic-id> [--json]
ergane build attempts                    <epic-id>
ergane build why                         <epic-id> [<node-id>]
ergane build answer                      <epic-id> [<question-id> <text>]
ergane build resolve                     <epic-id> [<escalation-id> <choice>]
ergane build pause                       <epic-id>
ergane build resume                      <epic-id>
ergane build kill                        <epic-id> [--yes]
ergane build reset                       <epic-id> [--specs-root DIR] [--target-repo PATH]
ergane build salvage                     <graph | epic-id> [--specs-root DIR] [--target-repo PATH]
ergane build credential-status           [--runner RUNNER] [--route ROUTE] [--json]
ergane build complete-node-externally    <epic-id> <node-id> <branch> --provenance TEXT
ergane build external-completion-count   [--json]
```

---

## Starting

### `ergane build ship`

Validate, derive, show the compiled graph, pause, then dispatch. This is the
verb to reach for; `start` is the one to reach for when you already have the
artifact.

| argument | default | meaning |
| --- | --- | --- |
| `<spec_dir>` | — | the feature directory holding `spec.md` |
| `--target-repo` | **required** | worker-host path to the repository the epic builds in |
| `--specs-root` | `specs` | where the worker finds feature specs |
| `-o`, `--output` | `<spec-dir>/workgraph.json` | write the artifact here instead |
| `--delta` | | derive only the work that remains against the landed baseline |
| `--json` | | emit validate/derive output as JSON instead of human prose |
| `--rebuild-landed` | | build stories that have already landed again; see [`start`](#ergane-build-start) |
| `--yes` | | skip the interactive confirmation |

Plus every dial listed under `start` below.

### `ergane build start`

Dispatch a graph that is already compiled.

| argument | default | meaning |
| --- | --- | --- |
| `<graph>` | — | path to a compiled `workgraph.json` |
| `--rebuild-landed` | | build stories that have already landed again |

**It refuses to build a landed story again.** `start` and `ship` fetch the target
repository and read its landing branch. If the graph holds a story that is there
and whose spec text has not changed since, nothing starts: the refusal names each
one with its commit and prints the `--delta` command that builds only what
remains, or says that nothing does. A story whose text changed since it landed is a
rebuild, and starts.
`--rebuild-landed` starts the graph anyway, for work that was reverted. When the
history cannot be read, a note says so and nothing is held back. The roadmap does
not need this: it derives its own delta.

**It refuses to start an epic on a worker running different code.** While another
epic is running, `start` and `ship` compare the CLI's revision with the version a
new epic would run on: the current one after an
[`ergane worker deploy`](worker.md), or the one worker of a floor that never
deployed. Epics still draining on an older version hold nothing back. With no epic
running there is no comparison. A checkout is compared by commit and a packaged
install by version: two packages of one version match, a packaged CLI refuses
nothing against a checkout's worker, and a checkout's CLI is refused by a packaged
worker, because the two cannot be compared. `ergane build status` prints the same
difference as a notice.

**It refuses a loopback gateway when the engine is a container.** The gateway's
address is resolved here and used by the worker, and inside the container
`localhost` is the container. While the engine's identity record exists, `start`,
`ship` and `roadmap start` refuse a loopback address, or `0.0.0.0`, which reaches
the same machine. They name it and what supplied it: `LITELLM_PROXY_URL`, the
config file or `--proxy-url`. Give an address that the host and the container both
reach. A container that was killed can leave its record behind; the refusal prints
the path to remove. `ergane init` says the same in the line it prints about the
schedule, and goes ahead.

Before anything starts, `ship`, `start` and the roadmap ask the LLM gateway which
model aliases it serves and then ask each one the epic starts on for one token.
An alias that fails is asked again, up to twice over a few seconds, and an error
that lasts refuses the dispatch by name. A model that is only slow or rate
limited, or whose reply holds no completion, does not: `start` says so and goes
on. An epic whose personas all use a subscription asks the gateway for no tokens.

### The dials, shared by `ship`, `start` and [`roadmap start`](roadmap.md)

| flag | default | meaning |
| --- | --- | --- |
| `--max-concurrent-nodes` | `1` | how many ready nodes the scheduler may have in flight at once |
| `--promotion-persona` | the target repo's manifest, else no promotion rung | persona a node is promoted to once its ordinary attempts are spent |
| `--merge-method` | `squash` | how a passing node's pull request lands (`merge`, `rebase`, `squash`) |
| `--landing-poll-interval-s` | `60` | how often a landing in the queue is polled |
| `--stall-after-s` | `7200` | how long a landing may sit queued and unanswered before it classifies as stalled |
| `--max-recovery-cycles` | `1` | how many times a rejected landing may be recovered before the node escalates |
| `--max-free-rebases` | `3` | how many times a landing rejected for a moved base may be rebased and requeued for free |
| `--forge-unavailable-after-s` | `1800` | how long continuous failed forge reads may last before paging |
| `--halt-after-pass` | | stop a passing node at `PASSED` and do not attempt to land — a supervised execution trial, not a dry run |

**A repository can declare its own landing dials.** A version 2 `ergane.yaml` may carry a
`landing:` block, and every epic built there starts from it, the ones a scheduled
roadmap dispatches included. Name any of `merge_method`, `poll_interval_s`,
`stall_after_s`, `forge_unavailable_after_s`, `max_recovery_cycles` and
`max_free_rebases`:

```yaml
landing:
  stall_after_s: 3600
  max_recovery_cycles: 2
```

A flag wins over the block, and the block wins over the default. A dial it does not
know, or a value the flag would refuse, refuses the manifest. The block is read at each
dispatch, so a change reaches the next epic and never a running one.
`ergane build status` marks a dial `set` when a flag or the block chose it. Every
worker that reads the manifest has to know the key, so update the worker before you
declare it.

**`--max-concurrent-nodes` is not a free speedup.** It caps concurrent *agents*,
and raising it interacts with every isolation layer beneath it. Before running
unattended above 1, check `ergane findings list` for open defects in that area
and lower `--stall-after-s` so a wedged landing surfaces in the same session
that caused it.

**`--halt-after-pass` stops before landing, not before execution.** Agents,
gates and the judge still run and can incur model usage. Clone and preflight
operations can still contact GitHub; passing nodes are not enqueued for merge.

---

## Watching

### `ergane build status <epic-id>`

The epic's node table: state, attempt number, branch, PR number, landing state,
terminal reason, provenance, recovery cycles.

`COMPLETED` on the first line means that every story ended, not that every story
landed. When some did not, the same line counts and names them: `2 of 3 stories
did not land: us2 KILLED, us3 KILLED`.

Once a node has finished an attempt, its line also says what the judge answered
on the newest finished one: `judge PASS (attempt 2)`, or `judge not run
(attempt 1)` when that attempt never reached the judge. The attempt is named
because it is the previous one while a retry is running.

A completed epic that left a story parked or never started names it on an
`unfinished` line above the table. `COMPLETED` alone says only that the epic
stopped scheduling.

A running node's line says `agent STARTED`, which means only that its process
exists. When nothing of the attempt has moved for 15 minutes, the line adds
`no output, transcript or CPU activity for 36m` and since when. The agent may be
hung. It is not ended for that. To end only that attempt, end its process where
the worker runs: the message sent to the operator after 30 minutes names the
process id. `ergane build kill` ends the whole epic. In `--json` the node's `live_spend`
entry carries `last_progress_at` and `inactive_s`.

An epic reads the persona registry once, when it starts. The
`personas frozen at dispatch` line names the model each persona keeps for the whole
epic, the judge's too, before any story has started. When the registry this command
reads has changed since, a `note` under the table names the file, the model it says
now and the one the epic keeps: the edit reaches the next epic. In `--json` these are
`persona_models` and `registry_differences`.

Per-node status includes the current `persona` and `model_alias` when available.
Use the epic's frozen workflow input and recorded dispatch for its runner and
credential-route provenance; do not infer either from your operator client's
model or a registry edited after dispatch. Legacy records can lack fields, so
missing provenance is unknown, not a value to invent.

The workflow start payload also owns a roadmap-dispatched epic's actual graph;
an on-disk `workgraph.json` is not rewritten by the roadmap and can disagree.

### `ergane build attempts <epic-id>`

Read-only, and needs no Temporal server. It reports stored verifications by node,
attempt and dispatch, including the verdict, what the judge answered, and, when
the judge scored it, the diff check's recorded size decision: abridged, whole, or
not recorded. `judge not run` means a gate or the output check failed first, the
story has no scenarios, or the loop excludes the judge. An attempt the output
check refused prints the cause under its line: no diff, missing artifacts, the
paths the diff may not carry and the rule for each, or its size against the limit
with the largest files.

The human `judge input` token describes that diff check. Gate evidence also
uses space in the final judge prompt, so a `whole` token alone does not prove
that the judge received the entire diff. Where recorded, the `--json` output's
`judge.truncated_input` and `judge.gates_shown` fields describe the actual prompt.
A missing judge or missing historical measurement is unknown evidence.

If the verification store does not exist, the current command prints a human
absence message, naming the path it looked at, even with `--json`. An existing
empty store produces an empty JSON attempt list. Consumers must distinguish
those cases; neither establishes a completed or fully observed attempt.

### `ergane build why <epic-id> [<node-id>]`

Read-only. Why a node failed, in one answer: each recorded attempt with its
verdict, the failing gate and a bounded tail of its output, why the output check
refused it, and the judge's feedback, latest first; then the transcript
directory, the merge queue's outcomes and the terminal reason. Without a node id
it answers for every node of the epic.

An attempt that changed files outside the `writes` its story's Refinement Record
declares also gets a line naming them. That is advice, and it fails nothing; the
pull request of a story that passed lists the same files.

It does not wait for the node to end. A node on its second attempt prints
`now: RUNNING attempt 2` and then what failed the first. Attempt numbers restart
with each dispatch, so rows an earlier one left are headed `earlier dispatch`:
the stored attempts are compared with the run the epic is on now.
`no failure to explain` means the node passed or merged, or is still going with
no failed attempt behind it.

**A fix to the criteria does not reach a node that has started.** Each node is held
to the spec as it stood when it started, for every attempt, while the standards
document is read again for each one. When spec.md has changed since, or the node
edited its own copy, `why`, `attempts` and the escalation page print
`criteria drift` with the snapshot's hash. To hold the story to new criteria,
[`reset`](#steering) it and dispatch again.

The attempts come from the verification store and outlive the workflow. The queue
outcomes and the terminal reason come from the running epic, and are named as
unavailable once it is gone.

### `ergane build salvage <graph | epic-id>`

Read-only, and needs no Temporal server — which is the point. For every node of
the epic's graph, found the way [`reset`](#steering) finds it, it reports the
branch and tip, whether `origin` has that commit, every
`archive/factory/<epic>/<node>/<sha12>` branch a kill, a reset or a landing
renamed the node's branch to, and every per-attempt salvage ref
(`refs/salvage/<epic>/<node>/attempt-<n>-<sha12>`).

`on the remote at another commit` means `origin` has a branch of that name and
not the commit printed on the `tip` line. Treat that work as being on this
machine only.

A terminated epic's workflow is usually gone. The work usually is not. Reach for
this before concluding anything was lost.

### `ergane build credential-status`

With no selector, reports the backward-compatible **Claude/subscription**
credential source and locally recorded expiry. Use `--runner claude|codex|
gateway|none` and `--route subscription|gateway` for an explicit selection.
Codex reports only an explicitly supplied credential result; absent one, it is
missing-source and never scans an ambient Codex home. A Claude login whose recorded
expiry has passed is `invalid`, with both remedies: every attempt on it would be
refused. The command does not print a credential value or contact the provider.

---

## Answering

### `ergane build answer <epic-id> [<question-id> <text>]`

With no question id, list the epic's pending questions. With one, answer it. The
text reaches an agent verbatim. The agent that asked reads it at once if it is
still running. If it ended its attempt on the question, the next attempt's prompt
carries it.

A question is closed when its window runs out, and also when the attempt that asked
it ends any other way, because then no agent is left to read the answer. Answering a
closed question is refused, and nothing is recorded.

Questions from agents are yours to answer — that is the whole point of the
operator channel. An unanswered question holds the epic for its window and then
costs the node the attempt that asked it.

For a question that arrived over some other transport and quoted a correlation
id, use [`ergane answer`](answer.md) instead.

### `ergane build resolve <epic-id> [<escalation-id> <choice>]`

With no escalation id, list the epic's pending escalations. With one, record the
choice.

Both listings print each deadline with the time left of it, the way
[`ergane escalations list`](escalations.md) does, and `resolve` also prints what
silence applies to each escalation. A listing with nothing for the
epic you named prints the store it read and which other epics do have something
pending, so neither a mistyped id nor the wrong store reads as an all-clear.

Each of these verbs both lists and acts, so a permission rule that allows one
allows both. [`ergane questions list`](questions.md) and
[`ergane escalations list`](escalations.md) only read, and cover every epic.

Listing never creates a store. When there is none at the path, `answer` and
`resolve` refuse with exit 1, naming the path, where it came from and the
[variable](env.md) that sets it.

An escalation is a **fixed choice**, not free text — that is the difference from
`answer`. See [escalations.md](escalations.md) for what the offered choices mean
and why silence is a legitimate answer.

---

## Steering

| verb | effect |
| --- | --- |
| `pause <epic-id>` | stop dispatching new nodes; nodes in flight finish |
| `resume <epic-id>` | resume dispatch |
| `kill <epic-id>` | stop the epic and put its work away; `--yes` skips the confirmation |
| `reset <epic-id>` | archive what a terminated epic left behind, so it can be relaunched |

**A kill archives the branches of unfinished stories.** Each story that started and
did not merge has its tree committed and its branch moved to
`archive/factory/<epic>/<node>/`, here and on origin, so the epic can be started
again. What could not be moved, for example because origin was unreachable, is named
on the story's `housekeeping:` line with the reason, and `reset` finishes it once
that is dealt with. `temporal workflow terminate` runs none of this: after one, use
`build salvage` to see what survived and `reset` to clear it.

Two kinds of story are left as they are, and no `housekeeping:` line names them.
One that passed under `--halt-after-pass` keeps its branch, because that branch is
what the run was for. One whose status says `codex owner retained` keeps its tree
and its branch, because the factory could not prove that its agent gave the
credential back; settle that first. Run `reset` before you start either epic again.

**A resume does not restart a parked node.** A node parked by a `PAUSE_EPIC`
answer stays `WAITING_OPERATOR`, and so do the stories waiting on it. `resume`
runs everything else, and then the epic pauses again if any story still waits on
the parked one. To rebuild it, run `kill`, then `start --delta`.

`reset` is keyed by the epic id like every other verb that acts on a started
epic, and resolves the graph from `<specs-root>/<epic-id>/workgraph.json` rather
than reading it off the workflow — it cannot be read off the workflow, because
`describe()` exposes no input and start sets no memo. A path to a compiled graph
is still accepted.

The roadmap compiles its graphs in memory, so an epic it dispatched has no
`workgraph.json`. For one of those, `reset` and `salvage` compile
`<specs-root>/<epic-id>/spec.md` themselves, write no file, and print the spec
and the repository they used. That repository is the checkout holding the spec
unless `--target-repo` names another, and it has to be the clone the worker built
in. When nobody named it, `reset` refuses if the epic's own workflow recorded a
different one. That check needs a workflow that still answers. Once it is gone and
no worktree survived either, the wrong clone reports every node as `nothing to do`.

`reset` only touches worktrees that belong to the repository it is using. When all
the survivors belong to another clone it refuses before touching anything. When
only some do, it resets the rest, leaves those alone and exits 1. Either way it
names the clone to pass to `--target-repo`, and one run per clone clears the epic.

A node directory that is no longer a git worktree, because something deleted the
`.git` file inside it, is left as it is and reported by path. Its branch is still
archived. Look at what the directory holds and remove it yourself: a relaunch
refuses to dispatch into it.

What a worktree still holds is committed before it is removed. If git refuses that
commit, over a stale `index.lock` or a file it cannot read, `reset` stops at that
node with git's message and leaves its worktree and branch as they are. Fix what
the message names and run it again.

The archive branches go to `origin` one at a time. One that `origin` refuses, for a
file that is too large, say, is reported as being in this clone only and does not
hold up the rest.

A node's worktree made under another runtime root is found and archived too. If
you have checked the node's branch out yourself, in the clone or in a worktree of
your own, `reset` leaves that checkout and the branch as they are, on `origin` too,
along with the node's pull request, and names the checkout. Switch it to another
branch and run `reset` again.

---

## The operator escape hatch

### `ergane build complete-node-externally <epic-id> <node-id> <branch> --provenance TEXT`

Signal that a human finished a stuck node by hand. The branch becomes the node's
result and the provenance string is recorded in the verification store.

`--provenance` is required and should say who and how —
`operator:manual-2026-08-17`.

The epic reads the signal at the node's next verdict. It takes the branch when that verdict
is a failure and the ladder has no attempt left after it, and drops the hand-back
otherwise. So the time to send it is while the node's last attempt is running.

The command asks the epic first. When no ladder is running to read the signal it sends
nothing, names the state it found and exits 1. That is a node that

- is `PENDING`: its ladder has not started;
- is stopped by its escalation page, because its attempts are spent or its agent could not
  be started, whether the page is open or was answered `PAUSE_EPIC`;
- is checking a branch that was already handed back, or waiting for the judge to score it:
  that branch decides the node, and nothing reads a second one;
- is `PASSED`, `MERGED`, `FAILED` or `KILLED`, or has a landing;
- is not in the epic.

Where an open page offers `RETRY`, that answer starts the ladder again: press it, then send
the hand-back while the attempt it grants is running. An agent's question and a judge that
could not score an agent's attempt stop nothing for good, so a hand-back is sent then too.

A node whose agent's question expired unanswered waits for its builder's lease before the
next attempt, and looks until then like one parked by its page. The command says it may be
either. Send the hand-back again if an attempt starts, and land the branch by hand only if
none does.

An epic that cannot be asked, because its worker is down for example, still gets the signal,
with a line on stderr saying that the node's state is not known.

When the factory has stopped building and landing the node, open the pull request yourself:
the command prints the title and the `Rescue:` trailer such a pull request needs for
`ergane spec landed` to see it. `ergane build why` and `ergane build status` print the
same lines under a landing that ended KILLED.

### `ergane build external-completion-count [--json]`

The durable count of accepted external completions: the total and the per-spec
breakdown. **The target is zero.** A store that has never recorded a use answers
`0` explicitly rather than as an empty table, so the number is always readable
as a measurement rather than as missing data. The answer names the store it was
read from, or says that there was none there; `--json` carries that as
`evidence_store`.

## See also

- [`ergane spec`](spec.md) — validate and derive, which `ship` runs for you
- [`ergane status`](status.md) — every epic at once, rather than one
- [`ergane roadmap`](roadmap.md) — dispatch without a `build start` at all
