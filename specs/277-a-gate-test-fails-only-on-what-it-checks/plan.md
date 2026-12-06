# Plan: A gate test fails only on what it checks

## Reviewed source

Reviewed at `f60b75a91757deafcc9b51c91e8471422f1fdca3` on `ergane-buildout` (#946, 276 US1).
First refined at `8d7885a1`. No landing between the two touches any file below;
#944 refreshed `scripts/ci_evidence/hosted-timings.json` in that span. Recheck
every anchor by symbol at your assignment base; the line numbers are hints.

**The test (US1 writes it)**
- `HOSTED_WORKER_BUDGET_S` (`tests/test_251_balanced_shards.py:17`): unchanged.
- `tests/test_251_balanced_shards.py:20` — `HostedBudgetWarning`: unchanged. The new warning class mirrors it.
- `tests/test_251_balanced_shards.py:24` — `_flag_hosted_budget`: unchanged. Its comment records Bryan's 2026-10-15 ruling that a slow plan is flagged, not failed. The new flag mirrors it.
- `tests/test_251_balanced_shards.py:106` — `_committed_plans`. It reads the declared observations at line 115 and keeps the hosted ones at line 116. The floor is the one assertion at line 120: `assert len(covered & modules) / len(modules) >= .95`.
- `tests/test_251_balanced_shards.py:162` — `test_committed_policy_balances_hosted_inventory_and_splits_local_219_237_only`: unchanged.
- `tests/test_251_balanced_shards.py:166` — `test_extra_spec_keeps_hosted_balance_and_live_repository_check`. Its scratch-copy steps are at lines 167–181. The copy at line 177 raises `FileNotFoundError` for a name the index lists and the tree no longer has. It calls `_committed_plans` on two scratch copies, and its growth-allowance assertion is `assert after_max <= before_max + allowance`.
- `tests/test_251_balanced_shards.py:245` — `test_an_over_budget_hosted_plan_is_flagged_not_failed`: unchanged. It is the model for the new flag's own test.

**test_234 (US2 writes it)**
- `OLD_RESULT_LIMIT` (`tests/test_234_partition_result_capacity.py:40`): unchanged.
- `tests/test_234_partition_result_capacity.py:64` — `_interrupted_suite`: unchanged. Its control writes `interrupted-entered` beside the record directory once its setup is durable, then sleeps 300 seconds.
- `tests/test_234_partition_result_capacity.py:397` — `_run_non_success`. The interrupted branch passes `--timeout-seconds` `"120"` at line 424, `--arm-timeout-on` the `interrupted-entered` path, and `--armed-timeout-seconds` `"5"` at line 430.
- `tests/test_234_partition_result_capacity.py:438` — `_assert_interrupted_entry`: reads `interrupted-entered` and checks it against the durable setup event.
- `tests/test_234_partition_result_capacity.py:458` — `test_interruption_waits_for_control_after_slow_prefix`: unchanged.
- `tests/test_234_partition_result_capacity.py:488` — `test_large_failed_and_interrupted_results_stay_fail_closed`. It reads the control's outcome at line 537, where the `KeyError` was raised.
- `tests/test_220_partition_execution.py:334` — `_worker` (read only, unchanged). It runs the worker with `subprocess.run(..., timeout=900)`, so the backstop must stay under 900 seconds.
- `scripts/ci_evidence/run_partition.py:938` (read only, unchanged). The supervisor's own budget is the deadline plus 300 seconds, and 1,800 seconds plus 300 when no deadline is given.

**The release path (US3 writes these two files)**
- `.github/workflows/release.yml:75` is the `Validate wheel and source distribution` step. The name read is line 84: `NAME=$(unzip -p "${WHEEL}" '*.dist-info/METADATA' | grep -m1 '^Name:' | sed 's/^Name: //')`. Lines 90–106 capture the listing, check its status and scan it. That is the form to copy.
- `tests/test_release_path.py:119` — `_run_release_workflow_dry_run`. Lines 154–167 put a controlled `unzip` on `PATH` when `listing_producer` is given. It execs the producer for `-l` and the real `unzip` otherwise.
- `_RELEASE_DRY_RUN_SCRIPT` (`tests/test_release_path.py:183`): the script mirror. Its name read is at line 214, and its listing capture follows at line 221.
- `_LONG_LISTING_RECORD` (`tests/test_release_path.py:263`) and `tests/test_release_path.py:271` — `_write_long_listing_producer`: the model for the METADATA producer.
- `tests/test_release_path.py:307` — `test_long_listing_with_present_member_reaches_the_no_publish_stop`, and `tests/test_release_path.py:330` — `test_long_listing_without_member_fails_with_named_missing_member`: the models for the new tests. They stay unchanged.
- `tests/test_release_path.py:345` — `test_release_path_builds_validates_and_stops_without_pypi_credentials`: unchanged. It runs the real `unzip`.
- `tests/test_219_test_lanes.py:728` — `test_complete_regression_workflow_is_read_only_and_release_is_gated` (read only, unchanged). It loads `release.yml` and checks its triggers, jobs and gate.
- `scripts/ci_evidence/test-lanes.json:80` (read only, unchanged). `release.yml` is in `all_extended`, so the pull request's hosted CI runs the extended lanes. That is expected.

**The planner and the timing history (read only, unchanged)**
- `scripts/ci_evidence/timing_history.py:282` — `ingest_junit`. It refuses a failed case and a run missing any inventory node (`incomplete JUnit inventory coverage`), so every committed hosted observation covers its own run completely.
- `scripts/ci_evidence/timing_history.py:98` — `estimates`. A module with no hosted timing gets `unknown_group_seconds`: the larger of 60 seconds and the 95th-percentile group cost. Its `module_estimates` entry is that figure plus any historical group cost, which is zero for a new module.
- `scripts/ci_evidence/timing_history.py:356` — `declared`: reads `groups.json` and its `timing_history_file`.
- `scripts/ci_evidence/timing_history.py:371` — `scheduling_record`.
- `scripts/ci_evidence/partition.py:649` — `build_plan`.

**What else reads the floor.** Nothing. `git grep test_251` finds only the
module itself. No other test, script, workflow or `ergane.yaml` gate names it.
The frozen CI contract, `COMPARISON_CONTRACTS` in
`scripts/ci_evidence/prepare_activation.py`, hashes the rendered workflow
profiles, not this module. `pyproject.toml` sets no `filterwarnings`, so a
warning does not fail a run.

## Dispatch

Three independent stories, with no edge between them. US1 and US2 each write
one test file. US3 writes the release workflow and its test file. Build them on
whichever builder Bryan names. US1's development command is about a minute of
collection and planning, US2's is about two minutes on an idle host, and US3's
is under a minute.
The epic adds no test module, so it cannot trip the floor it changes, even on a
base older than #944. Each story's own gate run still meets the other stories'
unfixed tests, so any of them can fail on a race another removes. Expect that,
and retry rather than widen a story.

## US1 design

**The new names**, beside `HostedBudgetWarning` and `_flag_hosted_budget`:

```python
#: The share of collected test modules the committed hosted timings should cover.
HOSTED_COVERAGE_FLOOR = 0.95


class HostedCoverageWarning(UserWarning):
    """The committed hosted timings cover too few collected modules. This flags; it never fails."""


def _flag_hosted_coverage(covered, collected, label):
    # D-091, 2026-12-06: a missing timing degrades the balance, not the gate.
    # A committed hosted observation covers its own run completely
    # (ingest_junit refuses less), so coverage under 100% only counts modules
    # added since the refresh. The planner charges each of them the hosted
    # unknown-group estimate. A worktree pinned before a refresh cannot see it,
    # so a hard floor failed correct work (275 US1, 276 US1 and US2, #941).
    ratio = covered / collected
    if ratio < HOSTED_COVERAGE_FLOOR:
        warnings.warn(HostedCoverageWarning(
            f'{label}: committed hosted timings cover {covered} of {collected} '
            f'collected test modules ({ratio:.4f}), under the '
            f'{HOSTED_COVERAGE_FLOOR} floor; refresh '
            'scripts/ci_evidence/hosted-timings.json (251 FR-003)'), stacklevel=2)
```

**In `_committed_plans`**, replace the floor assertion with exactly these two
lines, and change nothing else in the function:

```python
    assert hosted, 'no hosted timing observation is declared'
    _flag_hosted_coverage(len(covered & modules), len(modules), 'committed policy')
```

**The new tests** go at the end of `tests/test_251_balanced_shards.py`:
- `test_a_short_hosted_coverage_is_flagged_not_failed` covers US1-S3 and the
  wording. With `pytest.warns(HostedCoverageWarning, match='501 of 528
  collected test modules')`, call `_flag_hosted_coverage(501, 528,
  'control')`. Under `warnings.simplefilter('error', HostedCoverageWarning)`,
  call it with `(95, 100, ...)` and `(528, 528, ...)`. It needs no repository.
- `test_modules_added_since_the_refresh_flag_and_still_plan` covers US1-S1 and
  US1-S2. Make a scratch copy of the repository the way the extra-spec test
  does. Count the covered and collected modules there with the same
  expressions `_committed_plans` uses. Then add just enough trivial modules to
  take coverage under 95%:
  `tests/test_277_added_since_refresh_<n>.py`, each holding one `def
  test_case(): pass`. Commit them in the scratch repository. Under
  `pytest.warns(HostedCoverageWarning)`, call `_committed_plans` on the scratch.
  It asserts exact assignment and validation itself. Then assert, for each
  added module `m`, that the hosted plan's
  `timing_records['estimates']['module_estimates'][m]` equals its
  `unknown_group_seconds`.
- `test_no_declared_hosted_observation_still_fails` covers US1-S4. Make a
  scratch copy. Remove the `timing_history_file` key from its
  `scripts/ci_evidence/groups.json`, keeping the rest of the policy, and
  commit. Assert that `_committed_plans` raises `AssertionError` matching
  `no hosted timing observation is declared`.

**The scratch copy (US1-S6).** Move the extra-spec test's scratch-copy steps
(lines 167–181) into one helper, `_copy_current_source(repo, scratch)`, and call
it from the extra-spec test and from both new scratch tests. In its copy loop,
skip a name whose source does not exist as a path or a link:

```python
        if not os.path.lexists(source):
            # Listed by the index but gone from the tree: a staged file the
            # builder then moved or deleted (276 US2, 2026-12-06). The tree as
            # it stands is what this copies, so it is left out.
            continue
```

The module does not import `os` yet; add it beside `json` and `shutil`.
Keep the `ls-files -z --cached --others --exclude-standard` listing, the
`follow_symlinks=False` copy, and the scratch `git init`, `add -A` and commit as
they are. What the extra-spec test asserts and prints must not change.

Add `test_a_staged_file_deleted_from_the_tree_is_left_out_of_the_copy` for
US1-S6. In `tmp_path`, `git init` a small repository, and commit `kept.txt` and
`gone.txt`. Then delete `gone.txt` from disk without staging the deletion, add
an untracked `new.txt` and a symlink `link -> kept.txt`. Call
`_copy_current_source` into an empty directory. Assert that `kept.txt`,
`new.txt` and `link` are there, that `link` is still a symlink, and that
`gone.txt` is not. It needs no copy of this repository.

## US2 design

**The backstop.** Beside `OLD_RESULT_LIMIT`:

```python
#: The interrupted runs' overall deadline. It only stops a hang. The control's
#: entry arms the timeout that interrupts the run. At 120 seconds this raced a
#: 6,000-test prefix on a busy host (276, 2026-12-06). It stays under the
#: 900-second limit _worker puts on the whole subprocess.
INTERRUPTED_BACKSTOP_SECONDS = 600
```

Give `_run_non_success` a keyword `backstop_seconds: float =
INTERRUPTED_BACKSTOP_SECONDS`, and pass `str(backstop_seconds)` where `"120"`
is now. Record it on the run so the check below can name it: add a
`backstop_seconds` field to `CapacityRun` with a default, or return it beside
the run. Change nothing else in the interrupted branch.

**The entry check.** A helper the interrupted paths call before they read the
control:

```python
def _require_control_entered(run: CapacityRun, backstop_seconds: float) -> dict:
    entered = run.record_dir.parent / "interrupted-entered"
    assert entered.is_file(), (
        f"the control never entered before the {backstop_seconds:g} second backstop "
        "ended the run; the prefix outlasted it")
    return json.loads(entered.read_bytes())
```

Call it in `test_large_failed_and_interrupted_results_stay_fail_closed` right
before line 537 reads the control's outcome, and at the top of
`_assert_interrupted_entry`, which may use the dictionary it returns.

**The new test**, `test_a_backstop_that_ends_the_run_before_the_control_says_so`,
covers US2-S2. Run `_run_non_success` with
`suite=_interrupted_suite(count=3, slow_prefix_seconds=3)`, `interrupted=True`
and `backstop_seconds=1`. Assert the process returned 124, and that
`_require_control_entered` raises `AssertionError` matching `never entered
before the 1 second backstop`. It takes a few seconds.

For US2-S1, assert in the large-results test that the interrupted run's
`interrupted-entered` file exists, through `_require_control_entered`. That is
what proves the armed timeout, not the backstop, ended the run.

## US3 design

**In the workflow**, replace line 84 with this, keeping the step's `${VAR}`
braces and its `>&2`:

```bash
          set +e
          METADATA=$(unzip -p "${WHEEL}" '*.dist-info/METADATA')
          METADATA_STATUS=$?
          set -e
          if [ "${METADATA_STATUS}" -ne 0 ]; then
            echo "VALIDATION-FAIL: unable to read wheel METADATA (unzip status ${METADATA_STATUS})" >&2
            exit 1
          fi
          NAME=""
          while IFS= read -r METADATA_LINE || [ -n "${METADATA_LINE}" ]; do
            case "${METADATA_LINE}" in
              "Name: "*) NAME="${METADATA_LINE#Name: }"; break ;;
            esac
          done <<<"${METADATA}"
```

The `if [ "${NAME}" != "ergane-cli" ]` refusal after it stays as it is.

**In the mirror**, replace line 214 with the same block in the mirror's style:
no braces, and `echo` to stdout, as its listing lines do. The message is
`VALIDATION-FAIL: unable to read wheel METADATA (unzip status
$METADATA_STATUS)`.

**The seam.** Give `_run_release_workflow_dry_run` a keyword `metadata_producer:
Path | None = None`. When either producer is given, write the controlled
`unzip` so that it execs the listing producer for `-l` only when one is given,
execs the METADATA producer for `-p` only when one is given, and execs the real
`unzip` otherwise. A call that passes neither must run as it does today.

**The producer.** `_write_long_metadata_producer(tmp_path, *, name_present,
exit_status=0)`, modelled on `_write_long_listing_producer`. It sets
`SIGPIPE` to its default, writes `Metadata-Version: 2.4` and, when
`name_present`, `Name: ergane-cli`, then flushes and sleeps 0.1 seconds. Then
it writes 4,096 lines of `Description: ` plus 100 characters, more than four
pipe capacities, flushes, and writes `metadata-eof` beside itself. With a
non-zero `exit_status`, it writes nothing and exits with that status.

**The tests**, beside the long-listing tests:
- `test_long_metadata_with_an_early_name_reaches_the_no_publish_stop` (US3-S1):
  `metadata-eof` reads `METADATA-EOF`, the return code is 0, `STOP:` is in
  stdout, and `PUBLISH:` is not.
- `test_metadata_without_a_name_is_refused_by_name` (US3-S2): `metadata-eof`
  is there, the return code is non-zero, and `VALIDATION-FAIL: wheel name is`
  is in stdout.
- `test_an_unreadable_metadata_is_refused_with_its_status` (US3-S3): with
  `exit_status=9`, the return code is non-zero and stdout names `unzip status
  9`.
- `test_neither_release_read_pipes_unzip_into_another_command` (US3-S4): for
  the `run` text of the workflow's `Validate wheel and source distribution`
  step, read through `_load_release_workflow()`, and for
  `_RELEASE_DRY_RUN_SCRIPT`, assert that no line holds both `unzip -p` and `|`,
  and that each holds `METADATA=$(unzip -p`.

The Operator's prototype of exactly this, on 2026-12-06 at base `8d7885a1`,
failed US3-S1 and US3-S2 before the change: the producer never reached its end,
and the nameless read exited with nothing printed. After the change, the two new
tests and the four existing dry-run and listing tests passed.

## Named traps

1. **One slice per story.** US1 writes `tests/test_251_balanced_shards.py`, US2
   writes `tests/test_234_partition_result_capacity.py`, and US3 writes
   `.github/workflows/release.yml` and `tests/test_release_path.py`, each with
   its own evidence and nothing else. Do not touch `scripts/ci_evidence/`,
   `groups.json`, `hosted-timings.json`, any other file under `.github/`,
   `docs/ci/`, `tests/test_220_partition_execution.py` or any other test
   module. A refreshed timing file written by a builder is invented evidence.
2. **No new test module.** Each story's tests go in its own existing module.
   The `tests/test_277_added_since_refresh_<n>.py` files exist only inside the
   scratch copy under `tmp_path`. Never create them in the worktree.
3. **The 95% stays as the flag's threshold.** Do not lower it, and do not make
   the comparison inclusive the other way. Exactly 95% does not flag (US1-S3).
4. **Keep the growth allowance.** `assert after_max <= before_max + allowance`
   in the extra-spec test is what protects CI wall time. Do not weaken it, and
   do not assert a new balance bound for the added modules: the hosted packer
   gives no such bound for whole unknown groups.
5. **The extra-spec test runs this module inside its scratch copies**, with
   `-k 'not extra_spec'`. Name the new scratch tests so that they stay fast
   there, or add them to that `-k` exclusion. That subprocess must still exit 0.
6. **Recursion.** A scratch copy carries this module. Never call a scratch-copy
   test from inside a scratch copy.
7. **You are not given the factory's CLI (D-081).** Do not run `ergane`.
8. **US2 keeps the suite's size and the armed timeout.** The 6,000 generated
   tests are what put the result over 1 MiB, and the 5 second armed timeout is
   what interrupts the run. Do not shrink the one or lengthen the other to buy
   speed. Only the 120 second deadline changes.
9. **US2's backstop stays under 900 seconds.** `_worker` kills the whole
   subprocess at 900, and that would surface as `TimeoutExpired`, the failure
   US2-S2 exists to replace.
10. **US3 removes the pipe; it does not mask it.** No `|| true`, no `set +o
    pipefail`, no retry, and no skip or expected failure. The read must have no
    early-exiting reader at all, as the listing read has none.
11. **US3 changes one block of `release.yml`.** Triggers, jobs, permissions, the
    required-check gate, the listing check, the source distribution check and the
    publish step stay byte for byte. `tests/test_219_test_lanes.py` checks some of
    them.
12. **The judge sees only the diff (D-037).** Paste the development command's
   passing run, including the `HostedCoverageWarning` line from the
   added-modules test, into the evidence.

## Open questions for Bryan

1. **Where the flag is seen.** After this lands, stale hints show only as a
   pytest warning in gate and CI output. Bryan's interim habit is to refresh
   after landing batches. Should the Operator's session brief print hosted
   timing coverage, so a refresh is prompted by a number instead of a failure?
   Out of scope here either way.

## Refinement Record

```yaml
version: 1
reviewed_revision: f60b75a91757deafcc9b51c91e8471422f1fdca3
stories:
  US1:
    tests:
    - path: tests/test_251_balanced_shards.py
      status: existing
      disposition: replace
      assertion: The hard 95% hosted coverage assertion in _committed_plans becomes HostedCoverageWarning plus a hard check that a hosted observation is declared; new tests prove the flag's wording and boundary, that a scratch tree under 95% still plans every test once with each added module at the unknown-group estimate, that a tree with no hosted observation still fails, and that the scratch copy leaves out a staged file deleted from the tree while keeping untracked files and symlinks; every other assertion in the module is unchanged.
      decision: spec.md FR-001 to FR-007; docs/decisions.md D-091
    - path: tests/test_237_timing_history.py
      status: existing
      disposition: preserve
      assertion: Timing history ingestion, packing and estimates are unchanged.
      decision: spec.md FR-005
    - path: tests/test_220_partition_inventory.py
      status: existing
      disposition: preserve
      assertion: Partition inventory, exact assignment and plan validation are unchanged.
      decision: spec.md FR-005
    - path: tests/test_253_local_gate_width.py
      status: existing
      disposition: preserve
      assertion: The local gate's width and hosted weighting are unchanged.
      decision: spec.md FR-005
    preserved_behavior:
    - Every collected test is still assigned exactly once, and every committed plan still validates.
    - The 780 s budget stays a flag, and the extra spec's growth allowance still asserts.
    - A tree with no declared hosted observation still fails.
    checks:
      development:
      - uv run pytest -q tests/test_251_balanced_shards.py tests/test_237_timing_history.py tests/test_220_partition_inventory.py tests/test_253_local_gate_width.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; no deploy is needed, since the change is test-only and takes effect at each node''s base once it lands.'
    writes:
    - tests/test_251_balanced_shards.py
    - specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_234_partition_result_capacity.py
      status: existing
      disposition: replace
      assertion: The interrupted runs' 120 second overall deadline becomes a 600 second backstop, so only the control's armed timeout interrupts them; the large-results test and the entry assertion first require that the control entered, and a new test proves a run the backstop ends fails naming the backstop instead of raising KeyError; the generated suite's size, the 1 MiB checks, the armed 5 second timeout and every fail-closed assertion are unchanged.
      decision: spec.md FR-008 to FR-010
    - path: tests/test_220_partition_execution.py
      status: existing
      disposition: preserve
      assertion: The partition worker helpers and their 900 second subprocess limit are unchanged.
      decision: spec.md FR-010
    preserved_behavior:
    - Failed and interrupted results over 1 MiB stay fail-closed, unsealed, digested, and refused by the aggregate.
    - The interrupted result keeps the control's durable setup outcome.
    - The slow-prefix test passes as before.
    checks:
      development:
      - uv run pytest -q tests/test_234_partition_result_capacity.py tests/test_220_partition_execution.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; no deploy is needed, since the change is test-only and takes effect at each node''s base once it lands.'
    writes:
    - tests/test_234_partition_result_capacity.py
    - specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_release_path.py
      status: existing
      disposition: replace
      assertion: The dry-run mirror reads METADATA whole, checks the unzip status and scans for the first Name line; a controlled unzip -p proves a long METADATA with an early name runs to its end and reaches the no-publish STOP, a nameless one reaches the wrong-name refusal, and a failed read names its status; a text check proves neither the workflow step nor the mirror pipes unzip -p into another command; every existing release test passes unchanged.
      decision: spec.md FR-011 to FR-014
    - path: tests/test_219_test_lanes.py
      status: existing
      disposition: preserve
      assertion: The release workflow's triggers, jobs and required-check gate are unchanged.
      decision: spec.md FR-014
    - path: tests/test_release_rehearsal.py
      status: existing
      disposition: preserve
      assertion: The test-release rehearsal workflow is unchanged.
      decision: spec.md FR-014
    preserved_behavior:
    - The release workflow's triggers, jobs, permissions, gate, listing check, source distribution check and publish step are unchanged.
    - A dry run with no controlled producer runs the real unzip and stops without publishing, as before.
    checks:
      development:
      - uv run pytest -q tests/test_release_path.py tests/test_219_test_lanes.py::test_complete_regression_workflow_is_read_only_and_release_is_gated tests/test_release_rehearsal.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the workflow change takes effect at the next tag push after it lands on main, which is a promotion on Bryan''s word.'
    writes:
    - .github/workflows/release.yml
    - tests/test_release_path.py
    - specs/277-a-gate-test-fails-only-on-what-it-checks/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
