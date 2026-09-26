# `ergane env`

Inspect a fixed set of environment names, or the resolved gateway and Temporal
settings. The command reads local configuration and environment; it does not
probe services or change them.

```text
ergane env [--sources]
```

## Bare listing

The listing reports whether these seven names are set: `TEMPORAL_ADDRESS`,
`TEMPORAL_NAMESPACE`, `LITELLM_PROXY_URL`, `LITELLM_MASTER_KEY`,
`TELEGRAM_BOT_TOKEN`, `ERGANE_LEDGER_PATH`, `ERGANE_VERIFICATION_DB_PATH`.
Secret values are represented by `[REDACTED]`; other values are also omitted
from this listing. The default Temporal target is `localhost:7233` in namespace
`ergane`.

This is a fixed diagnostic list, **not an inventory of every variable Ergane
reads**. Its ledger/store labels still say `.factory/ledger.db` and
`.factory/verification.db`; they do not establish the runtime root used by a
worker or a particular command. See [path resolution](../configuration.md#paths-and-environment)
and use explicit store paths when inspecting retained evidence.

## `--sources`

Reports the resolved gateway endpoint, gateway credential **variable name**,
Temporal address and Temporal namespace. For each, it names the winning source
and the alternative. An environment override wins without opening the config
for that value, so the losing route is named but its contents are not read.

The report prints no credential value. It exits 0 even if a setting is unresolved
or the config is malformed; read the diagnostics. It does not inspect persona
selection, credential expiry, or every runtime path. Use
[`build credential-status`](build.md) for route-specific local credential status
and [`install --verify`](install.md) for live subsystem checks.

## Repository-specific environment helper

Ergane's own operator checkout has an environment helper:

```bash
eval "$(scripts/ergane-env.sh)"
```

It prints exports; sourcing it does not apply those exports. This helper is
specific to the repository's host configuration, not a prerequisite for every
installation. `scripts/ergane-env.sh --check` checks its sources and reports
names and lengths without printing values.
