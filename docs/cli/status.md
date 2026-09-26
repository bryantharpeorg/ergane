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

The following output is illustrative, not a current floor reading.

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

queue (readiness: attestation, plus landings on ergane-buildout (3359a5ae7cf8) in /workspace/ergane, read without fetching)
  072-a-stale-anchor-fails-validate-not-the-attempt  ready  dispatchable

drafts
  017-peer-channel                                         draft
  …

pace
  no epic is running
```

**roadmap** — the scheduler's disposition: whether it is running, which run is
current, when the next tick fires, whether dispatch is paused, and how many
specs are parked.

**epics** — every running epic with its stories and their states.

**queue** — the ready specs and, for each, whether it is dispatchable or what
blocks it. Read the parenthetical: it names the branch and the exact commit
readiness was computed against, and it says **read without fetching**. If you
have not fetched, the queue is answering about the tree you have.

**drafts** — everything at `draft`, which is the refinement backlog.

**pace** — each epic's measured attempt wall-times. For terminal runs, the
[observability bundle](../observability-bundle.md) also retains phase durations
and their measurement limits.

## What it does not carry

**Full attempt provenance.** Use `build status` for the recorded persona and
model where available, and `build attempts --json` for stored verification
provenance. The workflow start payload owns the frozen dispatch configuration;
the roadmap does not rewrite the on-disk `workgraph.json`. Missing fields in
older records remain unknown. Gateway prices are estimates and subscription
costs are not allocated to attempts; see [usage](usage.md).

**Anything about GitHub.** Pull requests, merge queue positions and check runs
are not in this document. `gh` is the tool for those, and a pull request's own
green check is not the gate — the merge-group build is, because it tests the
speculative merge rather than the branch.

A transport failure degrades the report and exits 3. A workflow that refuses a
query is reported as an unavailable reading while other sections remain usable;
that case can still exit 0. If Git or the landing branch is unavailable,
readiness falls back to attestation and says why. Neither exit 0 nor an empty
section establishes that every source was read successfully.

## See also

- [`ergane spec list`](spec.md) — the corpus alone, without the running floor
- [`ergane build status`](build.md) — one epic in full detail
- [`ergane roadmap status`](roadmap.md) — the scheduler alone
- [`ergane escalations list`](escalations.md) — what is waiting on you
