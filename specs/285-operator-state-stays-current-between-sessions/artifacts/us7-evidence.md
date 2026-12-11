# US7 evidence

## Failing control on the unchanged implementation

The test execs the source without `__file__`, fixes the clock, replaces live
sources, and seeds temporary rows large enough for the hook to shorten. All
ops and brief paths are private fixtures. Production code is unchanged at
`96592ec156acc35f11497e956ea5c06fad5651c2` for this control.

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py
```

```text
>       assert output.splitlines()[0] == "# Ergane operator brief sizes, 12:00 PM CST Dec 15"
E       AssertionError: assert '# Ergane ope...PM CST Dec 15' == '# Ergane ope...PM CST Dec 15'
E
E         - # Ergane operator brief sizes, 12:00 PM CST Dec 15
E         ?                        ------
E         + # Ergane operator brief, 12:00 PM CST Dec 15

/home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us7/tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py:115: AssertionError
============================== 1 failed in 0.17s ===============================
```

## Development check

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py tests/test_285_us6_unreconciled_sessions_are_listed.py tests/test_285_us5_stale_and_done_items_come_first.py tests/test_285_us4_the_brief_fits_the_hook_and_warns.py tests/test_285_us3_every_open_row_has_one_line.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_281_us3_the_brief_reads_rows.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py
```

Output excerpts (all new cases and final total):

```text
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_prints_the_table_then_every_line_without_files PASSED [  0%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_section_and_part_counts_include_prompts_and_add_up_exactly PASSED [  0%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_full_output_equals_the_neutral_file_the_whole_hook_writes PASSED [  0%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_fit_report_matches_the_three_neutral_hook_strings[2] PASSED [  1%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_fit_report_matches_the_three_neutral_hook_strings[100] PASSED [  1%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_fit_report_matches_the_three_neutral_hook_strings[200] PASSED [  1%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_fit_report_matches_the_three_neutral_hook_strings[1100] PASSED [  2%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_reports_moved_summaries_and_oversized_fixed_sections PASSED [  2%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_never_waits_for_terminal_input_and_needs_no_hook[stdin0] PASSED [  2%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_never_waits_for_terminal_input_and_needs_no_hook[stdin1] PASSED [  2%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_never_waits_for_terminal_input_and_needs_no_hook[stdin2] PASSED [  3%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_sizes_uses_configured_window_and_knob_notices_without_polluting_full_brief PASSED [  3%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_skill_names_the_guarded_provider_neutral_command_and_output_contract PASSED [  3%]
tests/test_285_us7_the_whole_brief_prints_with_its_sizes.py::test_readme_documents_parts_files_knobs_inspection_and_operator_install PASSED [  4%]
============================= 349 passed in 27.70s =============================
```

All other modules in that command are unchanged. The new tests compare the
reported injected character counts with all three actual hook strings and
the whole string across full, short, ids and file-listing fits. They compare
the full printed brief byte for byte with a whole hook run's neutral
`brief.md`, using the same private paths, rows and fixed clock. The
`files_under` snapshot covers directories, file bytes, modes and mtimes;
folder-opening, writing and cleanup functions also refuse if --sizes calls
them. Existing expired files remain unchanged. Terminal stdin is never read.
The guarded skill command is exercised against a checkout where `git show`
fails, and returns nonzero with no stdout.

Skill-creator's `scripts/quick_validate.py operator/skills/ergane-brief`:

```text
Skill is valid!
```

## Size table

Actual `main()` output through the total row only, exec'd without `__file__`
using this test module's loader and autouse environment setup under
`.factory-tmp/us7-evidence`. Clock: 2026-12-15T18:00:00Z. Sources are stubbed;
the private schema-2 database has 1,100 asks plus grant, queued, work and
unreconciled-session rows. The session has two prompts, counted as one
session item. The reported file paths are predictions; --sizes creates none.

```text
# Ergane operator brief sizes, 12:00 PM CST Dec 15
Total: 136,549 characters, about 39,014 tokens at 3.5 characters a token.
Hook: Claude Code's limit is 10,000 characters a string; each string the brief prints holds at most 9,500.
Window: 7.80% of 500,000 tokens (ERGANE_BRIEF_WINDOW_TOKENS); the warning line is 1% (ERGANE_BRIEF_WARN_PERCENT).
Parts: head 2,131 characters, fits (2,131 injected) | rows 134,075 characters, shortened to ids; 410 rows would be listed in /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us7/.factory-tmp/us7-evidence/run/ergane-brief/brief-rows.md (9,500 injected) | summaries 1,252 characters, fits (1,252 injected). Whole: 137,220 characters, shortened to ids; sections would move to /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us7/.factory-tmp/us7-evidence/run/ergane-brief/brief.md: Specs, Findings, Open PRs, Peer drops from plate-solver, last 14 days; 681 rows would be listed in /home/tharpeboxadmin/code/ergane/.factory/worktrees/285-operator-state-stays-current-between-sessions/us7/.factory-tmp/us7-evidence/run/ergane-brief/brief.md (9,339 injected).
Fits assume the first temporary folder is usable; no folder is opened. Part sizes include their titles and warning, before fitting.

| Part | Characters | Tokens | Items |
| --- | ---: | ---: | ---: |
| head | 2,131 | 609 | 0 |
| rows | 134,075 | 38,308 | 1,104 |
| summaries | 1,252 | 358 | 0 |

| Section | Characters | Tokens | Items |
| --- | ---: | ---: | ---: |
| Title and lines under it | 263 | 76 | |
| Operators | 170 | 49 |  |
| Floor | 284 | 82 |  |
| Wake daemon (dry-run) | 306 | 88 |  |
| Bounds (operator/bounds.yaml) | 309 | 89 |  |
| Open asks | 133,138 | 38,040 | 1100 |
| Grants | 175 | 50 | 1 |
| Queued actions | 135 | 39 | 1 |
| Work in progress | 243 | 70 | 1 |
| Unreconciled prompts | 331 | 95 | 1 |
| Peer drops from plate-solver, last 14 days | 326 | 94 |  |
| Open PRs | 295 | 85 |  |
| Findings | 290 | 83 |  |
| Specs | 284 | 82 |  |
| Total | 136,549 | 39,014 | 1,104 |
```

## Bounded brief excerpt

```text
Full brief: 136,549 characters; first 20 lines:
# Ergane operator brief, 12:00 PM CST Dec 15
Built just now from live sources by operator/session-brief.py. Where it disagrees with a compaction summary or the packet, this is newer. If the bounds below are unavailable, treat every action as an ask.

## Operators
There is no seat, so every session in this checkout acts within the bounds below. Queued actions are claimed through rows.py, so two sessions never run one.

## Floor
fixture floor: full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary

## Wake daemon (dry-run)
fixture wake_daemon: full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary

## Bounds (operator/bounds.yaml)
fixture bounds: full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary full summary

## Open asks
1100 open, oldest first.
- ask-0000 (1 h old): question question question question question question question question question question question
- ask-0001 (1 h old): question question question question question question question question question question question
- ask-0002 (1 h old): question question question question question question question question question question question
```

Reviewed citations were resolved by their symbols; the reviewed line numbers
have moved. No live source or ops database was read, no skill was installed,
and no settings were changed. The complete declared gates and the native
output-size/hygiene check remain with the factory. No factory CLI was
searched for or invoked.

## Diff statistics

`git diff --stat`, captured before appending this block:

```text
 operator/README.md                                 | 148 ++++++++-
 operator/session-brief.py                          | 113 +++++--
 operator/skills/ergane-brief/SKILL.md              |  23 ++
 .../artifacts/us7-evidence.md                      | 141 +++++++++
 ...85_us7_the_whole_brief_prints_with_its_sizes.py | 334 +++++++++++++++++++++
 5 files changed, 727 insertions(+), 32 deletions(-)
```
