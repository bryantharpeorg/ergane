# US3 development evidence

Red, unchanged implementation; development command with `--tb=line`:

```text
================= 44 failed, 470 passed, 15 warnings in 47.89s =================
```

US3 focused red after test harness corrections (`--tb=line`):

```text
======================== 42 failed, 1 warning in 7.30s =========================
```

Failing IDs within `tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`:

```text
test_a_subscription_judge_may_declare_a_gateway_fallback[codex]
test_a_subscription_judge_may_declare_a_gateway_fallback[claude-code]
test_an_unavailable_subscription_judge_falls_back_to_the_gateway_and_says_so[codex]
test_an_unavailable_subscription_judge_falls_back_to_the_gateway_and_says_so[claude-code]
test_a_failing_or_unavailable_fallback_does_not_pass[retry]
test_a_failing_or_unavailable_fallback_does_not_pass[unavailable]
test_without_a_fallback_an_unavailable_judge_still_kills_the_node[codex]
test_without_a_fallback_an_unavailable_judge_still_kills_the_node[claude-code]
test_an_epic_stop_never_falls_back
test_the_stored_verdict_keeps_the_fallback_reason
test_an_outage_on_a_re_ask_keeps_the_answer_already_given
test_an_isolation_refusal_never_falls_back_and_says_so[codex]
test_an_isolation_refusal_never_falls_back_and_says_so[claude-code]
test_only_an_outage_is_classed_for_the_fallback:
[claude-code-missing-token]
[codex-missing-cli]
[codex-exit]
[codex-timeout]
[codex-cap]
[codex-failed-turn]
[claude-code-missing-cli]
[claude-code-exit]
[claude-code-timeout]
[claude-code-cap]
[claude-code-failed-turn]
[codex-tool]
[codex-model-tools]
[codex-two-messages]
[claude-code-denial]
[claude-code-two-turns]
[claude-code-max-turns]
[codex-invalid-json]
[claude-code-invalid-json]
[claude-code-exit-two-turns]
[claude-code-exit-denial]
[claude-code-exit-max-turns]
[claude-code-exit-error]
[claude-code-exit-invalid]
[claude-code-exit-wrong-type]
[claude-code-exit-multiple]
[claude-code-exit-empty]
[claude-code-exit-execution]
[claude-code-exit-budget]
```
