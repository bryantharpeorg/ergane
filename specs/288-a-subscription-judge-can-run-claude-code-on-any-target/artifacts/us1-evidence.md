# US1 development evidence

Unchanged implementation, development command with `--tb=line`:

```text
=========================== short test summary info ============================
FAILED tests/test_288_us1_claude_code_judges_on_the_subscription.py::test_the_registry_admits_a_claude_code_subscription_judge_and_nothing_wider
FAILED tests/test_288_us1_claude_code_judges_on_the_subscription.py::test_the_judge_runs_claude_with_the_declared_argv_and_the_evidence_on_stdin
FAILED tests/test_288_us1_claude_code_judges_on_the_subscription.py::test_the_child_gets_the_token_in_an_empty_scratch_home_and_nothing_else
FAILED tests/test_288_us1_claude_code_judges_on_the_subscription.py::test_no_token_is_unavailable_before_any_child_starts
FAILED tests/test_288_us1_claude_code_judges_on_the_subscription.py::test_the_activity_heartbeats_while_claude_scores
FAILED tests/test_codex_judge.py::test_scoring_reaps_its_own_descendants[success]
FAILED tests/test_195_us5_scorer_boundary.py::test_subscription_readiness_binds_private_scorer_and_owner
FAILED tests/test_195_us5_scorer_boundary.py::test_duplicate_delivery_is_idempotent_and_rechecks_owner
================== 8 failed, 94 passed, 5 warnings in 10.63s ===================
```

Completed development command, `pytest -q` summary:

```text
======================= 165 passed, 1 warning in 13.45s ========================
```

`git status --short` before the final checkpoint:

```text
 M docs/architecture.md
 M docs/subscription-judge.md
 M factory/activities/verify_activities.py
 M factory/config.py
 M factory/verify/judge.py
 M factory/workgraph/adapter.py
 M factory/workgraph/workflow.py
 M specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us1-evidence.md
 M tests/test_288_us1_claude_code_judges_on_the_subscription.py
?? factory/verify/claude_judge.py
```
