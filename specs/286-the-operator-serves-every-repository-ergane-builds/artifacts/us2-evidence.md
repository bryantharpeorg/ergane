# US2 evidence

The first control ran against the unchanged assignment base, before editing the
brief. The same fixture captured `BASE_BRIEF` and `BASE_BOUNDS` in the test module;
`@TMP@` replaces its temporary root. The database held only the home repository's
empty row tables. Live commands were stubbed, and the clock was fixed.

```text
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py::test_repository_membership_and_session_start_title FAILED [100%]
>       payload = json.loads(out)
E           json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)
============================== 1 failed in 0.28s ===============================
```

The base injected nothing for the target checkout. The factory's native output
check is reserved for handoff; no factory CLI was run as a substitute.
