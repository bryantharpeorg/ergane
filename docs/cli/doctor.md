# `ergane doctor`

> run all registered probes

```
ergane doctor [--db PATH]
```

| flag | default | meaning |
| --- | --- | --- |
| `--db` | resolved runtime root / `doctor.db` | path to the findings store |

Runs every registered probe and **files any findings** into the ledger. It is
not a read-only command: a probe that fails writes a row.

## What a probe is

A check the factory runs against itself — the state of the runtime root, the
consistency of registry entries, the shape of things that have gone wrong
before. Probes live in `factory/doctor/probes.py`; discovery is by registration,
so a new probe runs the moment it exists and there is no list to update.

## Reading the result

The findings a run produces are the answer, and they are read with
[`ergane findings list`](findings.md) rather than from `doctor`'s own output.
The two commands share a store: `doctor` writes, `findings` reads and manages.

A probe that fires on something already in the ledger records a **recurrence**
against the same key rather than a new finding. That count is what later makes
"this has happened repeatedly" a fact, so running `doctor` regularly is what
gives the ledger its resolution.

## Which code and which stores it reads

**The stale-worker probe** compares the worker's start time with the code
`ergane` itself is running: the newest commit to `factory/` in a checkout, or
the time the package was installed. The directory you run it from does not
matter.

**The two wedge probes** ask the roadmap and every running epic a question that a
healthy workflow can always answer. One whose workflow task keeps failing cannot:
Temporal retries the task without end and goes on listing the workflow as running.
They file `ops/roadmap-wedged/<run>` and `ops/epic-wedged/<workflow>`, both
critical. The usual cause is a worker running other code than the workflow needs.

**The store-integrity probe** checks the findings, usage, verification and
attestation stores. It takes each path from `ERGANE_LEDGER_PATH`,
`ERGANE_VERIFICATION_DB_PATH` and `ERGANE_ATTESTATION_DB` in your shell, then
from the running worker's own environment. A worker that names no path writes to
`.factory/` in its own directory, so a store already there is checked next, and
the runtime root is last. It files one of three keys, and only the first is
critical:

| key | meaning |
| --- | --- |
| `ops/evidence-store-corruption/<store>` | the file failed SQLite's check, or the disk would not read it |
| `ops/evidence-store-missing/<store>` | nothing exists at that path |
| `ops/evidence-store-unreadable/<store>` | the file was locked or would not open |

## When to run it

After anything unusual — a killed epic, a recovered runtime root, a host that
was rebooted mid-attempt — and on a schedule if you want the recurrence counts
to mean anything. A probe that only ever runs during an incident tells you what
was broken then, not how often it breaks.

## See also

- [`ergane findings`](findings.md) — read, resolve, triage and promote what this files
- [`ergane install --verify`](install.md) — probes the control plane rather than the factory's own state
