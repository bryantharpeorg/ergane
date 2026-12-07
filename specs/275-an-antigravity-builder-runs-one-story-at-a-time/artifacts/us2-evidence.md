# 275-US2 evidence: an Antigravity attempt runs and leaves its evidence

Base: `e318bace00d8f36ccb8006fe91831ab8d76ba61d`. Every run below was made in
this worktree.

## The failing tests first (T007)

`tests/stub_agy.py` and
`tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py` were run
against this base's `factory/`, which carries US1's adapter and none of US2:

```
$ uv run pytest -q -o addopts= tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py
13 failed, 7 passed in 0.98s
```

The seven passes are the controls this story must keep true: the prompt
already arrives as one user line, including a 131,073-byte prompt (US1-S1,
US2-S2); a `user_input` step and a bare `init` are no turn (US2-S4); exit 0
behind a `SUCCESS` result is `COMPLETED` (US2-S5); a stream with no result is
unknown usage (US2-S7).

| Failing test | Why it failed on the base |
| --- | --- |
| `test_stdout_and_stderr_are_archived_under_the_runners_own_names` | `FileNotFoundError`: no `antigravity-events.jsonl`; US1 interleaves the stream into `stdout.log` |
| `test_a_stream_with_no_result_writes_no_final_text` | `AGENT_ERROR` expected, got `COMPLETED` (exit 0 with no result) |
| `test_only_an_agent_response_or_tool_step_is_a_turn[agent_response]`, `[tool]` | `AGENT_ERROR` expected, got `PRE_AGENT_FAILURE`: US1's `_turn_happened` answers no |
| `test_exit_zero_without_a_success_result_is_not_completed` (4 cases) | `AGENT_ERROR` expected, got `COMPLETED` |
| `test_authentication_required_on_stderr_is_an_auth_failure` (2 cases) | `AUTH_FAILURE` expected, got `COMPLETED` |
| `test_the_results_usage_becomes_the_usage_document` | status `complete` expected, got `unknown` |
| `test_a_result_without_integer_counts_is_not_complete` | status `partial` expected, got `unknown` |
| `test_a_packet_excludes_the_antigravity_raw_files` | packet item `included`, not `refused` |

## The development check (T013)

US2's development command from the plan, with the ten existing modules it
names unedited:

```
$ uv run pytest -q tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_160_us3_typed_classification.py tests/test_155_us2_codex_refusal.py tests/test_codex_usage_evidence.py tests/test_usage_accounting_repair.py tests/test_operator_question.py tests/test_attestation_archive.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1170 passed, 3 warnings in 43.04s
```

A wider run, over the 62 test modules that touch the seams this story edits
(`stub_codex`, `stub_agent`, `_classify_auth_failure`, `archive_execution_usage`,
the raw-file names, `SharedAttemptPolicy`, `run_agent_attempt`), before the last
two edits to `factory/`:

```
1187 passed, 12 skipped in 292.88s (0:04:52)
```

What proves a Codex archive unchanged: `CodexAdapter` now declares the three
names the policy already used, and `_raw_names` falls back to those same three
constants, so `_finish_raw_files`, `_rotate_raw_files` and `_open_invocation`
open, rotate, bound and record the same files in the same order.
`tests/test_160_us2_codex_attempt_evidence.py` and
`tests/test_160_us3_typed_classification.py` pass unedited above.

## The declared gate: FAIL

The unchanged declared gate, run alone on this tree:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
{"status": "FAIL", "errors": ["worker 2: failed: ['exit-1', 'call-failed:tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only', 'call-failed:tests/test_config.py::test_antigravity_seeded_home_holds_the_git_identity_and_no_credential'"]}
```

Both are 275-US1 tests, and both fail on one assertion, `COMPLETED` expected
and `AGENT_ERROR` returned:

```
$ uv run pytest -q tests/test_config.py -k antigravity
2 failed, 24 passed, 45 deselected in 0.15s
E       AssertionError: assert <Termination....'agent_error'> == <Termination....: 'completed'>
```

They pass on this story's base. Their stand-in child drains stdin, prints no
events and exits 0. US2 FR-008 and acceptance scenario 5 say such an attempt
is not `COMPLETED`, so this story's change to the adapter is what fails them.
`tests/test_config.py` is not in this story's `writes`. The gate above was
run before the edit the next section records.

## The ruling on `tests/test_config.py` (attempt 2)

This file is in the diff because of an operator ruling. The fork was put to
the operator on attempt 1, and the operator's answer, on Bryan's word
("Yes agree with builders proposal", 2026-12-06), was:

- Option 1 is approved. `tests/test_config.py` may be edited for this one
  change and is treated as declared for it, because the compiled graph cannot
  change mid-epic.
- In the two US1 tests, `test_antigravity_child_environment_is_the_home_and_passthrough_only`
  and `test_antigravity_seeded_home_holds_the_git_identity_and_no_credential`,
  the stand-in child is to print one `SUCCESS` result before it exits 0.
- Both tests' assertions, names and every other line of the file stay as they
  are. FR-008 and its scenario stand: an exit-0 attempt with no `result` is
  not `COMPLETED`.

**The edit is one line, in `_AntigravityStandIn.launch`,** the backend both
tests share. The command given to the child changed from draining stdin to
this, and nothing else in the file changed:

```
-import sys; sys.stdin.buffer.read()
+import os, sys; f = open(os.path.join(os.environ['ATTEMPT_ARCHIVE'], 'antigravity-events.jsonl'), 'w'); sys.stdin.buffer.read(); f.write('{"type":"result","result":{"status":"SUCCESS"}}\n'); f.close()
```

**Why the child writes the file instead of calling `print`.** The ruling's
word is "print", and a plain `print` was tried first. It left both tests
failing with `AGENT_ERROR`. The cause is in the stand-in backend, not in the
adapter: its `launch` sends the child's stdout to `DEVNULL`, so nothing a
child prints reaches `antigravity-events.jsonl`, and an empty stream holds no
`result`. `HostAgentBackend` and `BwrapBackend` bind the child's stdout to
that file; this stand-in does not. Rerouting its stdout would be a second
edit to a line the ruling said to leave alone. The child's environment carries
`ATTEMPT_ARCHIVE`, so the child writes its one result line to the file where
the real launch delivers stdout.

The consequences, stated plainly:

- The class docstring still says the child "only drains stdin". It is now
  slightly out of date, and it was left alone because the ruling keeps every
  other line as it is.
- No factory code changed for this. `factory/` is as it was at commit
  `4307e7e`.

**The run after the edit.** US2's development command, the two
`tests/test_config.py` tests added as the operator directed. The whole module
is what ran; it holds both of them:

```
$ uv run pytest -q tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_160_us3_typed_classification.py tests/test_155_us2_codex_refusal.py tests/test_codex_usage_evidence.py tests/test_usage_accounting_repair.py tests/test_operator_question.py tests/test_attestation_archive.py tests/test_workgraph_sweep.py tests/test_final_sweep.py tests/test_config.py
1241 passed, 3 warnings in 45.52s

$ uv run pytest -q tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only tests/test_config.py::test_antigravity_seeded_home_holds_the_git_identity_and_no_credential
2 passed in 0.09s
```

The declared gate was run again after the edit (attempt 3). See the last section.

## What this diff covers

The development run above covers these modules, with the existing ones unedited:

| Module | What it proves |
| --- | --- |
| `tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py` | Scenarios 1 to 7 and the packet exclusion |
| `tests/test_adapter.py`, `tests/test_workgraph_sweep.py` | Claude Code launch, classification and the exit-status sweep are unchanged |
| `tests/test_160_us2_codex_attempt_evidence.py`, `tests/test_160_us3_typed_classification.py`, `tests/test_155_us2_codex_refusal.py` | A Codex archive, its classification and its refusal marker are unchanged |
| `tests/test_codex_usage_evidence.py`, `tests/test_usage_accounting_repair.py` | Claude and Codex usage documents are unchanged |
| `tests/test_operator_question.py` | Operator questions are still read from `stdout.log` |
| `tests/test_attestation_archive.py` | Packet export is unchanged |
| `tests/test_final_sweep.py` | No enforcement word and no new import |
| `tests/test_config.py` | The US1 persona and adapter rules, including the two edited-stand-in tests |

## The declared gate after the edit (attempt 3)

On the tree as returned, with no file changed in this attempt, the unchanged
gate command was run four times:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
default profile (local-4):  {"status": "PASS", "errors": []}
$ ERGANE_LOCAL_PROFILE=local-8 uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
run 1: {"status": "FAIL", "errors": ["worker 4: failed: ['exit-1', 'call-failed:tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed']"]}
run 2: {"status": "FAIL", "errors": ["worker 4: failed: ['exit-1', 'call-failed:tests/test_220_partition_inventory.py::test_collection_timeout_stops_actual_descendant', 'call-failed:tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed']"]}
```

The factory's own gate for attempt 2 ran the `local-8` profile and failed on
`tests/test_180_us1_stop_before_attempt.py::test_gateway_continues_while_subscription_owner_is_busy`
(a 10 s `asyncio.wait_for` that returned at 10030 ms; 213 ms in a passing run).

**A control on the unmodified base.** The same `local-8` command was run on a
clean checkout of the base, `e318bace`, and failed the same way:

```
{"status": "FAIL", "errors": ["worker 4: failed: ['exit-1', 'call-failed:tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed']", "worker 6: failed: ['exit-1', 'call-failed:tests/test_release_path.py::test_long_listing_without_member_fails_with_named_missing_member']"]}
E       KeyError: 'test_generated_capacity.py::test_interrupted_control'
```

Each failing test is in the gate's own evidence tooling
(`tests/test_220_partition_inventory.py`, `tests/test_234_partition_result_capacity.py`,
`tests/test_release_path.py`) or the epic interpreter (`tests/test_180_us1_stop_before_attempt.py`).
None is edited by this diff, none imports the adapter, the usage runner, the
packet archive or the agent activities, and this diff changes nothing under
`scripts/`. Two of them, `test_large_failed_and_interrupted_results_stay_fail_closed`
and `test_gateway_continues_while_subscription_owner_is_busy`, passed when run
alone, `2 passed` three times; the other two were not run alone.

So the `local-8` failures are the same on the base with this story's change
absent. This diff does not cause them. It did not make the suite pass under
`local-8` on this host either, and no test was edited to make it do so. The
suite passed under the default `local-4` profile (9775 passed, 3 skipped).
Whether the gate runs `local-4` or `local-8` for this attempt is the
factory's, on the worker host.
