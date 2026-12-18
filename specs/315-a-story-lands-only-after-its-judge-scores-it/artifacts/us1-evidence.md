# US1 development evidence

Development command (red adds `--tb=line`):

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py tests/test_288_us3_a_subscription_judge_falls_back_loudly.py tests/test_subscription_judge_workflow.py tests/test_subscription_routing.py tests/test_verify_activities.py tests/test_judge.py
```

Red run, before implementation changes (exit 1):

```text
FAILED tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py::test_gateway_override_mints_its_key_and_scores_with_it_then_replays
FAILED tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py::test_legacy_key_request_reads_the_targets_registry_then_the_shared_default
FAILED tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py::test_gateway_without_a_key_refuses_permanently_before_http[empty]
FAILED tests/test_315_us1_the_judge_key_follows_the_resolved_judge.py::test_gateway_without_a_key_refuses_permanently_before_http[blank]
================== 4 failed, 245 passed, 1 warning in 23.09s ===================
```

The factory owns the native output-size/hygiene measurement and declared
handoff gates; neither its CLI nor the complete declared gates were run here.

Green development run (exit 0):

```text
======================= 249 passed, 1 warning in 22.87s ========================
```

`git status --short` before the final checkpoint:

```text
 M factory/activities/usage_activities.py
 M factory/activities/verify_activities.py
 M factory/verify/judge.py
 M factory/verify/judge_transport.py
 M factory/workgraph/workflow.py
 M specs/315-a-story-lands-only-after-its-judge-scores-it/artifacts/us1-evidence.md
```
