# US11 evidence

Failing control on unchanged source at `13521bf6620e8827e73ca96210ccdf77ce5fcbd8`:

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py::test_a_registered_repository_brief_needs_no_ergane_checkout FAILED [100%]
>       assert (code, err) == (0, "")
E       AssertionError: assert (2, 'session-...s required\n') == (0, '')
============================== 1 failed in 0.22s ===============================
```

The control execs source without `__file__`, fixes the clock and intercepts
every live command. All state paths belong to its temporary fixture.
Symbols govern the plan's moved line anchors. No factory output-check CLI
or complete declared gates were run; independent verification owns those.
