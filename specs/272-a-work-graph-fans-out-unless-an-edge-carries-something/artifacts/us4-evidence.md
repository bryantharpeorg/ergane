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
the five reads named in the plan. Additional activity answers live entirely
in the new subclass; the shared fake keeps its original behavior. The operator
later authorized the marker fixture described below.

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

Previous attempt: development run before the operator decision (trailing whitespace omitted):

```text
$ uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py tests/test_moved_base_is_not_charged.py tests/test_258_us1_ejection_is_noticed.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_landing_poller_failure_is_visible.py tests/test_workgraph_sweep.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_ergane_status.py tests/test_final_sweep.py
=================================== FAILURES ===================================
____________ test_a_conflicted_rebase_is_still_the_debuggers_cycle _____________

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x71277651bd90>

    async def test_a_conflicted_rebase_is_still_the_debuggers_cycle(
        env: WorkflowEnvironment,
    ) -> None:
        """US1-S3's other half: the debugger budget is still charged where it should be.

        The queue observed a moved target *and* the rebase collides — the node's own
        work and what landed touch the same lines. That is not "only a moved base"
        (FR-001's word): reconciling them is work, an agent does it, and the
        debugger cycle it spends is the shipped budget of exactly one. Without this
        control, a diff could route every CONFLICT to the free path and never charge
        the debugger at all, and the attempt-count control above would not notice.
        """
        script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
        script.script_landing("us1", moved_base_conflict(), merged_snapshot())
        script.script_sync(
            "us1", clean=False, base_ref=SIBLING_LANDED, conflicted_files=("src/calc.py",)
        )

        status = await run_epic(env, script, graph=one_node())

>       assert states(status) == {"us1": NodeState.MERGED}
E       AssertionError: assert {'us1': <Node...ED: 'KILLED'>} == {'us1': <Node...ED: 'MERGED'>}
E
E         Differing items:
E         {'us1': <NodeState.KILLED: 'KILLED'>} != {'us1': <NodeState.MERGED: 'MERGED'>}
E
E         Full diff:
E           {
E         -     'us1': <NodeState.MERGED: 'MERGED'>,...
E
E         ...Full output truncated (4 lines hidden), use '-vv' to show

tests/test_moved_base_is_not_charged.py:329: AssertionError
________ test_conflict_routes_one_bounded_cycle_to_the_debugger_persona ________

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x7127810ff850>

    async def test_conflict_routes_one_bounded_cycle_to_the_debugger_persona(
        env: WorkflowEnvironment,
    ) -> None:
        """US2-S2: a sync conflict gives the debugger one bounded cycle.

        The `debugger` persona runs the recovery attempt (its alias carries the
        persona, D-026), the prompt names the conflicted files, and on pass the
        branch re-enqueues. `recovery_cycles` is bounded by the config default of 1.
        """
        script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
        pr_number = script.script_landing("us1", conflict_snapshot(), merged_snapshot())
        # The queue conflict surfaces as a sync conflict naming the dirty files.
        script.script_sync("us1", clean=False, base_ref="c0ffee",
                           conflicted_files=("src/calc.py",))

        status = await run_epic(env, script, graph=one_node())

>       assert states(status) == {"us1": NodeState.MERGED}
E       AssertionError: assert {'us1': <Node...ED: 'KILLED'>} == {'us1': <Node...ED: 'MERGED'>}
E
E         Differing items:
E         {'us1': <NodeState.KILLED: 'KILLED'>} != {'us1': <NodeState.MERGED: 'MERGED'>}
E
E         Full diff:
E           {
E         -     'us1': <NodeState.MERGED: 'MERGED'>,...
E
E         ...Full output truncated (4 lines hidden), use '-vv' to show

tests/test_interpreter.py:4990: AssertionError
____ test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged _____

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x712780f55550>

    async def test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged(
        env: WorkflowEnvironment,
    ) -> None:
        """US2-S5: CONFLICT recovery is unchanged — debugger persona, no fetch."""
        script = ScriptedWorld({"us1": [passing(), passing()]}, client=env.client)
        pr_number = script.script_landing("us1", conflict_snapshot(), merged_snapshot())
        script.script_sync("us1", clean=False, base_ref="c0ffee",
                           conflicted_files=("src/calc.py",))
        # No check-failure script: a CONFLICT recovery must not fetch.

        status = await run_epic(env, script, graph=one_node())

>       assert states(status) == {"us1": NodeState.MERGED}
E       AssertionError: assert {'us1': <Node...ED: 'KILLED'>} == {'us1': <Node...ED: 'MERGED'>}
E
E         Differing items:
E         {'us1': <NodeState.KILLED: 'KILLED'>} != {'us1': <NodeState.MERGED: 'MERGED'>}
E
E         Full diff:
E           {
E         -     'us1': <NodeState.MERGED: 'MERGED'>,...
E
E         ...Full output truncated (4 lines hidden), use '-vv' to show

tests/test_interpreter.py:5150: AssertionError
_____ test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place _____

    def test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place() -> None:
        """SC-002 as a property of the call graph.

        A second scheduler is how "dispatches only when dependencies passed" becomes
        true of one path and false of another, so the claim is first that there is
        only one path: `_ready_set` is the only thing that selects a node,
        `_run_node` is the only thing that runs one, and `run_agent_attempt` is
        started in exactly one function.
        """
        tree = parse(WORKFLOW_MODULE)
        owner = enclosing_functions(tree)

        def callers(name: str) -> set[str]:
            return {owner_name(owner, node) for node in calls_to(tree, name)}

        assert callers("_ready_set") == {"run"}
>       assert callers("_run_node") == {"run"}
E       AssertionError: assert {'_rerun', 'run'} == {'run'}
E
E         Extra items in the left set:
E         '_rerun'
E
E         Full diff:
E           {
E         +     '_rerun',
E               'run',
E           }

tests/test_workgraph_sweep.py:1533: AssertionError
=========================== short test summary info ============================
FAILED tests/test_moved_base_is_not_charged.py::test_a_conflicted_rebase_is_still_the_debuggers_cycle
FAILED tests/test_interpreter.py::test_conflict_routes_one_bounded_cycle_to_the_debugger_persona
FAILED tests/test_interpreter.py::test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged
FAILED tests/test_workgraph_sweep.py::test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place
================== 4 failed, 1414 passed in 117.74s (0:01:57) ==================
```

The previous attempt stopped on the preservation contract: the three conflict
controls pinned the historical route, and the sweep forbade T033's inline
caller. The operator has now resolved that fork in the supplied **Operator
answer**: "yes to both narrow exceptions. Do not return the story." The answer
identifies these as refinement misses and requires the original assertions,
marker-present charged-route controls, and single agent-start invariant to stay.

Authorized edits (also the test-change section of the pull request description):

- `tests/test_moved_base_is_not_charged.py::test_a_conflicted_rebase_is_still_the_debuggers_cycle` uses `without_collision_rerun` and gains the required historical-route docstring sentence.
- `tests/test_interpreter.py::test_conflict_routes_one_bounded_cycle_to_the_debugger_persona` uses that fixture and gains the same sentence.
- `tests/test_interpreter.py::test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged` uses that fixture and gains the same sentence.
- `tests/test_workgraph_sweep.py::test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place` now asserts exactly `{run, _rerun}`; its comment names 272 US4/T033 and the existing slot. The `_ready_set` and agent-start assertions are unchanged.

The shared, non-autouse fixture returns false only for `collision-rerun-v1`,
forwarding every other marker to the original implementation. Every assertion
in the three conflict tests remains unchanged (also checked by comparing their
assertion ASTs with the dispatch base). No other existing test changes beyond
T035's single status line. Marker-present spent-free-rebase, already-rerun and
RETRY-grant controls remain in the new suite. `_rerun` acquires no scheduler slot.

Fresh reproduction before those edits, covering each affected module:

```text
$ uv run pytest -q --tb=short tests/test_moved_base_is_not_charged.py tests/test_interpreter.py tests/test_workgraph_sweep.py
=========================== short test summary info ============================
FAILED tests/test_moved_base_is_not_charged.py::test_a_conflicted_rebase_is_still_the_debuggers_cycle
FAILED tests/test_interpreter.py::test_conflict_routes_one_bounded_cycle_to_the_debugger_persona
FAILED tests/test_interpreter.py::test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged
FAILED tests/test_workgraph_sweep.py::test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place
=================== 4 failed, 252 passed in 88.01s (0:01:28) ===================
```

After the authorized edits, the complete US4 development command passed.
Selected raw result lines show all four exceptions passing; the complete
log is retained in `.cache/us4/development.log`, outside the judged patch.

```text
$ uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py tests/test_moved_base_is_not_charged.py tests/test_258_us1_ejection_is_noticed.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_landing_poller_failure_is_visible.py tests/test_workgraph_sweep.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_ergane_status.py tests/test_final_sweep.py
tests/test_moved_base_is_not_charged.py::test_a_conflicted_rebase_is_still_the_debuggers_cycle PASSED [  2%]
tests/test_interpreter.py::test_conflict_routes_one_bounded_cycle_to_the_debugger_persona PASSED [ 12%]
tests/test_interpreter.py::test_conflict_recovery_runs_no_evidence_fetch_and_prompt_is_unchanged PASSED [ 12%]
tests/test_workgraph_sweep.py::test_a_node_is_picked_in_one_place_and_an_agent_started_in_one_place PASSED [ 35%]
======================= 1418 passed in 112.84s (0:01:52) =======================
```

This includes all 31 US4 tests, both-marker replays, the real mid-merge
archive, the failed-discard answer loop, payload defaults, and the unchanged
queue/payload/poller/status/sweep suites apart from the explicitly authorized
exceptions above. The factory CLI and native output check were not run (D-081);
raw git diff bytes are only an estimate.

Complete unchanged declared gate, on source commit `3449f0a`:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-2053e26c15dc42849127351590686675
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py::test_retained_worker_owner_kills_without_further_verification[True]']", "worker 1: failed: ['exit-1', 'call-failed:tests/test_builder_reasoning_effort.py::test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort[False-True]', 'call-failed:tests/test_builder_reasoning_effort.py::test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort[True-True]', 'call-failed:tests/test_builder_reasoning_effort.py::test_unsettled_bounded_owner_stops_before_further_verification[True]']", "worker 2: failed: ['exit-1', 'call-failed:tests/test_180_us2_owner_bracket.py::test_recovery_post_admission_failure_releases_exact_lease[conflicted]', 'call-failed:tests/test_239_recorded_persona_snapshot.py::test_recorded_landing_recovery_selects_its_own_limits_and_replays', 'call-failed:tests/test_252_us1_answered_resume_is_not_charged.py::test_plain_launch_retry_and_conflict_recovery_name_no_question', 'call-failed:tests/test_rung_resolves_its_own_model.py::test_a_conflicted_recovery_carries_the_conflict_rungs_model']"]}
```

Selected raw partition summaries (all four partitions completed):

```text
worker-0
FAILED tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py::test_retained_worker_owner_kills_without_further_verification[True]
1 failed, 2538 passed, 22 skipped, 8 warnings in 782.40s (0:13:02)
worker-1
FAILED tests/test_builder_reasoning_effort.py::test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort[False-True]
FAILED tests/test_builder_reasoning_effort.py::test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort[True-True]
FAILED tests/test_builder_reasoning_effort.py::test_unsettled_bounded_owner_stops_before_further_verification[True]
3 failed, 3386 passed, 1 skipped, 7 warnings in 855.12s (0:14:15)
worker-2
FAILED tests/test_180_us2_owner_bracket.py::test_recovery_post_admission_failure_releases_exact_lease[conflicted]
FAILED tests/test_239_recorded_persona_snapshot.py::test_recorded_landing_recovery_selects_its_own_limits_and_replays
FAILED tests/test_252_us1_answered_resume_is_not_charged.py::test_plain_launch_retry_and_conflict_recovery_name_no_question
FAILED tests/test_rung_resolves_its_own_model.py::test_a_conflicted_recovery_carries_the_conflict_rungs_model
4 failed, 3424 passed, 21 skipped, 32 warnings in 1093.78s (0:18:13)
worker-3
277 passed, 12 skipped in 79.16s (0:01:19)
```

The aggregate retained all 9,689 outcomes: 9,625 passed, 56 skipped, eight
failed. No source or test edits occurred during the gate. Full process and raw
pytest records remain under the gate's `.cache/parallel-...` directory, outside
the judged patch. The final documentation append records that completed run.

**T037 remains blocked, not green.** The eight cases above are seven test
functions across six additional modules. Each scripts a moved-base rejection
and a conflicted free sync, but expects the charged debugger route: model and
persona selection, a forced failure within recovery, an owner-retention check
on its second attempt, or a recovery prompt without an answered question.
Their fake archive report is empty, so FR-015 correctly ends the failed discard
before that expected recovery runs. Routing these cases to charged recovery
with the marker present would contradict FR-014. These six modules are unchanged.

The supplied Operator answer authorized exactly the four earlier edits and
said **"No other existing test changes."** A further exception is therefore a
real scope decision, not permission to alter the remaining controls. The same
question was written to `$ATTEMPT_ARCHIVE/question`, initially naming the first
new case, then updated with the complete observed set. No answer arrived within
the bounded three-minute window, nor by gate completion. No additional wait was
started and no unapproved fixture was applied.

Operator fork: authorize historical-marker fixtures for exactly these eight
cases (retaining every assertion, preserving the clean/non-recovery parameters
with the marker present, and adding FR-017 docstring explanations), or return
the story for refinement. The implementer's lean is the same narrow fixtures
already approved for the first three historical controls. The marker-present
US4 controls for spent free rebases, an already-rerun node, and an operator
RETRY grant remain passing. The four authorized tests and their original
assertions are listed in the pull request description section above.


The new Operator answer resolves that fork. Pull request description, continued:
these eight authorized cases join the four exceptions listed above (twelve total).
All assertion ASTs are unchanged; clean/non-recovery parameters retain the marker.
The shared one-marker fixture is imported; each function cites FR-017.

1. `tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py`: `test_retained_worker_owner_kills_without_further_verification[True]`.
2. `tests/test_builder_reasoning_effort.py`: `test_real_workflow_dispatch_and_conflict_recovery_keep_selected_effort[False-True]` and `[True-True]`; `test_unsettled_bounded_owner_stops_before_further_verification[True]`.
3. `tests/test_180_us2_owner_bracket.py`: `test_recovery_post_admission_failure_releases_exact_lease[conflicted]`.
4. `tests/test_239_recorded_persona_snapshot.py`: `test_recorded_landing_recovery_selects_its_own_limits_and_replays`.
5. `tests/test_252_us1_answered_resume_is_not_charged.py`: `test_plain_launch_retry_and_conflict_recovery_name_no_question`.
6. `tests/test_rung_resolves_its_own_model.py`: `test_a_conflicted_recovery_carries_the_conflict_rungs_model`.

`uv run pytest -q --tb=short` per module, before / after (same order):

```text
1 before: 1 failed, 20 passed, 1 warning in 4.41s
1 after: 21 passed, 1 warning in 3.88s
2 before: 3 failed, 25 passed in 1.21s
2 after: 28 passed in 1.26s
3 before: 1 failed, 9 passed in 16.80s
3 after: 10 passed in 16.93s
4 before: 1 failed, 65 passed, 13 warnings in 18.36s
4 after: 66 passed, 15 warnings in 13.30s
5 before: 1 failed, 56 passed in 1.76s
5 after: 57 passed in 1.77s
6 before: 1 failed, 5 passed in 1.28s
6 after: 6 passed in 1.26s
```

Fresh complete US4 development command (same command above): `1418 passed in 112.61s (0:01:52)`.

Complete unchanged declared gate on `af7ec20`: **FAIL**. Final partition summaries:

```text
worker-0: 2539 passed, 22 skipped, 8 warnings in 781.94s (0:13:01)
worker-1: 1 failed, 3388 passed, 1 skipped, 7 warnings in 853.31s (0:14:13)
worker-2: 3428 passed, 21 skipped, 34 warnings in 1097.08s (0:18:17)
worker-3: 277 passed, 12 skipped in 78.38s (0:01:18)
```

Total: 9,632 passed, 56 skipped, one failed:
`tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work`.
`assert_one_page` received two pages, expecting one. That test remains unchanged.
The Operator answer requires stopping on any failure beyond the eight; the
three-minute ferry expired without an answer. **T037 remains blocked.**
Known flake: `test-flake/test-256-retry-restarts-the-bound-pages-twice-under-hosted-load`; its case passed on the rerun.
Operator answer `81e4d85d7bbb` authorizes one unchanged gate rerun and handoff on PASS; this resolves the blocked T037 note above.
Rerun on `347805b`: `{"status": "PASS", "errors": []}`; worker-0: 2539 passed, 22 skipped; worker-1: 3389 passed, 1 skipped; worker-2: 3428 passed, 21 skipped; worker-3: 277 passed, 12 skipped; total: 9633 passed, 56 skipped, 0 failed (records: `.cache/parallel-e66d80554e2a428996c336346dc20113`).
