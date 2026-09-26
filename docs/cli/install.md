# `ergane install`

> configure and verify the control plane

Interview the operator for the five control-plane subsystems, write
`~/.config/ergane/config.toml`, and verify what was written. Re-running loads
the existing file as defaults, so it is safe to run again to change one answer.

The [configuration reference](../configuration.md) covers the schema, precedence
and when changes take effect. An interview can rewrite comments and formatting;
it can also change persona choices, install supervision or reconcile a container
project when those steps are selected. Read each reported step. Configuration
success alone does not establish a working engine.

```
ergane install [--engine WHERE] [--target-repo PATH] [--lock-timeout SECONDS]
ergane install --verify
ergane install --requirements
ergane install --scan [--address ADDR]
ergane install --from-file FILE
ergane install --non-interactive
```

| flag | default | meaning |
| --- | --- | --- |
| `--verify` | | skip the interview: probe the declared subsystems and report one finding per check |
| `--engine` | asked | parser choices `container`, `systemd`, `none`; supported deployment uses native `systemd`, while `container` is experimental |
| `--requirements` | | print the model aliases and key-management endpoints the gateway must serve |
| `--scan` | | read-only discovery: list reachable LLM endpoints and their capabilities |
| `--address` | loopback candidates | probe this address instead of the defaults |
| `--from-file` | | read interview answers from a TOML file instead of stdin |
| `--non-interactive` | | use documented defaults for every question |
| `--lock-timeout` | `30` | seconds to wait for another `ergane install` to release the config lock before refusing |
| `--target-repo` | | repository the closing demonstration scaffolds against; interactive path only |

## The four modes

**Interview** (no flags) — asks, writes, verifies.

**`--verify`** — probes what is declared and reports findings. These are live
checks and can exercise configured services, including gateway key lifecycle;
this is not an offline dry run. Use after an authorized configuration change.
The verification noun returns 1 when its probe battery fails, including a
failed service probe; its detailed findings explain which dependency failed.

**`--requirements`** — prints what the gateway must serve: the model aliases and
the key-management endpoints. Read this *before* configuring a gateway rather
than after, and hand it to whoever operates the gateway.

**`--scan`** — read-only discovery. Lists reachable LLM endpoints and what they
can do. `--address` points it somewhere other than the loopback candidates.

## Scripted configuration

`--from-file` reads a TOML answer file; documented defaults fill omitted fields,
and **a field with no safe default causes a refusal** rather than a guess.
`docs/ergane-install-answer.example.toml` in this repository is a worked example.

`--non-interactive` is the same contract with no file: every documented default,
and a refusal where there is none.

`--engine` is refused beside `--non-interactive` and `--from-file`, because both
of those configure only and never reach an engine step.

## Where the answers go

`~/.config/ergane/config.toml`. Environment variables **override** it — see
[env.md](env.md) — which is why a correctly-written config can still lose to a
stray export, and why [`ergane env --sources`](env.md) reports the route not
taken.

## Agent runner and credential route

The control-plane LLM mode is not an agent selector. Builder entries in the
resolved persona registry declare the runner (`agent`, such as `codex` or
`claude-code`), credential `route`, model and fallback. The judge has its own
entry. Changing your operator client's model does not update these declarations
or a running epic's frozen configuration.

See [registry precedence](../getting-started.md#the-difference-that-will-bite-you)
before editing a registry, and [Codex gateway setup](../codex-gateway-setup.md)
for the Codex/Ollama path. Gateway setup does not require a ChatGPT login;
subscription credential ownership and qualification are a separate workflow.

## The lock

Two `ergane install` runs cannot write the config at once. `--lock-timeout`
bounds the wait and then **refuses**; it does not block indefinitely.

## See also

- [`ergane env`](env.md) — what the CLI reads and which source won
- [`ergane worker`](worker.md) — the units that actually run the factory
- [`ergane engine`](engine.md) — the container tier
- [`ergane init`](init.md) — joining a repository, which is separate from configuring the host
