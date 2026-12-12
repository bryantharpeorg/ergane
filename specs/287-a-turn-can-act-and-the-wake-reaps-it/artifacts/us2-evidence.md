# US2 development evidence

T007 control on unchanged production code. The prescribed five-module development
check used `pytest -q -o addopts=` to suppress configured verbosity and durations.

```text
FFFF.................................................................... [ 53%]
...............................................................          [100%]
=================================== FAILURES ===================================
_________ test_the_started_argv_appends_the_turns_own_rendered_prompt __________

started_turn = (<tests.test_282_us3_the_wake_runs_turns_in_two_lanes.Rig object at 0x789d7e529e80>, PosixPath('/home/tharpeboxadmin/c...ktrees/287-a-turn-can-act-and-the-wake-reaps-it/us2/.factory-tmp/pytest/base/test_the_started_argv_appends_0/turns/1'))

    def test_the_started_argv_appends_the_turns_own_rendered_prompt(started_turn):
        rig, directory = started_turn
        argv = next(call[0] for call in rig.calls if call[0][0] == "systemd-run")
        prompt_file = directory / "turn.md"
>       assert argv[argv.index("--append-system-prompt-file") + 1] == str(prompt_file)
E       AssertionError: assert '/home/tharpe...rator/turn.md' == '/home/tharpe...rns/1/turn.md'
E         
E         Skipping 87 identical leading characters in diff, use -v to show
E         - ps-it/us2/.factory-tmp/pytest/base/test_the_started_argv_appends_0/turns/1/turn.md
E         + ps-it/us2/operator/turn.md

tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:78: AssertionError
_______ test_every_script_verb_is_preceded_by_the_whole_deployed_command _______

rendered_turn = ('You are an Ergane operator turn, started by the wake for one event, with\nnobody watching.\n\nYou act on the floor o...h', ...]}, 'enableAllProjectMcpServers': False, 'hooks': {'SessionStart': [{'matcher': 'startup', 'hooks': [{...}]}]}})

    def test_every_script_verb_is_preceded_by_the_whole_deployed_command(rendered_turn):
        text, _ = rendered_turn
        verbs = {}
        for script in ("act", "rows"):
            parser = load(script).parser()
            subparsers, = [action for action in parser._actions
                          if isinstance(action, argparse._SubParsersAction)]
            verbs[script] = set(subparsers.choices)
        bare = [match.group() for match in re.finditer(r"(act|rows)\.py ([a-z][a-z-]*)", text)
                if match[2] in verbs[match[1]]
                and not text[:match.start()].endswith(f"python3 -I {REPO}/operator/")]
>       assert not bare, f"{len(bare)} bare script verbs: {bare}"
E       AssertionError: 14 bare script verbs: ['rows.py ask', 'rows.py work', 'rows.py close-work', 'act.py show', 'act.py press', 'act.py answer', 'rows.py ask', 'act.py defer', 'act.py status', 'act.py pending', 'act.py show', 'rows.py ask', 'act.py defer', 'act.py run-row']
E       assert not ['rows.py ask', 'rows.py work', 'rows.py close-work', 'act.py show', 'act.py press', 'act.py answer', ...]

tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:93: AssertionError
__ test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator ___

rendered_turn = ('You are an Ergane operator turn, started by the wake for one event, with\nnobody watching.\n\nYou act on the floor o...h', ...]}, 'enableAllProjectMcpServers': False, 'hooks': {'SessionStart': [{'matcher': 'startup', 'hooks': [{...}]}]}})

    def test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator(rendered_turn):
        text, settings = rendered_turn
        allowed = bash_prefixes(settings["permissions"]["allow"])
        denied = bash_prefixes(settings["permissions"]["deny"])
        commands = prompt_commands(text)
>       assert len(commands) == 12
E       assert 0 == 12
E        +  where 0 = len([])

tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:101: AssertionError
_________ test_the_commands_cover_exactly_the_allowlisted_script_verbs _________

rendered_turn = ('You are an Ergane operator turn, started by the wake for one event, with\nnobody watching.\n\nYou act on the floor o...h', ...]}, 'enableAllProjectMcpServers': False, 'hooks': {'SessionStart': [{'matcher': 'startup', 'hooks': [{...}]}]}})

    def test_the_commands_cover_exactly_the_allowlisted_script_verbs(rendered_turn):
        text, settings = rendered_turn
        actual = {command_pair(command) for command in prompt_commands(text)}
        expected = {command_pair(prefix) for prefix in bash_prefixes(settings["permissions"]["allow"])}
>       assert actual == expected
E       AssertionError: assert set() == {('act', 'ans... 'show'), ...}
E         
E         Extra items in the right set:
E         ('act', 'run-row')
E         ('act', 'show')
E         ('rows', 'work')
E         ('act', 'answer')
E         ('rows', 'close-work')...
E         
E         ...Full output truncated (6 lines hidden), use '-vv' to show

tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py:122: AssertionError
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
=========================== short test summary info ============================
FAILED tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py::test_the_started_argv_appends_the_turns_own_rendered_prompt
FAILED tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py::test_every_script_verb_is_preceded_by_the_whole_deployed_command
FAILED tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py::test_each_command_matches_one_allow_and_no_deny_and_has_no_shell_operator
FAILED tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py::test_the_commands_cover_exactly_the_allowlisted_script_verbs
4 failed, 131 passed in 16.40s
```

`git status --short` at the control checkpoint:

```text
?? specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us2-evidence.md
?? tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
```

T012 passing development run, with the same five modules and output options:

```text
........................................................................ [ 52%]
..................................................................       [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
138 passed in 18.18s
```

```text
Template turn.md: 3470 characters
Rendered turn.md from the started turn: 4550 characters
Rendered turn.md with 128-character tree path: 4934 characters
```

`git status --short` before the implementation commit:

```text
 M operator/turn.md
 M operator/turns.py
 M tests/test_282_us2_a_turns_tools_are_closed.py
 M tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
 M tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
```

The factory output check and complete declared gates were not run here;
the factory owns those checks. The real-turn release check belongs to the Operator.
