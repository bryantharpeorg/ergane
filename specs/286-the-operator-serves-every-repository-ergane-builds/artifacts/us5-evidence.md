# US5 evidence

Failing control on unchanged production base `13521bf6620e8827e73ca96210ccdf77ce5fcbd8`:

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us5_turns_run_in_their_repository.py
tests/test_286_us5_turns_run_in_their_repository.py::test_deadline_events_start_only_for_home_and_active_repositories FAILED [100%]
>       assert {turn["claim_id"] for turn in rig.turns()} == {home, active}
E         Extra items in the left set:
E         '8c192b7058ca7313eeb527b04b6e68c103a93fd7ceac8429fec0ea93816d7cb4'
E         '0e6ae7daa1c6d72450b578b8d4726143dd5fd131c527e9f729a2a1c519974ae9'
============================== 1 failed in 0.43s ===============================
```

The closed and absent repositories both launched on that base.
