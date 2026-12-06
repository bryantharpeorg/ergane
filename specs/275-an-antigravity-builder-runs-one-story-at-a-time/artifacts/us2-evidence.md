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
`tests/test_config.py` is not in this story's `writes` and was not edited.
