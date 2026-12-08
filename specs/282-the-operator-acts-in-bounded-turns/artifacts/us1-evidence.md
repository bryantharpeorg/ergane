============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 1 item

tests/test_282_us1_a_turn_acts_through_one_script.py::test_press_runs_only_the_deployed_resolve_and_logs_it ERROR [100%]

==================================== ERRORS ====================================
___ ERROR at setup of test_press_runs_only_the_deployed_resolve_and_logs_it ____

tmp_path = PosixPath('/tmp/pytest-ergane-gon5gpze/test_press_runs_only_the_deplo0')
monkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x7e6e1b542fd0>

    @pytest.fixture
    def rig(tmp_path, monkeypatch):
        monkeypatch.delenv("ERGANE_TURN_DIR", raising=False)
        monkeypatch.setenv("ERGANE_OPS_DIR", str(tmp_path))
        store = tmp_path / "verification.db"
        monkeypatch.setenv("ERGANE_VERIFICATION_DB_PATH", str(store))
        monkeypatch.setenv("ERGANE_OPERATOR_CHECKOUT", str(tmp_path / "checkout"))
        db = tmp_path / "operator" / "operator.db"
        db.parent.mkdir()
        wake, rows = load("wake"), load("rows")
        with sqlite3.connect(db) as conn:
            conn.executescript(wake.SCHEMA + rows.ROWS_SCHEMA)
            conn.execute("INSERT INTO wakes (taken_at, outcome) VALUES (?, 'ok')", (NOW.isoformat(),))
            conn.execute("INSERT INTO events VALUES (?, 1, 'deadline', 'escalation_pending', ?, 'ergane', '{}', '')",
                         ("a" * 64, "waiting-escalation"))
        with sqlite3.connect(store) as conn:
            conn.executescript(verify_store._SCHEMA_DDL)
            conn.execute("INSERT INTO escalations (escalation_id, workflow_id, epic_id, node_id, "
                         "choices, history_summary, sent_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (ESC, "waiting-escalation", EPIC, "us1", '["RETRY", "KILL"]', "past attempts", "x", "2099-01-01T00:00:00Z"))
>       return SimpleNamespace(act=load("act"), db=db, store=store, log=tmp_path / "away-log.md",
                                   ^^^^^^^^^^^
                               root=tmp_path, runner=Recorder())

tests/test_282_us1_a_turn_acts_through_one_script.py:65:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _
tests/test_282_us1_a_turn_acts_through_one_script.py:25: in load
    spec.loader.exec_module(module)
<frozen importlib._bootstrap_external>:755: in exec_module
    ???
<frozen importlib._bootstrap_external>:892: in get_code
    ???
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

self = <_frozen_importlib_external.SourceFileLoader object at 0x7e6e1af9c830>
path = '/home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us1/operator/act.py'

>   ???
E   FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/282-the-operator-acts-in-bounded-turns/us1/operator/act.py'

<frozen importlib._bootstrap_external>:950: FileNotFoundError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.20s setup    tests/test_282_us1_a_turn_acts_through_one_script.py::test_press_runs_only_the_deployed_resolve_and_logs_it

(1 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
ERROR tests/test_282_us1_a_turn_acts_through_one_script.py::test_press_runs_only_the_deployed_resolve_and_logs_it
=============================== 1 error in 0.24s ===============================
........................................................................ [ 51%]
....................................................................     [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
140 passed in 21.81s
........................................................................ [ 31%]
........................................................................ [ 63%]
........................................................................ [ 94%]
............                                                             [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
228 passed in 9.96s
