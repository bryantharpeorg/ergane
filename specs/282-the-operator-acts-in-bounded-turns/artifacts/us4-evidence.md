============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us4/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us4
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 1 item

tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due FAILED [100%]

=================================== FAILURES ===================================
____________ test_a_later_epic_completion_makes_the_pending_row_due ____________

rig = <tests.test_282_us4_a_queued_action_runs_once.QueueRig object at 0x7d5faa2e1a90>

    def test_a_later_epic_completion_makes_the_pending_row_due(rig):
        queue_id = rig.queue()
        event_id = rig.floor_event()
>       due = load("turns").due_rows(rig.db, NOW)
              ^^^^^^^^^^^^^^^^^^^^^^
E       AttributeError: module 'operator_282_turns' has no attribute 'due_rows'

tests/test_282_us4_a_queued_action_runs_once.py:49: AttributeError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.17s setup    tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due
0.02s call     tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due

(1 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_282_us4_a_queued_action_runs_once.py::test_a_later_epic_completion_makes_the_pending_row_due
============================== 1 failed in 0.26s ===============================

........................................................................ [ 72%]
...........................                                              [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
99 passed in 8.63s
