# Ergane 0.9.0

Ergane 0.9.0 is the first release from 0.8.0. More kinds of builder can take a
story, a story graph fans out by default, a landed story collects its own
evidence, and the Operator's work starts moving out of one long-running session.
It is an internal release: it is tagged and released on GitHub, and it is not
published to PyPI.

## Install

0.9.0 is not on PyPI. On a host where git can authenticate to the repository,
for example after `gh auth setup-git`, install it from the release tag:

```bash
uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.9.0"
```

For a new installation, follow [operator setup](../getting-started.md) and the
[installation reference](../cli/install.md).

## What changed since 0.8.0

- **Subscription builders launch without friction.** An answered question no
  longer spends a builder launch. Ordinary dispatch takes its Codex owner from
  the worker, a subscription Codex launch hands back its credential without an
  allowance, and a builder waiting for the Codex owner backs off instead of
  polling every second (252). Claude subscription builders pass builder
  readiness and can declare their reasoning effort (D-085), and a debugger or
  promotion rung on another runner no longer fails builder readiness.
- **The builder sandbox reaches declared caches.** The agent sandbox binds the
  caches a target declares and mounts `/etc/alternatives`, so a builder can
  reach a target's toolchain, such as Rust's `cargo` and `cc`.
- **An Antigravity builder.** Google's Antigravity CLI is a third builder
  runner, beside Claude Code and Codex. It runs one attempt at a time on its
  subscription, readiness checks that it is installed and logged in, and its
  sandbox reaches the keyring and nothing else on the session bus (275).
- **A builder needs no factory CLI.** The prompt tells a builder the base, the
  write scope and the size ceiling the factory measures against, and the
  factory measures after the builder returns (269, D-081).
- **A builder leaves the full suite to the factory.** A builder runs its
  story's development checks and stops. The factory runs the declared gates
  (276).
- **A target brings its own personas.** A `personas.d` file beside the persona
  registry replaces the personas it names for that target (D-079).
- **A work graph fans out unless an edge carries something.** Every dependency
  edge names what it carries, and a contract story lands the interfaces that
  other stories build against in parallel. A graph states its width and its
  longest chain, and a collision the free rebase cannot settle reruns only that
  story on the new head (272).
- **An attempt is handed only its own story's record.** Each attempt carries
  its own story's entry of the Refinement Record, not every story's (271).
- **An attempt the story never got is not charged to it.** A gate that never
  started is not a gate that failed, and the ladder does not spend a rung on a
  verdict that measured nothing. An answered question leaves a record, and an
  escalation says how long each attempt took (142).
- **An internal repository can land.** An organization-owned internal
  repository is an eligible target, both at readiness and in `ergane init`
  (270, D-082).
- **A landed story collects its own evidence.** After a story lands, Ergane
  fetches its CI evidence and attaches it to the story's packet, and a finished
  spec gets a rollup (274).
- **A roadmap run replays on any worker build.** A roadmap run that started a
  child replays after a worker redeploy, and `ergane roadmap status` says when
  the last run will not replay (268).
- **Gate tests fail only on what they check.** Missing hosted timings now flag
  the shard balance instead of failing the gate, an interrupted-run test stops
  only when its control says so, and the release workflow reads the wheel's name
  without racing its own pipe (277).
- **PyPI publication is a switch.** A version tag publishes to PyPI only when
  the repository variable `PUBLISH_TO_PYPI` is `true`. Otherwise the tag builds,
  validates and creates the GitHub release. 0.9.0 is released this way (283,
  D-096).
- **The Operator, phases 0 to 2.** These are repository tools, not part of the
  package. A wake with no model records the floor on a timer (280). What the
  Operator was asked and granted lives as rows in `operator.db` (281). Short
  headless turns act only through one checked script, in two capped lanes
  (282, D-094, D-095). Installing the timer and the turns is a separate step on
  each host.
- **Test reliability.** CI runners are pinned to Ubuntu 24.04, a red CI worker
  names its failing tests, a local parallel gate stops as soon as its source
  tree changes, and several intermittent test failures are fixed.

## Release scope

0.9.0 is the work landed since 0.8.0, through phase 2 of the stateless Operator
(282). Phase 3, which retires the session that holds the Operator role, is not
part of 0.9.0. Generated CI activation (233), the remaining recovery-pilot
admission work (239) and the qualification programme (222) remain deferred.

## Known issues

- The stack probe still watches only the legacy `ergane-worker.service` unit.
  A host that runs only versioned workers (`ergane-worker@<version>`) is
  reported as degraded even when those workers are healthy. A fix is planned
  for a later release.

## Support boundary

Docker/container support is not included in 0.9.0. No 0.9.0 GHCR image or
Compose release asset is published. Docker/container operation is not qualified.
Deferred specs 178 and 179 own container repair and lifecycle qualification for a
future release.
