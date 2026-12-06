# 275-US1 evidence: a persona can name the Antigravity runner

Base: `ee38d16987ba9f12f6ed7cda4c2c8d0a50db6b2a`. Every run below was made
in this worktree.

## The failing tests first (T001)

The tests were written and run before any file under `factory/` changed.
The test file at that run differed from the final one in two places, both
test defects found and corrected while implementing:

- the unlisted-effort cases included `None`, which is a persona that declares
  no effort and loads;
- the environment test expected `TERM` from a worker that does not carry it.

```
$ uv run pytest -q tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py
28 failed, 1 passed in 0.24s
```

| Tests | Why they failed on the base |
| --- | --- |
| 20 registry tests | `ConfigError`: persona 'antigravity-implementer': field 'agent' names an agent the factory cannot run: 'antigravity' (known agents: claude-code, codex) |
| `test_adapter_for_returns_the_antigravity_adapter` and the two argv tests | `AdapterError`: no adapter for agent 'antigravity' (known: claude-code, codex) |
| the two effort-refusal tests | `AssertionError`: Regex pattern did not match (no `AdapterError` naming the effort was raised) |
| the environment, keyring-stage and home tests | `ImportError`: cannot import name 'AntigravityAdapter' from 'factory.workgraph.adapter' |

The one pass is `test_a_claude_code_subscription_attempt_still_receives_the_token`,
the control for preserved behaviour. It passes on the base and must keep
passing.

## The development check (T006)

US1's development command from the plan, with the eleven existing modules
unedited:

```
$ uv run pytest -q tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py tests/test_adapter.py tests/test_154_us2_unknown_agent.py tests/test_155_us1_codex_gateway.py tests/test_155_us3_codex_subscription.py tests/test_us1_long_lived_token.py tests/test_builder_reasoning_effort.py tests/test_claude_builder_reasoning_effort.py tests/test_154_us1_cli_and_route.py tests/test_us2_shipped_registry.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1202 passed in 41.98s
```

No file in that list but `tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py`
is in this story's diff.

## What proves the Codex and Claude Code personas unchanged

| Suite | What it proves |
| --- | --- |
| `tests/test_builder_reasoning_effort.py` | The Codex effort rules, their refusals and a real subscription launch are unchanged. |
| `tests/test_claude_builder_reasoning_effort.py` | The Claude Code effort rules and their refusals are unchanged. |
| `tests/test_154_us1_cli_and_route.py` | Shipped manifests load with their explicit and derived routes unchanged. |
| `tests/test_154_us2_unknown_agent.py` | An unknown agent is still refused, with the known list read from `_ADAPTERS`. |
| `tests/test_155_us1_codex_gateway.py`, `tests/test_155_us3_codex_subscription.py` | The Codex launch, environment and home are unchanged on both routes. |
| `tests/test_us1_long_lived_token.py` | The pass-through list keeps its three members, and a Claude Code subscription attempt still carries `CLAUDE_CODE_OAUTH_TOKEN`. |
| `tests/test_adapter.py` | Every registered adapter resolves by its name and exposes only `run_attempt`; the Claude Code environment is exactly its allowlist. |
| `tests/test_us2_shipped_registry.py` | `personas.example.yaml` is unchanged. |
| `tests/test_workgraph_sweep.py`, `tests/test_final_sweep.py` | The exit-status and process sweeps hold, and no enforcement word is spelled under `factory/`. |

No refusal message for Codex or Claude Code was edited. The one effort-rule
message they share, "reasoning_effort requires the codex or claude-code
subscription route", is byte for byte what it was.

## The declared gate (T006)

The unchanged gate, `uv run python -m scripts.ci_evidence.parallel_gate --repo
. --timeout 3600`, run to completion on this change:

```
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'call-failed:tests/test_251_balanced_shards.py::test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only', 'call-failed:tests/test_251_balanced_shards.py::test_extra_spec_keeps_hosted_balance_and_live_repository_check']"]}
```

The gate's own per-worker records: 4096, 2764, 2608 and 279 passed; 2 failed;
18, 22, 4 and 12 skipped; 0 collection errors on every worker. The two
failures are the same test in two cases:

```
E       AssertionError: assert (501 / 528) >= 0.95
```

That check requires hosted timing observations for at least 95 per cent of the
collected test modules. This story adds one test module that has no hosted
observation, so the count goes from 501 of 527 (0.9507) to 501 of 528 (0.9489).
On the base `ee38d16` all 69 tests in `tests/test_220_partition_inventory.py`
and `tests/test_251_balanced_shards.py` pass. Nothing in this change besides
the new test module touches that count.

No hosted timing observation is written by this story. Such a record comes
from a hosted run, and one that was written here would describe a run that
did not happen. The test is left as it is.

## A write the plan does not list

`scripts/ci_evidence/groups.json` gains two lines. Registering an adapter adds
two cases to `tests/test_adapter.py`, which reads `_ADAPTERS`, and the gate's
committed group policy lists that module's cases one by one. With the two
absent, the gate refused before running any test:

```
coupled declaration must include each whole module
```

The two new cases are added to the same group, beside `[codex]`, which 237-US1
added the same way (`4c5010c`). The partition rule and the tests that police
it are not edited.
