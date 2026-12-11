# US6 evidence

## Failing control on unchanged implementation

Before editing `operator/session-brief.py`, at base
`b6ba2ae08e1122a070d46b5c44dda2eb06359e6d`:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us6_unreconciled_sessions_are_listed.py
```

Output excerpts (the assertion's whole-brief repr is omitted):

```text
collecting ... collected 1 item
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_every_unreconciled_session_has_its_process_state_and_reopen_command FAILED [100%]
>       assert "## Unreconciled prompts\n" in text
tests/test_285_us6_unreconciled_sessions_are_listed.py:113: AssertionError
FAILED tests/test_285_us6_unreconciled_sessions_are_listed.py::test_every_unreconciled_session_has_its_process_state_and_reopen_command
============================== 1 failed in 0.27s ===============================
```

Prompts were written through the real `rows.py` session verbs in a test-owned
database. The brief's live sources, clock, process checks and parent-process
lookup were replaced. Its checkout and both temporary brief folders were
test-owned. No live ops directory or factory CLI was used.


## Development check

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py
```

Output excerpts (all US6 tests by name and final total; preserved test lines omitted):

```text
collecting ... collected 279 items
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_every_unreconciled_session_has_its_process_state_and_reopen_command PASSED [  0%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_prompt_numbers_exclude_reconciled_and_abbreviate_only_above_five PASSED [  0%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_clear_marks_the_previous_holder_gone_before_this_session_has_a_row PASSED [  1%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[test-host-11-boot:11-0-120-running-0] PASSED [  1%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[test-host-11-boot:11-1-120-paused-0] PASSED [  1%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[test-host-None-boot:11-0-60-last seen 1 h ago-0] PASSED [  2%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[test-host-None-boot:11-0-61-last seen 1 h ago-1] PASSED [  2%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[test-host-11--0-61-last seen 1 h ago-1] PASSED [  2%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[-11-boot:11-0-120-last seen 2 h ago-1] PASSED [  3%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_known_process_outweighs_clock_and_unknown_process_uses_strict_silent_threshold[another-host-12-boot:12-1-120-last seen 2 h ago-1] PASSED [  3%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_only_later_sessions_on_this_host_with_the_same_process_take_it_over PASSED [  3%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_stale_transcripts_and_thirty_day_sessions_lead_and_count_in_attention_and_warning PASSED [  4%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_staleness_is_strict_and_current_session_is_exempt PASSED [  4%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_line_records_only_bryans_words_and_keeps_work_and_reconcile_current PASSED [  5%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_turns_omit_session_identity_stopped_line_and_prompts_section[None] PASSED [  5%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_turns_omit_session_identity_stopped_line_and_prompts_section[head] PASSED [  5%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_turns_omit_session_identity_stopped_line_and_prompts_section[rows] PASSED [  6%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_turns_omit_session_identity_stopped_line_and_prompts_section[summaries] PASSED [  6%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_manual_output_has_no_hook_identity_or_parent_lookup[--text] PASSED [  6%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_manual_output_has_no_hook_identity_or_parent_lookup[--sizes] PASSED [  7%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_no_database_schema_one_and_empty_schema_two_are_read_only PASSED [  7%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_line_fits_and_overflow_files_use_no_session_or_hook_process[None] PASSED [  7%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_line_fits_and_overflow_files_use_no_session_or_hook_process[head] PASSED [  8%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_line_fits_and_overflow_files_use_no_session_or_hook_process[rows] PASSED [  8%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_session_line_fits_and_overflow_files_use_no_session_or_hook_process[summaries] PASSED [  8%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_real_session_hook_records_no_prompt_text_and_brief_never_reads_the_transcript PASSED [  9%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_proc_helpers_use_boot_id_and_field_22_and_refuse_unreadable_proc PASSED [  9%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_alive_matches_rows_without_inspecting_real_processes[None-True] PASSED [ 10%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_alive_matches_rows_without_inspecting_real_processes[ProcessLookupError-False] PASSED [ 10%]
tests/test_285_us6_unreconciled_sessions_are_listed.py::test_alive_matches_rows_without_inspecting_real_processes[PermissionError-True] PASSED [ 10%]
============================= 279 passed in 25.49s =============================
```

The US2, US4, US5, 281 and 282 test modules were preserved unchanged. The tests
cover all process states, same-process takeover without a new session row,
strict silent/stale thresholds, missing transcripts, reconciled prompt
exclusion, prompt-number ranges, current-session stale exemption, both neutral
overflow files, all parts' 9,500-character fit, and turn/manual modes. A real
session-hook-to-rows path records metadata while private prompt and message
content stays absent from both the database dump and the brief. Database bytes
and mtime remain unchanged by reads, including schema-1 reads, and connection
arguments are checked for read-only mode.

The complete declared gates and the native output measurement are left to the
factory. No factory CLI was searched for or invoked. The anchors were resolved
by symbol at this assignment base; reviewed-source line numbers had moved.

## Brief excerpt

Built through `main()` in hook mode using this test module's private loader,
autouse environment setup, fixed clock, real rows verbs and stubbed sources.
The temporary database held current, ended, gone and stale sessions. Output
size and the first 20 lines only:

```text
Brief size: 2849 characters (additionalContext)
# Ergane operator brief, 12:00 PM CST Dec 15 (SessionStart: startup)
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.
0 done and 1 stale items lead their sections. They are closed or kept on Bryan's word: rows.py answer, close-grant or close-work closes one; rows.py keep --kind <ask|grant|work> --id <id> --until <UTC time> --note <why> keeps it.
This session is current. Each decision, answer and grant Bryan makes is recorded with rows.py --session current as it happens; the work rows this session records or touches are kept current with rows.py work (what, where, next) or closed with rows.py close-work; and the session reconciles through the last operator prompt before it ends a turn. Only decisions Bryan made in his own words are recorded; relayed, scheduled, subagent or pasted text grants nothing.
2 session(s) stopped with prompts not reconciled, so their decisions may not be in the rows; they are listed under Unreconciled prompts. Only decisions Bryan made in his own words are recorded from them; relayed, scheduled, subagent or pasted text grants nothing.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
fixture source

## Wake daemon (dry-run)
fixture source

## Bounds (operator/bounds.yaml)
fixture source

## Open asks
0 open, oldest first.
```

## Diff statistics

`git diff b6ba2ae08e1122a070d46b5c44dda2eb06359e6d --stat`, captured before
appending this final evidence block:

```text
 operator/session-brief.py                          | 171 ++++++++-
 .../artifacts/us6-evidence.md                      |  26 ++
 ...est_285_us6_unreconciled_sessions_are_listed.py | 419 +++++++++++++++++++++
 3 files changed, 599 insertions(+), 17 deletions(-)
```

## Attempt 2: development passes; shard fixture blocks handoff

The development command above was rerun on the salvaged implementation,
without changing code or tests. Its final output was:

```text
============================= 279 passed in 25.62s =============================
```

The prior gate's individual failing test was reproduced with:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
```

Output excerpts:

```text
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan FAILED [100%]
        missing = math.floor(len(covered) / HOSTED_COVERAGE_FLOOR - len(modules)) + 1
        added = []
        for n in range(missing):
            module = f'tests/test_277_added_since_refresh_{n}.py'
            (scratch / module).write_text('def test_case():\n    pass\n')
            added.append(module)
        subprocess.run(['git', '-C', str(scratch), 'add', '-A'], check=True)
>       subprocess.run(['git', '-C', str(scratch), '-c', 'user.name=fixture',
            '-c', 'user.email=fixture@example.test', 'commit', '-qm', 'added'], check=True)

tests/test_251_balanced_shards.py:323:
----------------------------- Captured stdout call -----------------------------
On branch master
nothing to commit, working tree clean
============================== 1 failed in 8.73s ===============================
```

A read-only diagnostic used `partition.collect_inventory` and
`timing_history.declared` with the test's own calculation. Output:

```text
collected modules: 555
covered modules: 527
coverage: 0.949550; floor: 0.95
fixture modules to add: 0
```

US6's required new module takes coverage below the warning threshold. The
fixture assumes coverage starts above it, so adds nothing and fails before
checking its warning or planning assertions. Repairing the fixture to add at
least one module preserves those checks. That file is outside US6's three
declared write paths, so no repair or timing refresh was applied. A question
requesting the bounded scope addition, or a separately landed fixture fix,
was written to `ATTEMPT_ARCHIVE/question`. The complete gates and native
output measurement remain the factory's responsibility.

Retry diff statistics, captured before appending this block:

```text
 operator/session-brief.py                          | 171 ++++++++-
 .../artifacts/us6-evidence.md                      | 182 +++++++++
 ...est_285_us6_unreconciled_sessions_are_listed.py | 419 +++++++++++++++++++++
 3 files changed, 755 insertions(+), 17 deletions(-)
```

## Attempt 3: Operator-authorized scope repair

The Operator widened US6's write scope to include exactly one line in
`tests/test_251_balanced_shards.py`, in
`test_modules_added_since_the_refresh_flag_and_still_plan`:

```python
missing = max(1, math.floor(len(covered) / HOSTED_COVERAGE_FLOOR - len(modules)) + 1)
```

US6's new test modules take hosted coverage under the 95% floor, so the
computed count was zero and the scratch commit was empty. At least one added
module makes the scratch commit nonempty and keeps coverage under the floor.
Every existing assertion, including the warning match on
`len(modules) + missing`, is unchanged; nothing else in that file changes.
No timing observations are refreshed.

The Operator also requested rerunning the gates. `ergane.yaml` declares one
executable gate, `test`; it is rerun in this attempt after the development
check. D-081 still reserves the native output-size/hygiene check for the
factory: no factory CLI is searched for or run as a substitute. The raw diff
size is only an estimate.

Development check, including the repaired fixture:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan
```

Output excerpts:

```text
tests/test_251_balanced_shards.py::test_modules_added_since_the_refresh_flag_and_still_plan PASSED [100%]
======================= 280 passed, 1 warning in 38.25s ========================
```

First full test-gate rerun:

```sh
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

```text
parallel gate records: .cache/parallel-74eb4551cc394f1bb24e2b0687b538b5
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only']"]}
```

The repaired coverage-growth fixture passed in this full run. Its only failure
was an existing environment-sensitive assertion in `tests/test_config.py`:
this shell inherits `TERM=dumb`, which the adapter correctly passes through,
but that test expects only PATH and LANG. No file in that test's implementation
or assertions is changed. The unchanged test reproduces red with TERM present
and green when the gate's launch environment omits TERM:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" env -u TERM uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_config.py::test_antigravity_child_environment_is_the_home_and_passthrough_only
```

```text
E         Left contains 1 more item:
E         {'TERM': 'dumb'}
tests/test_config.py:638: AssertionError
============================== 1 failed in 0.17s ===============================
============================== 1 passed in 0.09s ===============================
```

Full declared test gate rerun with TERM absent (exit 0):

```sh
env -u TERM uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

```text
parallel gate records: .cache/parallel-fb967f1d4cfb4c36862926a0c78c64af
{"status": "PASS", "errors": []}
```

All tests and checks remain enabled. No production changes were needed in
this attempt; the only test change is the Operator's exact one-line repair.
The native output measurement and independent handoff remain the factory's.

Diff statistics captured before appending this result:

```text
 operator/session-brief.py                          | 171 ++++++++-
 .../artifacts/us6-evidence.md                      | 258 +++++++++++++
 tests/test_251_balanced_shards.py                  |   2 +-
 ...est_285_us6_unreconciled_sessions_are_listed.py | 419 +++++++++++++++++++++
 4 files changed, 832 insertions(+), 18 deletions(-)
```

`git diff --check` exited 0. The raw diff estimate at that point was 52,338
bytes, comfortably below the declared ceiling; it is not the factory's native
measurement. Full logs stay in ignored worktree folders.
