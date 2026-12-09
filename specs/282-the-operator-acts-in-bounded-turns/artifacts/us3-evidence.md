```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us3/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us3
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 1 item

tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_fresh_deadline_claims_then_starts_a_bounded_unit FAILED [100%]

=================================== FAILURES ===================================
___________ test_a_fresh_deadline_claims_then_starts_a_bounded_unit ____________

rig = <tests.test_282_us3_the_wake_runs_turns_in_two_lanes.Rig object at 0x77618f9d81a0>

    def test_a_fresh_deadline_claims_then_starts_a_bounded_unit(rig):
        event = rig.event()
        before = len(rig.sql("SELECT * FROM claims"))
>       rig.act()

tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:97: 
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:83: in act
    load("turns").act_on(self.db, now, set(lanes), runner=self.runner, ops=self.root,
    ^^^^^^^^^^^^^
tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:20: in load
    spec.loader.exec_module(module)
<frozen importlib._bootstrap_external>:755: in exec_module
    ???
<frozen importlib._bootstrap_external>:892: in get_code
    ???
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ 

self = <_frozen_importlib_external.SourceFileLoader object at 0x77618fa291f0>
path = '/home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us3/operator/turns.py'

>   ???
E   FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us3/operator/turns.py'

<frozen importlib._bootstrap_external>:950: FileNotFoundError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.17s setup    tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_fresh_deadline_claims_then_starts_a_bounded_unit

(2 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py::test_a_fresh_deadline_claims_then_starts_a_bounded_unit
============================== 1 failed in 0.22s ===============================
```

```text
........................................................................ [ 84%]
.............                                                            [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
85 passed in 12.38s
```

```text
============================= 346 passed in 37.46s =============================
```
