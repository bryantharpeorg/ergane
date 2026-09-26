# The `ergane` CLI

Use the noun guides for behavior, outputs and effects; use the generated
[argument reference](options.md) for every positional, option, choice and parser
default. Start with [operator setup](../getting-started.md) for installation,
[configuration](../configuration.md) for precedence, and
[operations](../operations.md) for recovery procedures.

This reference describes the implementation. The target's declared standards
remain authoritative; documentation does not grant permission to dispatch,
answer an escalation, change services, or publish evidence.

## Command shape

```text
ergane [--debug] [--version] <noun> [<verb>] [arguments]
```

Bare `ergane` lists the discovered nouns. `-h`/`--help` works at every parser
level. `--version` prints the installed version, local revision and resolved
endpoints without contacting those services. `--debug` enables unexpected-error
tracebacks. There is no global config option or global dry-run option.

Illustrative output from this source baseline (endpoints depend on configuration):

```text
ergane 0.6.0 (91213ff)
Temporal: localhost:7233 (namespace ergane)
Proxy: not configured
```

## Noun guides

| Noun | Purpose |
| --- | --- |
| [`skills`](skills.md) | inspect/install packaged operator skills and client aliases |
| [`install`](install.md) | configure and verify the host control plane |
| [`worker`](worker.md) | install native supervision and deploy versioned workers |
| [`engine`](engine.md) | experimental container upgrade compatibility surface |
| [`uninstall`](uninstall.md) | preview or perform host teardown |
| [`init`](init.md) | enroll a target and reconcile its declared setup |
| [`spec`](spec.md) | scaffold, validate, derive and inspect specifications |
| [`status`](status.md) | read floor and readiness observations |
| [`build`](build.md) | dispatch, inspect, explain and steer an epic |
| [`escalations`](escalations.md) | inspect open operator decisions |
| [`answer`](answer.md) | answer a free-text question by correlation id |
| [`doctor`](doctor.md) | run probes and record findings |
| [`findings`](findings.md) | manage current findings and historical observations |
| [`usage`](usage.md) | read ledger rollups with measurement coverage |
| [`repo`](repo.md) | assess targets, manage registration and runtime migration |
| [`attestation`](attestation.md) | inspect, attach, export and verify audit packets |
| [`roadmap`](roadmap.md) | start and steer scheduling over a corpus |
| [`env`](env.md) | inspect a limited environment/config diagnostic surface |
| [`completion`](completion.md) | print shell completion scripts |

## Common questions

| Question | Command |
| --- | --- |
| What is the floor doing? | `ergane status specs` |
| What is one epic doing? | `ergane build status EPIC` |
| Why did a node end? | `ergane build why EPIC NODE` |
| What verification evidence exists? | `ergane build attempts EPIC --json` |
| Which stories landed on the intended branch? | `ergane spec landed SPEC_DIR --default-branch BRANCH` |
| Is this trio structurally fit? | `ergane spec validate SPEC_DIR --target-repo TARGET_PATH` |
| What graph would this trio produce? | `ergane spec derive SPEC_DIR --target-repo TARGET_PATH --json` |
| Validate, derive and request dispatch | `ergane build ship SPEC_DIR --target-repo TARGET_PATH` |
| What fixed-choice decisions are open? | `ergane escalations list` |
| What free-text questions are open for an epic? | `ergane build answer EPIC` |
| What usage was measured? | `ergane usage --by epic` |
| Which endpoint declaration won? | `ergane env --sources` |
| What survived an old workflow? | `ergane build salvage GRAPH_PATH` |

## Effects and evidence limits

Observation commands such as `status`, `env`, `usage`, `escalations list`,
`build status/attempts/why/salvage`, `skills status`, `repo list/onboard`, and
`init --check` do not dispatch work. Some contact services; offline and read-only
are different properties. `uninstall --check` previews teardown without acting.

**`findings list` currently has a write side effect:** it opens/initializes the
store and settles promoted findings before listing. `doctor` writes findings;
`findings ingest` without `--apply` writes a separate rehearsal database.
See the [findings reference](findings.md) before using these under a read-only
brief. A status request never implicitly authorizes repair.

`spec derive --json` without `-o` prints without writing; `build ship --json`
still writes and can dispatch. `install --verify` performs live subsystem
checks. `--halt-after-pass` spends agent/gate/judge work while withholding
landing. None is a universal dry run.

Prefer JSON when a verb supports it, but preserve unavailable/partial readings.
Legacy missing-store paths in `build attempts --json` and a never-started
roadmap's `status --json` can emit human diagnostics. Zero output or exit 0 does
not establish complete observation. Review the noun's absence and failure
behavior before scripting against it.

`--target-repo` is a worker-host filesystem path. `--specs-root` defaults to
`specs` relative to the CLI's working directory where optional; compiled graphs
record absolute identities. Local files can disagree with a running workflow's
frozen input. Use its recorded dispatch to explain what actually ran.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | command completed; a report may still contain unavailable or failing readings |
| 1 | refusal, invalid user/configuration input, or handled failure |
| 2 | argument syntax rejected by argparse |
| 3 | transport/service failure; some local evidence reads use this for unreadable stores |
| 130 | interrupted with Ctrl-C |

Read the diagnostic before retrying. Commands that mutate several resources can
report partial completion. Shared-state writers with `--lock-timeout` refuse
when their bounded lock wait expires. There is no implied rollback of all earlier
successful steps.

CLI documentation is checked against parser construction without invoking its
handlers. `python scripts/docs_cli_reference.py --check` detects argument drift;
[development](../development.md) describes the broader documentation checks.
