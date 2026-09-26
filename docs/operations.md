# Operate from recorded evidence

Use the reading that answers the question before choosing a recovery action.
The current CLI, worker deployment, target repository, and observed landing
branch may have different revisions. Record those identities alongside a
failure; a commit on disk does not prove a worker is serving it.

These procedures describe the current source. The [0.6.0 release](releases/0.6.0.md)
supports the native Python/worker path; Docker/container code remains
experimental and compatibility context. See [setup](getting-started.md) and
[configuration](configuration.md) before changing an installation.

## Establish the installation and target

These observations do not configure an installation or start an epic:

```bash
ergane --version
ergane env --sources
ergane repo list
ergane install --requirements
ergane repo onboard "$PWD" --json
```

Run the last command from the target root. `--version` reports local identity
and resolved endpoints without dialing them. `env` explains source precedence
and redacts known secrets. `repo onboard` checks the target's declared runtime,
gates, standards, and forge prerequisites. `install --verify` is an active
subsystem verification, not an offline configuration preview; read its failed
probe before changing configuration. [Readiness requirements](operator-readiness.md)
can name additional worker executables without changing verification gates.

Common setup failures have different owners:

| Observation | Next check |
| --- | --- |
| Wrong Temporal endpoint or namespace | Compare `env --sources` with the selected control-plane configuration; inherited environment values can win. |
| Gateway models answer but key management returns 404 | Verify the gateway's database-backed key-management setup, not just model completion. |
| Alias or persona refusal | Compare the selected registry and route with `install --requirements` and the available provider capabilities. |
| Target path missing | `--target-repo` must exist on the worker host; a URL or operator-only path is not a worker checkout. |
| Missing merge queue or required check | Read `repo onboard` and the target's forge policy; changing only a local gate does not configure GitHub. |
| No systemd user session | Native `worker install` and `deploy` cannot reach the user manager; resolve the host session before using those verbs. |

In an operator checkout of Ergane, `scripts/ergane-env.sh` prints shell exports.
The documented invocation is `eval "$(scripts/ergane-env.sh)"`. It reads host
secrets; use it only for the intended live operator shell, not as test setup.

## Read the floor and follow one epic

```bash
ergane status specs --json
ergane roadmap status specs --json
ergane spec list specs
ergane build status 001-greeting --json
ergane build attempts 001-greeting --json
ergane build why 001-greeting
ergane escalations list
ergane usage --by epic
```

Replace `001-greeting` with the reported epic ID; build verbs also accept the
`epic-` prefix. Floor/roadmap status describe dispatch and observed work.
`attempts` reads durable verification records. `why` combines those records with
the workflow's ending and queue evidence; missing or expired workflow history
can leave a useful partial explanation. Read degraded/unavailable fields even
when a command exits successfully. Transport failure is exit 3; a user-correctable
refusal is exit 1. An empty result is not proof that every possible source was read.

The current `ergane findings list` implementation opens a writable store and
reconciles promoted findings before listing them. Treat it as a command with
possible ledger writes, despite its inspection-shaped name; do not include it
in a strictly read-only audit. See [findings reference](cli/findings.md).

To inspect actual landings, select the target's declared landing branch:

```bash
ergane spec landed specs/001-greeting --default-branch ergane-buildout
```

`ergane-buildout` is Ergane's branch, not a universal default for other targets.
The default scan is `main`; using it between Ergane promotions under-reports
work. A local landing scan does not fetch. Read the branch/revision provenance
before comparing it with remote state.

The [data and evidence guide](data-and-evidence.md) explains transcripts,
verification rows, usage completeness, [audit packets](attestation-packets.md),
and [observability bundles](observability-bundle.md). Preserve those records
before cleanup. An unavailable token or cost reading is unknown, not zero.

## Dispatch a reviewed assignment

After [whole-trio refinement](spec-authoring.md), a supervised trial can stop
before landing:

```bash
ergane build ship specs/001-greeting --target-repo "$PWD" --halt-after-pass
```

This validates, derives, presents the graph, and asks for confirmation before
starting agents. It incurs execution and model costs. The halt flag leaves
successful work at `PASSED`; ordinary landing needs a separately chosen mode.
Do not launch manually while the roadmap is admitting the same ready spec.

For a blocked or parked spec, inspect its named dependency, target revision,
validation findings, and parked reason. The roadmap reads readiness from the
declared corpus but derives work from the committed target clone. Uncommitted
edits in the operator checkout cannot repair an absent target-side spec. Once
the cause is corrected, `ergane roadmap unpark specs --spec 001-greeting`
requests another admission attempt; confirm the result in the next status.
`promote` changes ordering and does not satisfy failed prerequisites.

## Choose the recovery that matches the failure

The commands in this section mutate state. Reading a failure does not authorize
an operator agent to answer an escalation, kill work, or reset branches.

| Situation | Authorized action and boundary |
| --- | --- |
| Stop future roadmap starts | `ergane roadmap pause specs` pauses the owning schedule, preventing new runs; without a schedule it signals the located run. It does not also signal an already active schedule-owned run. Inspect that run and its children before concluding the floor is drained. Resume with `ergane roadmap resume specs` only when the original hold is resolved. |
| Pause one epic | `ergane build pause 001-greeting` stops new node dispatch while in-flight ladders finish. `resume` releases that epic pause. |
| Agent asks for missing information | Inspect the pending question, then use `ergane build answer 001-greeting` to choose the question and provide the answer. |
| Ladder requires a human decision | Inspect evidence and offered choices, then use `ergane build resolve 001-greeting`. An operator agent must not choose on the human's behalf. |
| Terminate an epic deliberately | `ergane build kill 001-greeting` signals cancellation and salvage. Read back the result; never assume that sending a signal proves cleanup completed. |
| Worker/source identity mismatch | Read the expected/observed revisions and deploy a committed native worker revision through `ergane worker deploy <revision>`. Do not edit a serving checkout or restart an in-flight pinned worker to import new code. |

`worker deploy` creates a separate checkout/environment and versioned unit,
leaving old work on its existing version. An implicit `HEAD` deploy refuses a
dirty tree; an explicit revision means that commit's bytes. It needs a Git
checkout and a systemd user session. A degraded report does not make the new
worker current. Inspect the unit named by the report, for example
`systemctl --user status ergane-worker@BUILD_ID.service --no-pager`, and compare
serving identity with deployment identity. [Worker reference](cli/worker.md)
describes deployment and retiring the legacy unit. Keep old versions available
while any workflow is pinned to them.

### Queue and credential failures

For a verified node stuck in landing, read `build why`, the recorded queue
outcome, PR state, and integration-check evidence. A green PR-head build does
not prove the speculative merge passed. The landing loop distinguishes stale
bases, check failures, recovery limits, and a PR closed by a person. Diagnose
that class before resetting survivors or changing branch protection.

`ergane build credential-status --runner codex --route subscription --json`
reports recorded/local credential readiness; it does not prove a provider will
accept a new request. The route and runner are separate choices, and an unknown
result is not a successful account qualification. Correct credentials through
their declared owner and selected route. Do not copy credentials into specs,
transcripts, or per-attempt evidence, and do not silently switch a subscription
failure to paid gateway execution. [Subscription judging](subscription-judge.md)
has its own qualification and explicit return-to-gateway procedure.

### Reset survivors, then decide whether to relaunch

First inspect the compiled graph and survivors without Temporal:

```bash
ergane build salvage specs/001-greeting/workgraph.json
```

Reset is an archive/cleanup operation, **not a relaunch**:

```bash
ergane build reset 001-greeting --specs-root specs
```

It resolves the graph at `<specs-root>/<epic-id>/workgraph.json`, archives local
survivors, retires branch heads, and attempts to close associated open PRs.
Read every reported `not done` outcome; a zero exit does not establish that
every remote action succeeded. A missing workflow history can permit cleanup,
but inability to contact Temporal cannot prove it safe.

A running epic can be reset only when at least one node awaits the operator
and no node is working. Active work, an unreadable query, or an active workflow
without a waiter refuses reset. A waiting epic remains running after reset;
ending it is a separate `build kill` decision. Confirm its terminal state, repair
the actual cause, review the remaining work, re-derive with `--delta`, and then
choose a fresh dispatch. Do not reuse an old remainder graph or manually delete
salvage refs to make a launch succeed.

For an authorized relaunch, derive the current remainder and inspect the new
artifact before executing the second command:

```bash
ergane spec derive specs/001-greeting --target-repo "$PWD" --delta
ergane build start specs/001-greeting/workgraph.json --halt-after-pass
```

The second command starts agents without `ship`'s confirmation interview. This
example keeps the supervised halt before landing; changing that choice is a
dispatch decision, not an automatic consequence of reset.

## Upgrade and leave an installation

Before a native upgrade, identify running/pinned work, pause new admission as
needed, preserve required evidence, and qualify the intended version. Upgrading
the installed CLI with `uv tool upgrade ergane-cli` does not prove that any
worker is serving the new version. Deploy the chosen worker revision and verify
its report; retain a previously qualified revision for an explicit rollback.
Replay and recorded deployment compatibility determine whether old workflows
can use another worker version. [Release process](release-process.md) describes
artifact qualification. The source `engine upgrade` command is not a supported
0.6.0 Docker upgrade promise.

Use `ergane uninstall --check` to inspect teardown without stopping, deleting,
or signaling anything. Export needed repository history outside its runtime
root before forgetting it; `ergane repo forget <slug> --export <directory>`
exports and then forgets, so it is itself a mutation. Review
[teardown retention](cli/uninstall.md) before running uninstall: config/secrets,
modified skill entries, repository files, and salvage refs have distinct rules.
`--purge` and `--scrub-refs` widen deletion; neither is an ordinary repair step.

[Documentation index](README.md) · [CLI reference](cli/README.md) · [Data and evidence](data-and-evidence.md)
