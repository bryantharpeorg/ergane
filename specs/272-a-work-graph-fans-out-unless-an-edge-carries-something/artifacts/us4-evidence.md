# US4 evidence

Initial tests on unchanged production code:

```text
$ uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us4/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/272-a-work-graph-fans-out-unless-an-edge-carries-something/us4
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 2 items

tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[conflict] FAILED [ 50%]
tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[checks] FAILED [100%]

=================================== FAILURES ===================================
_____ test_collision_archives_then_prepares_then_runs_first_rung[conflict] _____

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x7cac2ad7c440>
trigger = 'conflict'

    @pytest.mark.parametrize("trigger", ["conflict", "checks"])
    async def test_collision_archives_then_prepares_then_runs_first_rung(env, trigger):
        world = collision(env, trigger)
        status = await finish(env, world)
        node = status.nodes["us1"]
        assert node.state == NodeState.MERGED
>       assert node.reruns == 1
               ^^^^^^^^^^^
E       AttributeError: 'NodeStatus' object has no attribute 'reruns'

tests/test_272_us4_collision_reruns_the_node.py:147: AttributeError
______ test_collision_archives_then_prepares_then_runs_first_rung[checks] ______

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x7cac229565d0>
trigger = 'checks'

    @pytest.mark.parametrize("trigger", ["conflict", "checks"])
    async def test_collision_archives_then_prepares_then_runs_first_rung(env, trigger):
        world = collision(env, trigger)
        status = await finish(env, world)
        node = status.nodes["us1"]
        assert node.state == NodeState.MERGED
>       assert node.reruns == 1
               ^^^^^^^^^^^
E       AttributeError: 'NodeStatus' object has no attribute 'reruns'

tests/test_272_us4_collision_reruns_the_node.py:147: AttributeError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.13s setup    tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[conflict]
0.12s call     tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[conflict]
0.11s setup    tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[checks]
0.07s call     tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[checks]

(2 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[conflict]
FAILED tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[checks]
============================== 2 failed in 0.51s ===============================
```

The cited workflow symbols were resolved by name at this assignment base.
The newer `boundary_bound_spent` read receives the same local ladder view as
the five reads named in the plan. `tests/test_interpreter.py` is unchanged;
the additional activity answers live entirely in the new subclass.

Pinned status bytes (only the explicitly authorized shape line changes):

```text
old: 'epic demo-loans  COMPLETED  execution RUNNING\nladder dials  unavailable\nlanding dials  unavailable\nus1  RUNNING  attempt 2  factory/127/us1'
new: 'epic demo-loans  COMPLETED  execution RUNNING\nshape  1 story, width 1, longest chain 1 (us1), fan-out 1.0\nladder dials  unavailable\nlanding dials  unavailable\nus1  RUNNING  attempt 2  factory/127/us1'
```

Current new US4 suite, including both-marker replay and real git archive:

```text
$ uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py
collecting ... collected 31 items

tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[conflict] PASSED [  3%]
tests/test_272_us4_collision_reruns_the_node.py::test_collision_archives_then_prepares_then_runs_first_rung[checks] PASSED [  6%]
tests/test_272_us4_collision_reruns_the_node.py::test_discard_failures_offer_only_endings_and_kill_without_crash[archive-the archive] PASSED [  9%]
tests/test_272_us4_collision_reruns_the_node.py::test_discard_failures_offer_only_endings_and_kill_without_crash[report-remote head] PASSED [ 12%]
tests/test_272_us4_collision_reruns_the_node.py::test_discard_failures_offer_only_endings_and_kill_without_crash[prepare-fresh worktree] PASSED [ 16%]
tests/test_272_us4_collision_reruns_the_node.py::test_discard_failures_offer_only_endings_and_kill_without_crash[spec-spec revision] PASSED [ 19%]
tests/test_272_us4_collision_reruns_the_node.py::test_every_report_without_a_deleted_remote_head_refuses[report0] PASSED [ 22%]
tests/test_272_us4_collision_reruns_the_node.py::test_every_report_without_a_deleted_remote_head_refuses[report1] PASSED [ 25%]
tests/test_272_us4_collision_reruns_the_node.py::test_every_report_without_a_deleted_remote_head_refuses[report2] PASSED [ 29%]
tests/test_272_us4_collision_reruns_the_node.py::test_every_report_without_a_deleted_remote_head_refuses[report3] PASSED [ 32%]
tests/test_272_us4_collision_reruns_the_node.py::test_failed_discard_keeps_its_page_until_an_ending[answers0] PASSED [ 35%]
tests/test_272_us4_collision_reruns_the_node.py::test_failed_discard_keeps_its_page_until_an_ending[answers1] PASSED [ 38%]
tests/test_272_us4_collision_reruns_the_node.py::test_failed_discard_keeps_its_page_until_an_ending[answers2] PASSED [ 41%]
tests/test_272_us4_collision_reruns_the_node.py::test_failed_discard_keeps_its_page_until_an_ending[answers3] PASSED [ 45%]
tests/test_272_us4_collision_reruns_the_node.py::test_both_triggers_replay_with_and_without_the_marker[True-conflict] PASSED [ 48%]
tests/test_272_us4_collision_reruns_the_node.py::test_both_triggers_replay_with_and_without_the_marker[True-checks] PASSED [ 51%]
tests/test_272_us4_collision_reruns_the_node.py::test_both_triggers_replay_with_and_without_the_marker[False-conflict] PASSED [ 54%]
tests/test_272_us4_collision_reruns_the_node.py::test_both_triggers_replay_with_and_without_the_marker[False-checks] PASSED [ 58%]
tests/test_272_us4_collision_reruns_the_node.py::test_spent_free_rebases_keep_the_charged_route[True-conflict] PASSED [ 61%]
tests/test_272_us4_collision_reruns_the_node.py::test_spent_free_rebases_keep_the_charged_route[True-checks] PASSED [ 64%]
tests/test_272_us4_collision_reruns_the_node.py::test_spent_free_rebases_keep_the_charged_route[False-conflict] PASSED [ 67%]
tests/test_272_us4_collision_reruns_the_node.py::test_spent_free_rebases_keep_the_charged_route[False-checks] PASSED [ 70%]
tests/test_272_us4_collision_reruns_the_node.py::test_a_second_collision_is_charged_then_escalated PASSED [ 74%]
tests/test_272_us4_collision_reruns_the_node.py::test_operator_retry_is_a_charged_cycle_even_at_a_rerun_trigger PASSED [ 77%]
tests/test_272_us4_collision_reruns_the_node.py::test_a_node_code_rejection_after_a_charged_requeue_stays_charged PASSED [ 80%]
tests/test_272_us4_collision_reruns_the_node.py::test_status_carries_compiled_edges_and_only_the_colliding_node_reruns PASSED [ 83%]
tests/test_272_us4_collision_reruns_the_node.py::test_old_payloads_default_the_new_fields_and_the_ladder_view_is_local PASSED [ 87%]
tests/test_272_us4_collision_reruns_the_node.py::test_real_archive_commits_mid_merge_markers_and_retires_only_its_remote PASSED [ 90%]
tests/test_272_us4_collision_reruns_the_node.py::test_rerun_failures_get_the_whole_first_rung_again PASSED [ 93%]
tests/test_272_us4_collision_reruns_the_node.py::test_node_code_after_a_reruns_free_rebase_cannot_rerun_twice PASSED [ 96%]
tests/test_272_us4_collision_reruns_the_node.py::test_marker_is_consulted_only_after_every_other_rerun_condition PASSED [100%]
============================== 31 passed in 5.53s ==============================
```
