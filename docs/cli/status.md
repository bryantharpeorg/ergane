# `ergane status`

> what the whole floor is doing right now

The morning question in one screen. Reads only; writes, signals and creates
nothing.

```
ergane status [<specs-root>] [--json]
```

| argument | default | meaning |
| --- | --- | --- |
| `<specs_root>` | `specs` | the specs root to read |
| `--json` | | print the whole floor as one document instead of the five sections |

## The five sections

```
roadmap
  schedule: ergane-roadmap (running)
  run: roadmap-specs-2026-09-01T12:25:00Z
  next tick: 2026-09-01T12:30:00+00:00
  dispatch: running
  running: -
  parked: 0

epics
  none running

queue (readiness: attestation, plus landings on ergane-buildout (3359a5ae7cf8) in /home/admin/code/ergane, read without fetching)
  072-a-stale-anchor-fails-validate-not-the-attempt  ready  dispatchable

drafts
  017-peer-channel                                         draft
  …

pace
  no epic is running
```

**roadmap** — the scheduler's disposition: whether it is running, which run is
current, when the next tick fires, whether dispatch is paused, and how many
specs are parked. Two lines appear only when there is something to say:
`last run: closed FAILED` when the run being quoted is dead (`COMPLETED` when it
was started by hand and ran out of work), and `no free slot: held by …` when a spec was ready to go and open epics had taken
every slot. The second names epics the roadmap did not start, which `running`
does not.

**epics** — every running epic with its stories and their states. An epic whose
spec has landed, and in which no story is still being worked, says so and names
the command that ends it. Such an epic does nothing but occupy a slot; it is
usually one that was paused while its last story landed some other way. An epic
whose workflow task keeps failing is listed as `WEDGED`, with no table. Each
epic's block is the one [`ergane build status`](build.md) prints, with its landing
and ladder dials.

**queue** — the ready specs and, for each, whether it is dispatchable or what
blocks it. A ready spec the roadmap has set aside says so instead: `parked by the
roadmap`, or `epic ended without landing`. Read the parenthetical: it names the branch and the exact commit
readiness was computed against, and it says **read without fetching**. If you
have not fetched, the queue is answering about the tree you have. When the
checkout is behind that commit, it adds `this checkout is N commit(s) behind it`:
the landings are current and the states beside them are not, until you pull.

**drafts** — everything at `draft`, which is the refinement backlog.

**pace** — how long each finished attempt took to verify: its gates and its judge.
It is not how long the attempt took, because the builder's own run is not recorded
here, so an attempt whose agent ran for minutes can read `verified in 4s`. The
figure is measured, never an estimate; `--json` gives it as `verification_seconds`,
and as `seconds`, the older name for the same number. When the verification store cannot be read, a note names its path
and the section says `attempts not read`; `--json` then carries
`"attempts_read": false` beside the empty list.

## What it does not carry

**Persona and model.** Neither this document nor `build status --json` says
which persona a node is running under. The authority is the epic's own workflow
start payload; the on-disk `workgraph.json` is not rewritten by the roadmap and
will disagree for anything the roadmap dispatched.

That distinction matters for cost, not curiosity: a subscription-routed persona
bills nothing per token and a gateway-routed one bills every token, and a status
that hides the difference is reporting an average nobody is experiencing.

**Anything about GitHub.** Pull requests, merge queue positions and check runs
are not in this document. `gh` is the tool for those, and a pull request's own
green check is not the gate — the merge-group build is, because it tests the
speculative merge rather than the branch.

## See also

- [`ergane spec list`](spec.md) — the corpus alone, without the running floor
- [`ergane build status`](build.md) — one epic in full detail
- [`ergane roadmap status`](roadmap.md) — the scheduler alone
- [`ergane escalations list`](escalations.md) — what is waiting on you
- [`ergane questions list`](questions.md) — what agents have asked
