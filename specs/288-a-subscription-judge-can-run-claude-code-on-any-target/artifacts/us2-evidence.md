# US2 development evidence

Unchanged implementation, development command with `--tb=line`:

```text
=========================== short test summary info ============================
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[public-codex]
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[public-claude-code]
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[internal-codex]
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[internal-claude-code]
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[unreported-codex]
FAILED tests/test_288_us2_a_subscription_judge_scores_any_target.py::test_a_subscription_judge_scores_any_target[unreported-claude-code]
FAILED tests/test_subscription_judge_workflow.py::test_native_workflow_scores_without_a_gateway_key[PUBLIC-judged]
FAILED tests/test_subscription_judge_workflow.py::test_native_workflow_scores_without_a_gateway_key[PUBLIC-unavailable]
=================== 8 failed, 83 passed, 1 warning in 13.30s ===================
```
