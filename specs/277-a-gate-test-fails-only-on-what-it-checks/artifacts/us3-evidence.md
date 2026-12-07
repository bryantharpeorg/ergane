# US3 evidence: the release path reads the wheel's name without racing its own pipe

Epic 277, US3 (FR-011 to FR-014). Base `b6db0117e0cf2082227a9a83eb08b39a83df3b9b`.
The factory's output check was not run here (D-081). As an estimate only, with
this file committed, `git diff <base> | wc -c` read about 15.5 KiB against the
98,304-byte ceiling.

## T010: the tests fail on the unchanged base

New in `tests/test_release_path.py`: the `metadata_producer` seam on
`_run_release_workflow_dry_run`, `_write_long_metadata_producer` and four tests.
Run with `.github/workflows/release.yml` and `_RELEASE_DRY_RUN_SCRIPT` untouched:

```text
$ uv run pytest -q --tb=line tests/test_release_path.py -k 'long_metadata or without_a_name or unreadable_metadata or pipes_unzip'
tests/test_release_path.py::test_long_metadata_with_an_early_name_reaches_the_no_publish_stop FAILED [ 25%]
tests/test_release_path.py::test_metadata_without_a_name_is_refused_by_name FAILED [ 50%]
tests/test_release_path.py::test_an_unreadable_metadata_is_refused_with_its_status FAILED [ 75%]
tests/test_release_path.py::test_neither_release_read_pipes_unzip_into_another_command FAILED [100%]
E   FileNotFoundError: [Errno 2] No such file or directory: '.../test_long_metadata_with_an_ear0/metadata-eof'
E   AssertionError: assert 'VALIDATION-FAIL: wheel name is' in ''
E   AssertionError: assert 'unzip status 9' in ''
E   AssertionError: release.yml pipes unzip -p into another command: ['NAME=$(unzip -p "${WHEEL}" \'*.dist-info/METADATA\' | grep -m1 \'^Name:\' | sed \'s/^Name: //\')']
FAILED tests/test_release_path.py::test_long_metadata_with_an_early_name_reaches_the_no_publish_stop
FAILED tests/test_release_path.py::test_metadata_without_a_name_is_refused_by_name
FAILED tests/test_release_path.py::test_an_unreadable_metadata_is_refused_with_its_status
FAILED tests/test_release_path.py::test_neither_release_read_pipes_unzip_into_another_command
======================= 4 failed, 12 deselected in 2.21s =======================
```

What each failure was on the base:

- **US3-S1**: `metadata-eof` was never written. `grep -m1` quit at the name and the
  producer died on SIGPIPE, so the dry run failed although the name was right.
- **US3-S2**: the dry run exited 1 with empty stdout; the wrong-name refusal
  never printed. (`metadata-eof` was written: the nameless read ran to its end.)
- **US3-S3**: the dry run exited 1 with empty stdout; nothing named status 9.
- **US3-S4**: the workflow step piped `unzip -p` into `grep` and `sed`.

## T011, T012: the change

- `.github/workflows/release.yml`: one block in the `Validate wheel and source
  distribution` step is replaced. METADATA is captured whole into `METADATA`,
  the unzip status is checked, then the first `Name:` line is scanned for.
  `git diff` shows a single hunk, at that step; no other line differs.
- `_RELEASE_DRY_RUN_SCRIPT`: the same block in the mirror's style.

No `|| true`, no `pipefail` change, no retry and no expected failure was added.

## T013: the development command passes

```text
$ uv run pytest -q tests/test_release_path.py tests/test_219_test_lanes.py::test_complete_regression_workflow_is_read_only_and_release_is_gated tests/test_release_rehearsal.py
collecting ... collected 30 items
tests/test_release_path.py::test_wheel_metadata_carries_description_readme_license_and_urls PASSED [  3%]
tests/test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop PASSED [  6%]
tests/test_release_path.py::test_long_listing_without_member_fails_with_named_missing_member PASSED [ 10%]
tests/test_release_path.py::test_long_metadata_with_an_early_name_reaches_the_no_publish_stop PASSED [ 13%]
tests/test_release_path.py::test_metadata_without_a_name_is_refused_by_name PASSED [ 16%]
tests/test_release_path.py::test_an_unreadable_metadata_is_refused_with_its_status PASSED [ 20%]
tests/test_release_path.py::test_neither_release_read_pipes_unzip_into_another_command PASSED [ 23%]
tests/test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials PASSED [ 26%]
tests/test_release_path.py::test_mismatched_version_tag_is_refused_before_upload PASSED [ 30%]
tests/test_release_path.py::test_release_graph_orders_tag_validation_build_validation_and_pypi PASSED [ 33%]
tests/test_release_path.py::test_matching_tag_rehearsal_denies_external_children_and_does_not_publish PASSED [ 36%]
tests/test_release_path.py::test_mismatching_tag_rehearsal_denies_external_children_and_does_not_build PASSED [ 40%]
tests/test_release_path.py::test_non_tag_and_ordinary_ci_events_are_unreachable_before_publishing PASSED [ 43%]
tests/test_release_path.py::test_no_workflow_can_publish_on_branch_pr_or_merge_group PASSED [ 46%]
tests/test_release_path.py::test_github_release_job_is_post_package_and_uses_canonical_notes PASSED [ 50%]
tests/test_release_path.py::test_release_graph_denylist_has_no_container_release_paths PASSED [ 53%]
tests/test_219_test_lanes.py::test_complete_regression_workflow_is_read_only_and_release_is_gated PASSED [ 56%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_exists_with_one_multi_arch_buildx_push PASSED [ 60%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_uses_github_token_for_ghcr_login PASSED [ 63%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_permissions_unchanged PASSED [ 66%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_signs_pushed_digest_with_cosign PASSED [ 70%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_inserts_platform_assertion PASSED [ 73%]
tests/test_release_rehearsal.py::test_us1_rehearsal_tag_uses_run_id_with_rehearsal_prefix PASSED [ 76%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_emits_no_semver_tag_and_no_latest PASSED [ 80%]
tests/test_release_rehearsal.py::test_us1_wheel_job_permissions_unchanged PASSED [ 83%]
tests/test_release_rehearsal.py::test_us1_test_release_trigger_is_workflow_dispatch_only PASSED [ 86%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_documents_credential_source PASSED [ 90%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_reads_back_package_linkage PASSED [ 93%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_reads_back_package_visibility PASSED [ 96%]
tests/test_release_rehearsal.py::test_us1_rehearsal_job_uses_no_hardcoded_owner_or_package_name PASSED [100%]
============================== 30 passed in 7.31s ==============================
```

The dry-run tests exercise the mirror, not the workflow file. As a further check,
not a committed test, the workflow step's own `run` text was run under `bash`
with a freshly built wheel and sdist in a scratch directory, once with the real
`unzip` and three times with a controlled one:

```text
[real]        rc=1 eof=n/a  passed the name and listing reads
[early_name]  rc=1 eof=yes  passed the name and listing reads
[nameless]    rc=1 eof=yes VALIDATION-FAIL: wheel Name is , expected ergane-cli
[fail]        rc=1 eof=no   VALIDATION-FAIL: unable to read wheel METADATA (unzip status 9)
```

`eof` is whether the controlled producer reached its end; `n/a` is the real
`unzip`. The first two runs ended at the step's unchanged last line,
`validate-release --dist dist`, with `CANONICAL-ROOT-MISSING: .agents/skills`.
That check reads the repository relative to the working directory, and the
runs were in a scratch directory. It is not part of the changed block, and
`test_release_path_builds_validates_and_stops_without_pypi_credentials` runs it
from the repository root with the real `unzip` and passes.

## Attempt 1's gate

Attempt 1's `test` gate failed outside this story's files:

```text
worker 4:  tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed
worker 7:  tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
```

Neither file is changed here (`git diff --stat <base>` lists the workflow, this
module and this file). Both tests were run again on this worktree: `2 passed
in 129.73s`.

No tag, credential or publish was involved in any run.
