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
```

Every verb takes the specs root as its positional argument. Discovery resolves
the workflow or owning schedule for that corpus; read the reported identity,
especially when a host has more than one target.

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
`--stall-after-s`, `--max-recovery-cycles`, `--max-free-rebases`,
`--halt-after-pass`.

**`--idle-rescan-s` decides whether this is a drain or a daemon.** Omitted, the
roadmap dispatches what is ready, waits for it, and exits. Given, it keeps
rescanning at that interval and stays up.

The two concurrency dials multiply. `--max-concurrent-epics 2` with
`--max-concurrent-nodes 2` is four agents, not two.

Start performs preflight and creates a workflow, printing its id. It does not
wait for completion or ask for confirmation. A manual start is distinct from
the recurring schedule reconciled by `init`; inspect the existing owner before
starting another scheduler.

---

## `ergane roadmap status`

The roadmap's disposition: whether the schedule is running, which run is
current, when the next tick fires, whether dispatch is running or paused, what
is running, and what is parked.

The command resolves the schedule/run that owns this corpus and queries it.
An unqueryable or failing workflow task is a degraded reading, not an empty
roadmap. Read its named failure and inspect the recorded run before considering
any repair.

`--json` prints the query result, without the surrounding schedule disposition;
use `ergane status --json` for the joined view. If a schedule has not started
a run, this command currently emits a human "no run has started yet" message
even with `--json`.

---

## `ergane roadmap pause` / `resume`

Stop and start dispatch at its discovered owner. For a schedule-owned roadmap,
pause stops further scheduled runs and resume permits the next tick. For a
workflow-owned roadmap, the command signals that workflow's dispatch loop.
Already-running child epics are unaffected. If only an unowned run can be found,
the command warns that a later schedule tick could start a fresh run.

Whether a pause is deliberate is not something the tool can tell you. When you
find dispatch paused and do not know why, find out before resuming — that is a
decision someone made.

Signal verbs normally return silently on success. A successful send does not
prove a new tick or child dispatch has occurred; inspect status afterward.

---

## `ergane roadmap promote <specs-root> --spec DIR`

Signal that a draft spec should be treated as ready by this roadmap. This does
not edit its frontmatter or bypass dependencies/preflight, and it does not grant
queue priority over other ready specs. It can make work dispatchable, so it is
an execution decision rather than a status annotation.

---

## `ergane roadmap unpark <specs-root> --spec DIR`

Release a spec the roadmap parked.

A **park** is the roadmap declining to dispatch something it otherwise could,
and it always has a reason — the commonest is that the spec is not visible in
the tree the roadmap derives its delta from. `ergane status specs` reports the
parked count; `roadmap status` names them.

---

## Two behaviours that surprise operators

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

## See also

- [`ergane status`](status.md) — the roadmap's disposition alongside everything else
- [`ergane build`](build.md) — the dials, and how to steer an epic the roadmap started
- [`ergane spec`](spec.md) — what makes a spec ready in the first place
