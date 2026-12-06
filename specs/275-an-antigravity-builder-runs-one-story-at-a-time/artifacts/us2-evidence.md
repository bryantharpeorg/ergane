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
