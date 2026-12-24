# `ergane install`

> configure and verify the control plane

Interview the operator for the five control-plane subsystems, write
`~/.config/ergane/config.toml`, and verify what was written. Re-running loads
the existing file as defaults, so it is safe to run again to change one answer.

```
ergane install [--engine WHERE] [--engine-image REF] [--target-repo PATH] [--lock-timeout SECONDS]
ergane install --verify [--send-test-message]
ergane install --requirements
ergane install --scan [--address ADDR]
ergane install --from-file FILE
ergane install --non-interactive
```

| flag | default | meaning |
| --- | --- | --- |
| `--verify` | | skip the interview: probe the declared subsystems and report one finding per check |
| `--send-test-message` | off | with `--verify`: also deliver one test message through the escalation channel; refused without `--verify` |
| `--engine` | asked | where the engine runs: `container`, `systemd` or `none`; `container` needs a Docker daemon and an install from a source checkout |
| `--engine-image` | built from the checkout | run the engine container from an image you built from the engine's own; implies `--engine=container`, and needs no source checkout. The tag has to be the CLI's version; see [Extending the image](../container.md#extending-the-image-for-target-toolchains) |
| `--requirements` | | print the model aliases and key-management endpoints the gateway must serve |
| `--scan` | | read-only discovery: list reachable LLM endpoints and their capabilities |
| `--address` | loopback candidates | probe this address instead of the defaults |
| `--from-file` | | read interview answers from a TOML file instead of stdin |
| `--non-interactive` | | use documented defaults for every question |
| `--lock-timeout` | `30` | seconds to wait for another `ergane install` to release the config lock before refusing |
| `--target-repo` | | repository the closing demonstration scaffolds against; interactive path only |

## The four modes

**Interview** (no flags) — asks, writes, verifies.

**`--verify`** — probes what is already declared and reports one finding per
check. This is the command for "is my control plane actually up", and it is the
one to run after changing anything upstream of Ergane.

- The `llm` check completes one token on every alias the persona registry can
  dispatch, and compares what the gateway says each alias maps to with the list
  the model server itself publishes. A server that serves only one model, and not
  the mapped one, fails: such a server often answers any name, so a mistyped
  mapping would otherwise run the wrong model without a word. Where the two
  cannot be compared, or one name is only part of the other, the alias still
  passes, and the finding says the serving model is not confirmed and why. The
  model server is asked without a credential. When every persona uses a
  subscription there is no alias to complete on, so the check passes as
  `skipped by declaration` and names them. That says nothing about the
  subscriptions' own sign-ins, and starting a build still reads the gateway's
  model and key lists.
- The `host` check starts a sandbox the way a build does. On a kernel that cannot
  refuse a port it passes with a notice that sandboxes can reach Temporal:
  [what that means](../getting-started.md#if-a-sandbox-can-reach-temporal).
- The `forge` check asks the `gh` on this machine whether it declares every field
  the landing poller requests. An engine container has its own `gh`, so on a host
  that runs one the finding also prints the command that checks that one.
- The `memory` check reads the backend's data API with the key that
  `memory.api_key_env` names. A backend that is up but refuses that key fails.
- The `escalation` check asks Telegram which bot the token belongs to and
  whether that bot can see the configured chat. It sends nothing, so running
  `--verify` again while you fix something does not page you. Whether the bot may
  *post* in the chat is the one thing this does not show: add
  `--send-test-message` once, after setting the channel up, to see a message
  arrive.

**`--requirements`** — prints what the gateway must serve: the model aliases and
the key-management endpoints. Read this *before* configuring a gateway rather
than after, and hand it to whoever operates the gateway. While the persona
registry still holds its placeholders it prints the endpoints and what each
persona's model must support, then exits non-zero naming the registry file to
create or edit.

An epic may call several of these aliases close together: each builder rung, a
fallback, a debugger or closer, and the judge, for stories that run side by side.
Ergane does not check that they can be loaded at the same time. A gateway that
serves them on one machine has to hold them all together, so choose the ladder
and its fallbacks as one set.

**`--scan`** — read-only discovery. Lists reachable LLM endpoints and what they
can do. `--address` points it somewhere other than the loopback candidates. It
never sends a key, so a gateway that has one set is listed as `authentication
required`: it is up, and `ergane install` finds out the rest once you name the
variable holding its key.

## Scripted configuration

`--from-file` reads a TOML answer file; documented defaults fill omitted fields,
and **a field with no safe default causes a refusal** rather than a guess.
`docs/ergane-install-answer.example.toml` in this repository is a worked example.

`--non-interactive` is the same contract with no file: every documented default,
and a refusal where there is none.

Neither asks about personas. Where a persona registry that names your own models
is already in force, both leave it as it is. Where none is, both write the shipped
example to `~/.config/ergane/personas.yaml`, placeholders included, and its check
fails until you replace them.

`--engine` and `--engine-image` are refused beside `--non-interactive` and
`--from-file`, because both of those configure only and never reach an engine
step.

## Where the answers go

`~/.config/ergane/config.toml`. Environment variables **override** it — see
[env.md](env.md) — which is why a correctly-written config can still lose to a
stray export, and why [`ergane env --sources`](env.md) reports the route not
taken.

## Which Temporal server

The interview asks for a Temporal mode. `external` uses a server you already run
and needs its address and an existing namespace; `managed` has
`ergane worker install` run a local one under your systemd user session. Ergane
does not work without one of them: see
[a Temporal server](../getting-started.md#a-temporal-server).

An external server can also have two connection settings, and every command, the
worker and the Telegram bridge use them:

- `tls_enabled = true` connects over TLS.
- `api_key_env` names the environment variable that holds the server's API key. A
  key is always sent over TLS. When the variable is not set, a command refuses and
  names it, and the worker does not start.

Both belong to the declared `address`. When `TEMPORAL_ADDRESS` is set it names
the server instead, and that connection uses neither of them, so a key is never
sent to another server. `ergane install --verify` warns when that happens. Set the
key's variable, and leave `TEMPORAL_ADDRESS` unset, in the worker's environment as
well as in your shell.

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
