# Configuration reference

Ergane has three separate declarations: host control-plane TOML, a persona
registry, and each target repository's `ergane.yaml`. A valid declaration proves
its shape; it does not establish service availability, worker readiness, target
eligibility, or authorization to execute. Start with [setup](getting-started.md)
and use [CLI arguments](cli/options.md) for per-command overrides.

## Paths and environment

| Setting | Resolution |
| --- | --- |
| Control-plane file | `ERGANE_CONFIG_PATH`, legacy `FACTORY_CONFIG_PATH`, then `$XDG_CONFIG_HOME/ergane/config.toml` or `~/.config/ergane/config.toml` |
| Persona registry | `ERGANE_PERSONAS_PATH`, legacy `FACTORY_PERSONAS_PATH`, then an existing XDG `ergane/personas.yaml`; otherwise packaged registry data, or the checkout-root registry when package data is absent |
| Engine state base | `ERGANE_STATE_HOME`, legacy `FACTORY_STATE_HOME`, then `XDG_STATE_HOME` or `~/.local/state`; the registry is `<base>/ergane/repos.json` |
| Worker runtime root | `ERGANE_ROOT`, legacy `FACTORY_ROOT`, then `.ergane/` against the worker's working directory; an existing `.factory/` is the compatibility fallback |
| Usage ledger override | `ERGANE_LEDGER_PATH`, legacy `FACTORY_LEDGER_PATH`; `usage --db` wins for that read |
| Verification store override | `ERGANE_VERIFICATION_DB_PATH`, legacy `FACTORY_VERIFICATION_DB_PATH` |
| Temporal endpoint/namespace | `TEMPORAL_ADDRESS` and `TEMPORAL_NAMESPACE` independently override control-plane values; undeclared defaults are `localhost:7233` and `ergane` |
| Gateway endpoint/credential | `LITELLM_PROXY_URL` and `LITELLM_MASTER_KEY` override the control-plane declaration |

For modern/legacy path pairs, the modern variable wins; conflicting values and
legacy use are reported. An explicitly selected malformed registry/config
refuses instead of falling through. A registry in the current directory is not
a selection. Keep the CLI and worker environments aligned; a host-local path
in a graph must also exist on the worker host.

Runtime-root migration is explicit through `repo migrate-runtime-root`; there
is no automatic merge of two roots. Some legacy command defaults still point
to `.factory/`: in particular, `usage` without an override reads
`.factory/ledger.db`. The bare `env` listing is a fixed subset and retains old
path labels. Use explicit evidence-store paths and verify the resolved worker
root instead of inferring one command's path from another. See
[data and evidence](data-and-evidence.md).

Other declared inputs include `TELEGRAM_BOT_TOKEN`/`TELEGRAM_CHAT_ID` for the
Telegram bridge, `ERGANE_WEBHOOK_URL` for webhook delivery, and
`CLAUDE_CODE_OAUTH_TOKEN` for the explicit Claude token source. Configured
`*_env` fields can name different credential variables. Never place their
values in a repository or example. The generated systemd Codex owner wiring
uses `ERGANE_CODEX_BOOTSTRAP_SOURCE` and `ERGANE_CODEX_OWNER_PATH` from the
`[codex]` declaration below. Test-only live-service switches are covered by
[development](development.md), not installation defaults.

## Host control plane

[`ergane install`](cli/install.md) writes schema version 1. All five subsystem
tables are required even when a subsystem is disabled. This minimal example
parses without contacting any service; replace its endpoint and supply the
named secret before verification or dispatch:

```toml
# example: control-plane
version = 1

[llm]
mode = "gateway"
base_url = "http://127.0.0.1:4000"
master_key_env = "ERGANE_LLM_MASTER_KEY"

[memory]
backend = "none"

[temporal]
mode = "external"
address = "127.0.0.1:7233"
namespace = "ergane"

[telemetry]

[escalation]
adapter = "none"
```

`adapter = "none"` disables a usable operator transport. Choose and verify an
appropriate transport before work that can wait on an operator; delivery failure
has workflow consequences. This example is a schema starting point, not an
unattended-deployment recommendation.

| Table | Supported fields and defaults |
| --- | --- |
| `llm` | Required `mode`: `gateway` or `direct`. Both require `base_url`. Gateway requires `master_key_env`; `gateway_mode` defaults to `external` and also accepts `managed`. Direct requires `api_key_env`. |
| `memory` | Required `backend`: `hindsight` or `none`. Optional `url`, `api_key_env`, `operator_id`, `project_id`, `personal_bank`, `project_bank`; `timeout_s` defaults to 5. Identity/bank declarations do not make recall a dispatch prerequisite. |
| `temporal` | Required `mode`: `external` or `managed`. External requires `address` and one string `namespace`; optional `api_key_env`, `tls_enabled` (false), `timeout_s` (5). Managed mode derives its local target. |
| `telemetry` | Optional `otlp_endpoint`; absence means none. `timeout_s` defaults to 5. |
| `escalation` | Required `adapter`: `telegram`, `webhook`, `none`. Optional `bot_token_env`, `chat_id_env`; `timeout_s` defaults to 30. Optional `authorized_responders` is a nonempty list of transport identities; omission leaves responders unrestricted. An empty list is refused. |
| `codex` | Optional table. `bootstrap_source` and `owner_path` must both be declared or both omitted. They name the read-only bootstrap file and durable private host owner root for native subscription credential management. |

The loader rejects unknown top-level tables and credential-shaped values in
secret-reference fields. Do not rely on unknown nested keys being rejected:
some subsystem readers ignore them. `llm.timeout_s` is not an effective knob
and is not emitted by the renderer. Re-running install renders canonical TOML;
comments, key order and blank-line layout are not preserved.

A database-backed LiteLLM gateway provides per-attempt key leasing, model
constraints and per-key usage measurements. Direct mode accepts a provider
endpoint and static key but gives up those properties. Execution identity can
still be recorded without measured cost. Acceptance by the config parser does
not make all runner/provider combinations qualified. Managed/container schema
choices likewise do not establish deployment support. The current supported
engine is the native systemd worker from a checkout; container deployment is
experimental. See [release support](release-process.md).

## Personas

The registry maps persona names to runner, route, model, scope and timeout.
The operator session's provider is independent of the builder and judge.
`ergane install` seeds the packaged example without overwriting an existing
registry and reports which registry it resolved. The package uses
`personas.example.yaml`; this repository's operator wiring is not a portable
model recommendation.

```yaml
# example: personas
implementer:
  agent: codex
  route: gateway
  model: example/builder
  fallback: null
  write_scope: worktree
  needs_worktree: true
  timeout: 3600
debugger:
  agent: codex
  route: gateway
  model: example/debugger
  fallback: null
  write_scope: worktree
  needs_worktree: true
  timeout: 3600
judge:
  agent: claude-code
  route: gateway
  model: example/judge
  fallback: null
  write_scope: read
  needs_worktree: false
  timeout: 300
```

These are deliberately placeholder aliases. Replace them with aliases served by
your gateway and choose an independent judge consistent with target policy.
Run installation requirements/discovery before authorizing live verification.

| Field | Contract |
| --- | --- |
| `agent` | Required registered runner, currently `claude-code`, `codex`, or deterministic `none`. Legacy `subscription` derives Claude subscription routing. |
| `route` | Optional: `gateway`, `subscription`, `deterministic`, `none`. Without it, Claude/Codex derive gateway, legacy `subscription` derives Claude/subscription, and `none` derives no LLM. Explicit route wins. Use meaningful runner/route pairs; schema acceptance is not runtime qualification. |
| `model` | Required key: nonempty model/alias for an LLM runner; null for `agent: none`. |
| `fallback` | Optional alias or null. Gateway aliases must be served by the selected endpoint. A gateway fallback is not a subscription credential. |
| `write_scope` | Required `worktree`, `docs`, or `read`; affects output verification. |
| `needs_worktree` | Required boolean. |
| `timeout` | Optional positive integer seconds; producing-node graph validation requires a resolved bound. Null for a deterministic persona. A story's explicit Work Graph timeout takes precedence. |
| `context_window` | Optional positive integer token count; forbidden on deterministic personas. Runner support determines how it is applied. |
| `skills` | Optional string list, reserved and unused by dispatch. Project skill files and explicitly installed operator skills are separate mechanisms. |
| `reasoning_effort` | Only valid on the `judge` persona using Codex/subscription. Required there; choices `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`. |

A Codex subscription judge also requires no fallback, read scope, no worktree,
and a timeout between 1 and 600 seconds. Account-backed execution requires
approved credential ownership and target eligibility. Do not copy an interactive
Codex home into builders or infer support from a successful registry load.
[Codex gateway setup](codex-gateway-setup.md) is a different route.

## Repository manifest

The committed manifest is `ergane.yaml`. The loader still accepts legacy
`factory.yaml`; the modern filename wins when both exist and the conflict is
reported. New documentation and examples use `ergane.yaml`. The manifest
selects standards, gates and execution policy; it does not replace the
[constitution](../.specify/memory/constitution.md).

A minimal v1 manifest for a repository with pytest installed:

```yaml
# example: manifest-v1
version: 1
runtime: bwrap
gates:
  test: "python -m pytest -q"
landing_branch: main
```

The same minimal declaration using v2, with an explicit verification loop:

```yaml
# example: manifest-v2
version: 2
runtime: bwrap
gates:
  test: "python -m pytest -q"
timeouts:
  test: 600
landing_branch: main
verify: [gates, diff_check, judge]
ladder:
  max_attempts: 3
```

These examples parse locally; executing the gate still requires the target's
tests, dependencies, sandbox and forge configuration. Add a `standards` path to
the actual policy document for your target before dispatch.

| Field | Versions | Behavior/default |
| --- | --- | --- |
| `version` | 1, 2 | Required integer 1 or 2; unknown keys refuse. |
| `runtime` | 1, 2 | Required; `bwrap` is the supported backend, not an image reference. |
| `gates` | 1, 2 | Required nonempty ordered map of names to shell commands. v1 names: `test`, `lint`, `typecheck`. v2 accepts custom names except reserved `gates`, `diff_check`, `judge`, `config`. |
| `timeouts` | 1, 2 | Optional map from declared gate to positive seconds. Undeclared gates use the verification default, currently 600 seconds. |
| `standards` | 1, 2 | Optional nonempty path; existence is checked in the worktree before execution. |
| `landing_branch` | 1, 2 | Nonempty branch name, default `main`. Pre-dispatch landing checks can require an explicit declaration. |
| `forge` | 1, 2 | Registered forge adapter name; default `github`. |
| `writes` | 1, 2 | Map from declared gate to boolean. Absent/false grants no general write exemption; true declares intentional gate writes. |
| `caches` | 1, 2 | Nonempty list of `{path, env?}`. Paths must resolve strictly beneath the operator's home; absolute or `~`-relative, never the home itself. Optional `env` names the tool's cache variable. Adds to the default uv cache. |
| `diff_refusal_bytes` | 1, 2 | Whole bytes, at least 65536; default 65536. Increasing refusal size does not increase the judge's separate 64 KiB diff budget. |
| `roadmap` | 1, 2 | Nonempty mapping of positive integers: `cadence_s` (300), `max_concurrent_epics` (1), `max_concurrent_nodes` (1). The two concurrency limits multiply. |
| `ladder` | 2 | Optional nonempty retry-policy mapping; see below. |
| `verify` | 2 | Ordered, duplicate-free subset of `gates`, `diff_check`, `judge`; gates and diff check are mandatory, judge follows both if present. Default includes all three. |
| `boundary_only_gates` | 2 | List of declared gates that still run at verification but are excluded from forge required-check matching. Default empty. |
| `artifacts` | 2 | Nonempty list of `{gate, path, type}`. Gate must be declared; path is repository-relative and cannot escape it. Types: `sbom`, `coverage`, `scan`, `opaque`. Retained artifacts do not become a passing verdict. |
| `packet` | 2 | Optional packet policy; see below. |
| `readiness` | 2 | Optional mapping: `required_tools` (empty) is at most 32 unique executable names; `static_cache_ttl_s` defaults to 300 and accepts 0–3600. |
| `supervision` | 2 | Optional mapping: `reconciliation_interval_s` defaults to 30 and accepts 5–300 seconds. |
| `account_execution` | 2 | Requires all of `target`, `route`, `halt_after_pass`. This expresses the narrow approved account pilot, not generic private-repository support. |

The account exception is specifically the organization-owned private target
`bryantharpeorg/paperpelican`, `route: subscription`, and frozen
`halt_after_pass: true`, matched against observed forge facts. Missing or
mismatched facts refuse. It permits the approved non-landing execution cell;
landing remains ineligible. Other private targets do not inherit the exception.

### Retry ladder

| Key | Default | Accepted range |
| --- | --- | --- |
| `max_attempts` | 3 | 1–10 ordinary attempts |
| `max_judge_retries` | 2 | 0–10, bounded within the ordinary attempt budget |
| `debugger_cycles` | 1 | 0–3 |
| `escalation_timeout_s` | 3600 | 60–86400 |
| `promotion_cycles` | 1 | 0–3 |
| `promotion_persona` | none | nonempty registry persona name; CLI `--promotion-persona` can override it |
| `max_pre_agent_failures` | 4 | 1–10 consecutive failures before agent execution |

Ordinary attempts, promotion and debugger cycles are different budgets. Question
expiry, pre-agent failure and landing recovery also have distinct paths; use
recorded status/attempt evidence rather than treating every retry as the same
counter. `gate_timeout_s` and `max_launch_retries` exist in the internal
verification type but are not accepted `ladder` manifest keys. Gate deadlines
belong under `timeouts`; landing dials are CLI/workflow inputs, not manifest keys.

### Packet policy

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | false | enable attempt packet production |
| `max_evidence_bytes` | 65536 | evidence byte bound |
| `max_attempts` | 2 | packet finalization attempt bound, separate from the build ladder |
| `categories` | empty | selected team attachment categories: `integration`, `uat`, `security`, `code_quality`, `sbom`, `coverage` |
| `require_complete` | false | require selected evidence categories on export |
| `max_attachment_bytes` | 8388608 | maximum bytes for one attachment |
| `max_total_attachment_bytes` | 33554432 | aggregate attachment limit; cannot be smaller than the per-attachment limit |
| `retention` | `preserve` | `preserve` or `days:<positive integer>` policy metadata |

Integer packet limits must be positive and at most 2147483647. Retention metadata
is not proof that a deletion service has run. Attachments retain exact bytes;
opaque content is not automatically redacted. See [attestation commands](cli/attestation.md)
and [data and evidence](data-and-evidence.md).

## When changes take effect

The workflow records its graph and verification/landing inputs. The graph
resolution activity records node model aliases; attempts use a per-run routing
snapshot rather than reloading the persona registry for every attempt. Editing
a trio does not replace the graph already supplied to an epic. Standards are
read for prepared attempts from pinned target content; a checkout edit is not
a replacement of that content. Re-derive graphs after authoring changes.

**Replay limitation:** `EpicWorkflow._resolve` also calls `_read_registry`
directly in workflow code for runner/route and non-node repair personas. Its
own source records this filesystem read as a determinism defect. Replay can
read changed external registry bytes; worker code pinning does not freeze that
file. Keep the selected registry stable for in-flight work. This is not a
supported hot-reconfiguration path, and moving the read into recorded activity
output is separate implementation work. See [architecture](architecture.md).

Schedules and their running roadmap executions are separate objects. `init`
reconciles the declared schedule where it owns the matching repository slug;
a current roadmap run carries its own dials, including across continue-as-new.
Manual `roadmap start` flags configure that run. Read the active schedule/run
and epic settings before concluding a manifest edit has taken effect.

Worker code is pinned by native deployment. A newer CLI or checkout does not
upgrade serving workers; use the supported deployment lifecycle and preserve
in-flight version ownership. Runtime, service, schedule and dispatch changes
are actions separate from reading this configuration. See
[operations](operations.md) and [worker reference](cli/worker.md).
