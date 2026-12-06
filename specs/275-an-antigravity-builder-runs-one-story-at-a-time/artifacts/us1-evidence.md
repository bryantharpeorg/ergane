# 275-US1 evidence: a persona can name the Antigravity runner

Base: `ee38d16987ba9f12f6ed7cda4c2c8d0a50db6b2a`. Every run below was made in
this worktree.

## Where the tests live, and why

The plan names a new module, `tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py`.
US1's tests live in **`tests/test_config.py`** instead, on the operator's
answer of 2026-12-06 (approved by Bryan).

- **Reason.** A new test module drops the hosted timing coverage below its
  0.95 floor: 501 observed modules of 527 became 501 of 528, and the declared
  gate failed on `tests/test_251_balanced_shards.py` for that reason alone.
- **The operator's decision.** Add no new module, lower no floor, and write no
  `hosted-timings.json`. `tests/test_config.py` already has a hosted timing
  observation and already tests persona loading, and it is in no preserve
  list. The operator refreshes `scripts/ci_evidence/hosted-timings.json` in a
  separate pull request; this story does not touch it.
- **What changed in that module.** New test functions, new `antigravity` and
  `claude_code_subscription` helpers with a `_antigravity` / `ANTIGRAVITY` /
  `CLAUDE_TEST_TOKEN` prefix, and the imports they need. No existing test,
  helper or constant in the module is edited. The gate's group policy treats
  the module whole, so it needs no `groups.json` line.

## The failing tests first (T001)

The tests were run against this base's `factory/config.py` and
`factory/workgraph/adapter.py`, with no file under `factory/` carrying any
Antigravity code:

```
$ uv run pytest -q tests/test_config.py
26 failed, 45 passed in 0.36s
```

| Tests | Why they failed on the base |
| --- | --- |
| 19 registry tests | `ConfigError`: persona 'antigravity-implementer': field 'agent' names an agent the factory cannot run: 'antigravity' (known agents: claude-code, codex) |
| `test_adapter_for_antigravity_returns_the_antigravity_adapter` and the three other argv tests | `AdapterError`: no adapter for agent 'antigravity' (known: claude-code, codex) |
| the environment, keyring-stage and home tests | `ImportError`: cannot import name 'AntigravityAdapter' from 'factory.workgraph.adapter' |

The 45 passes are the module's 44 existing tests, and
`test_claude_code_subscription_attempt_still_receives_the_token`, the control
for preserved behaviour. It passes on the base and must keep passing.

## The development check (T006)

US1's development command from the plan, with `tests/test_config.py` where the
plan names the new module, and the eleven existing modules unedited:

```
$ uv run pytest -q tests/test_config.py tests/test_adapter.py tests/test_154_us2_unknown_agent.py tests/test_155_us1_codex_gateway.py tests/test_155_us3_codex_subscription.py tests/test_us1_long_lived_token.py tests/test_builder_reasoning_effort.py tests/test_claude_builder_reasoning_effort.py tests/test_154_us1_cli_and_route.py tests/test_us2_shipped_registry.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1245 passed in 41.05s
```

No file in that list but `tests/test_config.py` is in this story's diff.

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

It was run twice, each time to completion and with no edit to the worktree
during the run. **Neither run passed.** Each failed on tests this story does
not touch, and on a different set each time.

Run 1:

```
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'call-failed:tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed']"]}
3621 passed, 4 skipped        (worker 0)
2928 passed, 25 skipped       (worker 1)
1 failed, 2919 passed, 15 skipped, 7 warnings   (worker 2)
279 passed, 12 skipped        (worker 3)
```

Run 2, started after run 1 finished and with no other gate running:

```
{"status": "FAIL", "errors": ["worker 1: failed: ['exit-1', 'call-failed:tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant', 'call-failed:tests/test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop', 'call-failed:tests/test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials']"]}
3621 passed, 4 skipped        (worker 0)
3 failed, 2925 passed, 25 skipped, 15 warnings   (worker 1)
2920 passed, 15 skipped       (worker 2)
279 passed, 12 skipped        (worker 3)
```

The test that failed in run 1 passed in run 2.

Why these four failures are read as timing, and not as this change:

| Test | Its failure | Same test, same tree, run alone |
| --- | --- | --- |
| `test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed` | `KeyError: 'test_generated_capacity.py::test_interrupted_control'` in the result's outcomes, in a run the worker stops by timeout | 2 failed, then 3 passed, of 5 runs (295 s, 269 s, then 219 s, 167 s, 128 s) |
| `test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant` | `AssertionError: collector left a live child` (state `R`) | passed |
| the two `test_release_path.py` tests | exit 141 (`SIGPIPE`) and a missing `listing-eof` file | passed |

The story's diff touches none of the code these tests run: `scripts/` gains
only the two `[antigravity]` lines in `groups.json` below, and the fixture
suite of the 234 test reads no group policy. The host was shared and loaded
during both runs (load average 10 to 13; 32 CPUs). No claim is made that the
gate passed, and those four tests are left exactly as they are: they are
not in this story's write list, and a test is not edited to reach a pass.

## A write the plan does not list

`scripts/ci_evidence/groups.json` gains two lines, approved by the operator on
2026-12-06 as part of US1. Registering an adapter adds two cases to
`tests/test_adapter.py`, which reads `_ADAPTERS`, and the gate's committed
group policy lists that module's cases one by one. With the two absent, the
gate refused before running any test:

```
coupled declaration must include each whole module
```

The two lines are the new parametrized `[antigravity]` node ids and nothing
else, added to the group `[codex]` is in. The partition rule and the tests that
police it are not edited.
