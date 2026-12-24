# `ergane roadmap`

> run and steer the roadmap scheduler

The roadmap watches a specs corpus and dispatches epics itself. It is the
difference between a factory you drive and a factory that runs.

```
ergane roadmap start   <specs-root> --target-repo PATH [dials]
ergane roadmap status  <specs-root> [--json]
ergane roadmap pause   <specs-root>
ergane roadmap resume  <specs-root>
ergane roadmap promote <specs-root> --spec DIR
ergane roadmap unpark  <specs-root> --spec DIR
ergane roadmap rescan  <specs-root>
```

Every verb takes the specs root as its positional argument, because that is what
identifies the roadmap — one roadmap per corpus.

---

## `ergane roadmap start`

| argument | default | meaning |
| --- | --- | --- |
| `<specs_root>` | — | path to the specs corpus |
| `--target-repo` | **required** | worker-host path to the target repo clone |
| `--proxy-url` | `$LITELLM_PROXY_URL`, else the control-plane config | proxy URL for child epic keys |
| `--max-concurrent-epics` | `1` | concurrent child epics |
| `--max-concurrent-nodes` | `1` | ready nodes per child epic |
| `--poll-interval-s` | `30` | child-poll interval in seconds |
| `--idle-rescan-s` | — | idle rescan interval; **omit to drain and exit** |

Plus the landing dials shared with [`build start`](build.md):
`--promotion-persona`, `--merge-method`, `--landing-poll-interval-s`,
`--stall-after-s`, `--forge-unavailable-after-s`, `--max-recovery-cycles`,
`--max-free-rebases`, `--halt-after-pass`.

A roadmap that `ergane init` put on a schedule is started without flags. Its epics take
the landing dials from the target's `landing:` block, which [`build`](build.md)
describes. A dial typed here wins over that block.

**`--idle-rescan-s` decides whether this is a drain or a daemon.** Omitted, the
roadmap dispatches what is ready, waits for it, and exits. Given, it keeps
rescanning at that interval and stays up.

The two concurrency dials multiply. `--max-concurrent-epics 2` with
`--max-concurrent-nodes 2` is four agents, not two.

`--max-concurrent-epics` is a rolling limit. When one epic ends, its slot goes to
the next dispatchable spec while the others keep running, and a spec that parks
uses no slot at all.

---

## `ergane roadmap status`

The roadmap's disposition: whether the schedule is running, which run is
current, when the next tick fires, whether dispatch is running or paused, what
is running, and what is parked.

**A degraded surface worth knowing about:** this verb resolves the newest
roadmap run for the corpus regardless of whether that run failed, so one failed
run can break the answer until it ages out of the retention window. When it
reports something implausible, check Temporal's Web UI before believing it.

**`schedule: … (held: 1h 1m by a run working on 042-…)`** is a healthy busy
roadmap. A schedule starts nothing while its last run is still working, and an
epic usually outlasts several ticks. `starved` is the word for the other case: no
tick has started for more than two intervals, and no open run says it is working.
A run whose workflow task keeps failing cannot answer, so it reads as `starved`.

**`last run: closed FAILED`** (or `TERMINATED`, `TIMED_OUT`, `CANCELED`) above
the `dispatch:` line means the run being quoted is dead. A closed run still
answers, with the last thing it knew, so everything below that line is history.
A schedule starts a fresh run at its next tick; a roadmap started by hand has to
be started again. One started by hand that ran out of work reads `closed
COMPLETED`. A scheduled run that did so gets no line, because that is how it ends
at almost every tick.

**Each spec's mark** says whether this roadmap would take it. `[*]`: it would, or
it already has. `[ ]`: it would not, because the spec is a draft, blocked, parked
or done. `[!]`: its epic ended without landing every story, and a roadmap does not
dispatch it again until a new run starts. If you do not want to wait for one,
`ergane spec derive --delta` and [`ergane build start`](build.md) carry on with
what is left.

**`the file says ready, this run read draft`** means the spec's file under
`<specs-root>` has changed since this run last read it. A run reads the specs tree
once a pass, and a pass lasts as long as its epics. The edit is not lost, and the
line under the board says when the run reads again. A paused run does so only once
it is resumed or one of its epics ends. A run reads its own checkout, so an edit
made in another one has to land first. `--json` is the run's own answer and does
not compare.

**`dials: ergane.yaml declares 2 epic(s) …, but this run has 1 …`** means the
manifest's `roadmap:` block changed after the schedule was made. A run started by a
schedule takes its concurrency from the schedule, and only
[`ergane init`](init.md) copies the block onto it, from the checkout it is run in.
`ergane init --check` also compares the cadence. A roadmap started by hand has the
dials you typed, and is not compared.

**`running: 042-… (WEDGED: workflow task retry 11, …)`** is an epic that Temporal
lists as open and that is doing nothing: the task that drives it fails and is
retried without end. No agent starts, so the retries cost nothing. The usual cause
is a worker running other code than this checkout, and the epic goes on by itself
once the [worker](worker.md) is on the right code.

**`no free slot: held by epic-042-…`** means a spec was ready to dispatch and
open epics had taken every slot. They may be epics this roadmap did not start,
which `running` does not list. If one of them has outlived its spec,
[`ergane status`](status.md) says so and names the command that ends it.

**A run that fails with `specs root … does not exist on this worker's host`** was
started by a schedule made on another host, or before the repository moved. See
[`ergane repo forget`](repo.md). A repository that merely has no `specs/` yet is
an empty corpus, and not an error.

`--json` prints the query result verbatim, which does not say whether the run is
still open. `ergane status --json` does, as `roadmap.last_run_closed`.

---

## `ergane roadmap pause` / `resume`

Stop and start dispatch. Paused, the schedule still ticks and the roadmap still
observes; it just does not start anything new. Epics already running are
unaffected.

Whether a pause is deliberate is not something the tool can tell you. When you
find dispatch paused and do not know why, find out before resuming — that is a
decision someone made.

---

## `ergane roadmap promote <specs-root> --spec DIR`

Have the open run treat one `draft` as if it said `ready`. It does not change the
file and does not move the spec up the queue.

The promotion belongs to the run. A roadmap started by hand keeps it until it
exits. A schedule's runs finish within a tick, so the verb says that the
promotion ends with this one. Most of the time no run is open at all; the verb
then exits 1 and names the edit that lasts: set `state: ready` in the spec's
`spec.md`, in the specs tree the roadmap reads.

---

## `ergane roadmap unpark <specs-root> --spec DIR`

Release a spec the roadmap parked.

A **park** is the roadmap declining to dispatch something it otherwise could,
and it always has a reason — the commonest is that the spec is not visible in
the tree the roadmap derives its delta from. `ergane status specs` reports the
parked count; `roadmap status` names them.

A park ends with the run that made it. Between two ticks of a schedule there is
nothing to release: the next run checks the spec again by itself, and the verb
says so and exits 0.

---

## `ergane roadmap rescan <specs-root>`

Read the corpus again now, and fill any free slot with what it finds.

A roadmap with an epic running reads the corpus when that epic ends. A spec you
make ready in the meantime waits for it, even with a slot free, until you say
`rescan`. While an epic is running, `promote`, `unpark` and `resume` need no
`rescan` after them: each asks for the same pass itself. An idle roadmap started
with `--idle-rescan-s` does need one, or the change waits for the interval. With
every slot taken there is nothing to fill and the signal costs nothing.

With no run open there is nothing to wake. A scheduled roadmap reads the corpus
at the start of its next run, and the verb says so and exits 0.

---

## Behaviours that surprise operators

**Ending an epic does not end the roadmap, and does not retire the spec.** When
an epic the roadmap started is terminated or fails, the roadmap reports it, does
not start that spec again, and goes on with the rest. Whether the spec landed is
still read from the landing branch: if its stories are all there, the specs that
depend on it go ahead, and if not they stay blocked. The roadmap remembers the
ended epic for as long as the run and the runs that continue it. The next run a
schedule starts begins without that memory, so a spec that is still `ready` will
be dispatched again; change its state first if that is not what you want.
`ergane build kill` is different: a killed epic reports its spec as not landed,
and the specs that depend on it wait. If the spec has landed, mark it `landed`
before you kill its epic. An
epic that fails the same way at every tick is reported at the first, third and
ninth, and so on.

**A `TypeError` from the roadmap is about the worker, not about a spec.** The
report of a `TypeError`, an `AttributeError` or an `ImportError` in the roadmap's
own code ends with a sentence that says so and names the worker's revision. The
usual cause is a worker whose code was replaced while the run was open. Restart or
redeploy the worker, and leave the specs as they are.

**A ready spec is not inert just because it has not been promoted.** The roadmap
dispatches ready specs on its own, with its own dials. Marking a spec `ready`
while a roadmap is running is a dispatch decision, not a bookkeeping one — and a
manual `ergane build start` on the same spec will collide with it.

**Readiness and the delta are read from two different trees.** The roadmap reads
a spec's readiness from the corpus you point it at, and derives the *remaining
work* from the committed state of the target repo clone. A spec edited but not
committed can therefore be seen as ready and still have nothing to dispatch.
When a spec parks for no visible reason, check whether its edits are committed
and pushed.

**The corpus follows the landing branch, if nothing is in the way.** Before each
read the roadmap fetches the landing branch and fast-forwards the checkout it
reads from, so a spec marked `ready` or `landed` there counts at the next tick
without a pull. It does this only when all of these hold:

- the specs root is inside the roadmap's own target repo checkout;
- the manifest declares a `landing_branch`, and that branch is checked out;
- no tracked file has uncommitted changes, and no commit is missing from the
  remote.

Otherwise it reads the files as they stand and logs why. It also stays put when
the branch adds a file you already have there untracked or ignored, because
moving would replace yours. To keep an edit of yours in force, leave it
uncommitted or work on another branch.

**An amended spec can change under an epic that is already building it.** An
epic reads its prompt documents once, when it starts, but takes each story's
acceptance criteria from the checkout when that story is dispatched. Because the
checkout now follows the branch, an amendment merged while the epic runs reaches
the judge of its later stories, while their prompts still carry the old text.
Land the amendment after the epic ends, or end the epic first.

## See also

- [`ergane status`](status.md) — the roadmap's disposition alongside everything else
- [`ergane build`](build.md) — the dials, and how to steer an epic the roadmap started
- [`ergane spec`](spec.md) — what makes a spec ready in the first place
