# US2 evidence: the forge reports a landed change's runs

Output pasted from the runs, not described. `ergane` was not run at any point
(D-081); the size figures below are raw `git diff` estimates, never the
factory's measurement.

## 1. The control, failing on the unchanged base (T008)

`tests/test_274_us2_the_forge_reports_a_landed_change.py` was written first and
run at base `e090819`, before any production file was edited:

```
$ uv run pytest -q tests/test_274_us2_the_forge_reports_a_landed_change.py
ImportError while importing test module '.../tests/test_274_us2_the_forge_reports_a_landed_change.py'.
tests/test_274_us2_the_forge_reports_a_landed_change.py:23: in <module>
    from tests.test_forge_seam import (
E   ImportError: cannot import name 'EVIDENCE_OPERATIONS' from 'tests.test_forge_seam'
ERROR tests/test_274_us2_the_forge_reports_a_landed_change.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.08s ===============================
```

The same base, asked directly for each name the story adds:

```
AttributeError: module 'factory.mergequeue.forge' has no attribute 'LandedChange'
AttributeError: type object 'GithubForge' has no attribute 'landed_change_runs'
AttributeError: type object 'GhClient' has no attribute 'commit_change_list'
AttributeError: type object 'FakeForge' has no attribute 'download_run_artifact'
```

## 2. The development command, passing (T013)

The command from `plan.md`, run unedited against the finished change:

```
$ uv run pytest -q tests/test_274_us2_the_forge_reports_a_landed_change.py tests/test_forge_seam.py tests/test_gh_argv_contract.py tests/test_forge_sweep.py tests/test_forge_landing.py tests/test_gh_client.py tests/test_merge_activities.py tests/test_256_us1_landing_rides_out_a_forge_outage.py tests/test_mergequeue_sweep.py
======================== 395 passed, 1 skipped in 6.93s ========================
```

Per module, from the same run:

| Module | Result | Covers |
| --- | --- | --- |
| `test_274_us2_the_forge_reports_a_landed_change.py` | 12 passed | US2-S1 to US2-S7 (new) |
| `test_forge_seam.py` | 13 passed | the seam's operations, native-word sweep, conformance |
| `test_gh_argv_contract.py` | 40 passed, 1 skipped | argv against real `gh` 2.100.0 |
| `test_forge_sweep.py` | 212 passed | GitHub spellings stay in the forge's modules |
| `test_forge_landing.py` | 7 passed | landing reaches GitHub only through the seam |
| `test_gh_client.py` | 16 passed | existing `GhClient` commands unchanged |
| `test_merge_activities.py` | 33 passed | merge activities unchanged |
| `test_256_us1_landing_rides_out_a_forge_outage.py` | 17 passed | forge outages still ridden out |
| `test_mergequeue_sweep.py` | 45 passed | merge-surface guards |

The one skip is that module's own guard for a host *without* `gh`
(`test_check_skips_by_real_guard_when_gh_is_absent`); it skipped at base too.
Of the eight existing modules, six are byte-identical to base. The other two
are the ones the plan names, `test_forge_seam.py` and
`tests/test_gh_argv_contract.py`.

Beyond the plan's list, every test module that imports the changed files and
`tests/test_final_sweep.py` were also run: `1817 passed, 8 skipped`.

## 3. One edit outside the plan's write list

`tests/test_forge_sweep.py` is edited, and the plan lists it as `preserve`.

`test_nothing_the_seam_declares_spells_a_reserved_word` pins how many names the
seam declares. It was 28. FR-007 requires two operations and three records on
the seam, so no implementation could pass it unedited:

```
FAILED tests/test_forge_sweep.py::test_nothing_the_seam_declares_spells_a_reserved_word
E       assert 30 == 28
```

The edit is the one that test's own comment records for 069-US3 (25 to 28):
the literal is now 46, and the three new records join the list it sweeps for
reserved words. No assertion was removed. This should be checked by the
operator, since it was not an approved write.

## 4. Mutations the new module kills

Each was applied alone to the finished source, run, then reverted. Every one
turned `tests/test_274_us2_the_forge_reports_a_landed_change.py` red.

| Mutation | Result |
| --- | --- |
| keep the oldest run per workflow | 1 failed |
| ignore the run's event | 1 failed |
| count a change that is not merged | 2 failed |
| never refuse an ambiguous commit | 4 failed |
| landing side reads the change head | 1 failed |
| jobs not read | 1 failed |
| artifact expiry not read | 1 failed |
| artifact size not read | 1 failed |
| run attempt not read | 1 failed |
| a null conclusion spelled `None` | 1 failed |
| `gh` failures and unreadable entries escape untranslated | 1 error |
| download failure escapes the forge | 1 failed |
| download hands `gh` another folder | 1 failed |
| artifact fetched through `api` instead of `run download` | 2 failed |
| runs read without the head filter | 2 failed |
| jobs and artifacts share an endpoint | 2 failed |
| a record field loses its default | 1 failed |
| a record stops being frozen | 1 failed |
| the fake forge writes a path outside the folder | 1 failed |
| the fake forge answers an unknown revision with an empty change | 2 failed |
| the fake forge writes no scripted files | 1 failed |

## 5. Limits of this evidence

- **No live GitHub read.** Every `GithubForge` scenario runs over a recorded
  `FakeGh`. The payload field names (`merge_commit_sha`, `head.sha`, `name`,
  `run_attempt`, `size_in_bytes`, `expired`) are scripted by this story's own
  tests, so a field GitHub spells differently would not fail here. The argv
  were checked against the real `gh` binary, which accepts all five up to its
  authentication wall (exit 4) and writes nothing.
- **A change is matched by `state == "MERGED"` and an equal
  `merge_commit_sha`.** The plan says "the merged changes whose merge commit is
  the landed revision". Requiring both is the stricter reading.
- **Download containment is `gh`'s.** `gh run download` writes the files, so
  the GitHub forge can only pass the destination. "Nothing outside it" is
  asserted for `FakeForge`, and for `GithubForge` only as the directory handed
  to `gh`.
- **Size.** `git diff e090819 | wc -c` is about 21 KB including the new test
  module, before this file.
