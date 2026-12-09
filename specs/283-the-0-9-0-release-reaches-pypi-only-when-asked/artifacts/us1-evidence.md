# US1 development evidence

Base: `52ba2a26904c440afd93f5d815e89ee73b23e195`. Only the four test files
were edited before this first run; the implementation was still 0.8.0.

## Test-first run

```text
$ uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
=========================== short test summary info ============================
FAILED tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills
FAILED tests/test_release_identity.py::test_project_declares_the_release_exactly
FAILED tests/test_release_identity.py::test_current_version_surfaces_read_installed_metadata
FAILED tests/test_release_notes.py::test_release_note_index_lists_the_070_notes_before_060_history
FAILED tests/test_release_notes.py::test_release_notes_are_byte_identical_to_the_approved_artifact
FAILED tests/test_release_notes.py::test_notes_summarize_the_verified_delta_and_upgrade_path
FAILED tests/test_release_notes.py::test_release_metadata_points_at_the_note_index
FAILED tests/test_release_notes.py::test_changed_links_and_documented_commands_resolve
FAILED tests/test_release_notes.py::test_support_boundary_is_explicit_and_deferral_is_named
FAILED tests/test_release_notes.py::test_public_bytes_have_no_private_or_unsupported_release_claims
FAILED tests/test_release_notes.py::test_current_onboarding_examples_and_commands_are_reconciled
FAILED tests/test_release_path.py::test_github_release_job_is_post_package_and_uses_canonical_notes
FAILED tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on
FAILED tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off
=================== 14 failed, 90 passed in 75.20s (0:01:15) ===================
```

Assertion excerpts copied from that run (repeated traceback frames and long
rendered file contents omitted; the full log stays in ignored `.cache/us1-red.log`):

```text
________ test_portable_artifacts_carry_one_release_identity_and_skills _________
>       assert wheel.name == f"ergane_cli-{RELEASE_VERSION}-py3-none-any.whl"
E       AssertionError: assert 'ergane_cli-0...-none-any.whl' == 'ergane_cli-0...-none-any.whl'
E
E         - ergane_cli-0.9.0-py3-none-any.whl
E         ?              ^
E         + ergane_cli-0.8.0-py3-none-any.whl
E         ?              ^
tests/test_release_identity.py:87: AssertionError

__________________ test_project_declares_the_release_exactly ___________________
>       assert _declared_version() == RELEASE_VERSION
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_identity.py:170: AssertionError

____________ test_current_version_surfaces_read_installed_metadata _____________
>       assert installed == RELEASE_VERSION
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_identity.py:187: AssertionError

________ test_release_note_index_lists_the_070_notes_before_060_history ________
>       assert "## v0.9.0" in index
E       AssertionError: assert '## v0.9.0' in '# Release notes\n\nCanonical release notes for tagged `ergane-cli` releases are indexed here.\n\n## v0.8.0\n\n- [0.8.0](0.8.0.md)\n\n## v0.7.0\n\n- [0.7.0](0.7.0.md)\n\n## v0.6.0\n\n- [0.6.0](0.6.0.md)\n'
tests/test_release_notes.py:24: AssertionError

________ test_release_notes_are_byte_identical_to_the_approved_artifact ________
>       assert RELEASE_NOTES.read_bytes() == APPROVED_NOTES.read_bytes()
tests/test_release_notes.py:39:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

___________ test_notes_summarize_the_verified_delta_and_upgrade_path ___________
>       notes = RELEASE_NOTES.read_text(encoding="utf-8")
tests/test_release_notes.py:43:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

________________ test_release_metadata_points_at_the_note_index ________________
>       assert metadata["project"]["version"] == "0.9.0"
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_notes.py:73: AssertionError

______________ test_changed_links_and_documented_commands_resolve ______________
>           source = source_path.read_text(encoding="utf-8")
tests/test_release_notes.py:82:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

___________ test_support_boundary_is_explicit_and_deferral_is_named ____________
>       notes = RELEASE_NOTES.read_text(encoding="utf-8")
tests/test_release_notes.py:103:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

_______ test_public_bytes_have_no_private_or_unsupported_release_claims ________
>       public_bytes = "\n".join(
tests/test_release_notes.py:122:
tests/test_release_notes.py:123: in <genexpr>
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

_________ test_current_onboarding_examples_and_commands_are_reconciled _________
>       assert "[docs/releases/0.9.0.md](docs/releases/0.9.0.md)" in readme
tests/test_release_notes.py:151: AssertionError

_______ test_github_release_job_is_post_package_and_uses_canonical_notes _______
>       assert "--notes-file docs/releases/0.9.0.md" in _job_text("publish-github-release")
tests/test_release_path.py:729: AssertionError

_____ test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on _____
>       assert publish_step["if"] == (
E       assert "github.event...refs/tags/v')" == "github.event...YPI == 'true'"
E
E         - github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v') && vars.PUBLISH_TO_PYPI == 'true'
E         ?                                                                     ----------------------------------
E         + github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')
tests/test_release_path.py:767: AssertionError

____ test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off ____
>       assert any(
E       assert False
E        +  where False = any(<generator object test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off.<locals>.<genexpr> at 0x7d29110b1700>)
tests/test_release_path.py:788: AssertionError
```

## Lock refresh

```text
$ uv lock
Resolved 21 packages in 165ms
Updated ergane-cli v0.8.0 -> v0.9.0
$ git diff 52ba2a26904c440afd93f5d815e89ee73b23e195 -- uv.lock
diff --git a/uv.lock b/uv.lock
index eba18b6..c753c1f 100644
--- a/uv.lock
+++ b/uv.lock
@@ -39,7 +39,7 @@ wheels = [

 [[package]]
 name = "ergane-cli"
-version = "0.8.0"
+version = "0.9.0"
 source = { editable = "." }
 dependencies = [
     { name = "httpx" },
```

## Development runner correction

An initial implementation run set `PYTEST_ADDOPTS=--basetemp=...` to retain
the identity artifacts. That option reached nested pytest sessions and
caused their configuration to refuse. No source changed for the rerun.
The failed run is retained in ignored `.cache/us1-temp-setting.log`.

```text
E         python -m pytest: error: argument --basetemp: basetemp must not be empty, the current working directory or any parent directory of it
======================== 37 failed, 67 passed in 28.96s ========================
```

## Passing development run

`TMPDIR` pointed at the ignored worktree directory `.cache/us1-final-tmp`
to retain this run's artifacts; no pytest options were injected.

```text
$ TMPDIR="$PWD/.cache/us1-final-tmp" uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 104 items

tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills PASSED [  0%]
tests/test_release_identity.py::test_wheel_builds_without_docker_context_exclusions PASSED [  1%]
tests/test_release_identity.py::test_project_declares_the_release_exactly PASSED [  2%]
tests/test_release_identity.py::test_current_version_surfaces_read_installed_metadata PASSED [  3%]
tests/test_release_identity.py::test_retained_version_literals_are_named_semantic_fixtures PASSED [  4%]
tests/test_release_identity.py::test_release_skill_inventory_ignores_generated_bytecode PASSED [  5%]
tests/test_release_notes.py::test_release_note_index_lists_the_070_notes_before_060_history PASSED [  6%]
tests/test_release_notes.py::test_release_notes_are_byte_identical_to_the_approved_artifact PASSED [  7%]
tests/test_release_notes.py::test_notes_summarize_the_verified_delta_and_upgrade_path PASSED [  8%]
tests/test_release_notes.py::test_release_metadata_points_at_the_note_index PASSED [  9%]
tests/test_release_notes.py::test_changed_links_and_documented_commands_resolve PASSED [ 10%]
tests/test_release_notes.py::test_support_boundary_is_explicit_and_deferral_is_named PASSED [ 11%]
tests/test_release_notes.py::test_public_bytes_have_no_private_or_unsupported_release_claims PASSED [ 12%]
tests/test_release_notes.py::test_current_onboarding_examples_and_commands_are_reconciled PASSED [ 13%]
tests/test_release_path.py::test_wheel_metadata_carries_description_readme_license_and_urls PASSED [ 14%]
tests/test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop PASSED [ 15%]
tests/test_release_path.py::test_long_listing_without_member_fails_with_named_missing_member PASSED [ 16%]
tests/test_release_path.py::test_long_metadata_with_an_early_name_reaches_the_no_publish_stop PASSED [ 17%]
tests/test_release_path.py::test_metadata_without_a_name_is_refused_by_name PASSED [ 18%]
tests/test_release_path.py::test_an_unreadable_metadata_is_refused_with_its_status PASSED [ 19%]
tests/test_release_path.py::test_neither_release_read_pipes_unzip_into_another_command PASSED [ 20%]
tests/test_release_path.py::test_release_path_builds_validates_and_stops_without_pypi_credentials PASSED [ 21%]
tests/test_release_path.py::test_mismatched_version_tag_is_refused_before_upload PASSED [ 22%]
tests/test_release_path.py::test_release_graph_orders_tag_validation_build_validation_and_pypi PASSED [ 23%]
tests/test_release_path.py::test_matching_tag_rehearsal_denies_external_children_and_does_not_publish PASSED [ 24%]
tests/test_release_path.py::test_mismatching_tag_rehearsal_denies_external_children_and_does_not_build PASSED [ 25%]
tests/test_release_path.py::test_non_tag_and_ordinary_ci_events_are_unreachable_before_publishing PASSED [ 25%]
tests/test_release_path.py::test_no_workflow_can_publish_on_branch_pr_or_merge_group PASSED [ 26%]
tests/test_release_path.py::test_github_release_job_is_post_package_and_uses_canonical_notes PASSED [ 27%]
tests/test_release_path.py::test_release_graph_denylist_has_no_container_release_paths PASSED [ 28%]
tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on PASSED [ 29%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off PASSED [ 30%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on PASSED [ 31%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[absent] PASSED [ 32%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[current-filesystem] PASSED [ 33%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[stale] PASSED [ 34%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[modified] PASSED [ 35%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[collided] PASSED [ 36%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[broken-alias] PASSED [ 37%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[unavailable-version] PASSED [ 38%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[unsupported-manifest] PASSED [ 39%]
tests/test_087_us3_skills_status.py::test_checkout_without_package_metadata_or_manifest_is_explicitly_unavailable PASSED [ 40%]
tests/test_087_us3_skills_status.py::test_newer_incompatible_manifest_is_explicitly_unsupported PASSED [ 41%]
tests/test_087_us3_skills_status.py::test_status_command_is_read_only_without_client_or_network_execution PASSED [ 42%]
tests/test_087_us3_skills_status.py::test_parent_symlink_reports_collided_without_following_escape PASSED [ 43%]
tests/test_087_us3_skills_status.py::test_current_filesystem_presentation_does_not_claim_client_loading PASSED [ 44%]
tests/test_219_test_lanes.py::test_policy_names_only_measured_post_us3_families PASSED [ 45%]
tests/test_219_test_lanes.py::test_inventory_partitions_exact_nodes_and_execution_envelopes PASSED [ 46%]
tests/test_219_test_lanes.py::test_old_gh_expectation_is_bound_to_the_existing_poller PASSED [ 47%]
tests/test_219_test_lanes.py::test_demo_credential_skips_bind_only_to_the_existing_demo_node PASSED [ 48%]
tests/test_219_test_lanes.py::test_demo_credential_skips_pass_outcome_validation_with_complete_phases[UPSTREAM_MODEL_API_KEY is not set; cannot run live integration] PASSED [ 49%]
tests/test_219_test_lanes.py::test_demo_credential_skips_pass_outcome_validation_with_complete_phases[GH_TOKEN is not set; cannot run live integration] PASSED [ 50%]
tests/test_219_test_lanes.py::test_demo_credential_policy_rejects_unexpected_or_incomplete_skips[unrelated-reason] PASSED [ 50%]
tests/test_219_test_lanes.py::test_demo_credential_policy_rejects_unexpected_or_incomplete_skips[foreign-live-node] PASSED [ 51%]
tests/test_219_test_lanes.py::test_demo_credential_policy_rejects_unexpected_or_incomplete_skips[incomplete-phases] PASSED [ 52%]
tests/test_219_test_lanes.py::test_unclassified_tests_default_to_routine_and_blanket_markers_refuse PASSED [ 53%]
tests/test_219_test_lanes.py::test_member_family_is_dynamic_and_every_cheap_219_control_is_routine PASSED [ 54%]
tests/test_219_test_lanes.py::test_selector_binds_git_event_policy_and_fails_closed[factory/roadmap/models.py-True-False-False] PASSED [ 55%]
tests/test_219_test_lanes.py::test_selector_binds_git_event_policy_and_fails_closed[container/Dockerfile-False-True-False] PASSED [ 56%]
tests/test_219_test_lanes.py::test_selector_binds_git_event_policy_and_fails_closed[unclassified/new.file-True-True-True] PASSED [ 57%]
tests/test_219_test_lanes.py::test_selector_uses_all_extended_when_identity_is_ambiguous[event] PASSED [ 58%]
tests/test_219_test_lanes.py::test_selector_uses_all_extended_when_identity_is_ambiguous[dirty] PASSED [ 59%]
tests/test_219_test_lanes.py::test_selector_uses_all_extended_when_identity_is_ambiguous[untracked] PASSED [ 60%]
tests/test_219_test_lanes.py::test_selector_uses_all_extended_when_identity_is_ambiguous[missing-event] PASSED [ 61%]
tests/test_219_test_lanes.py::test_selector_uses_all_extended_when_identity_is_ambiguous[malformed-event] PASSED [ 62%]
tests/test_219_test_lanes.py::test_collection_cannot_change_the_candidate PASSED [ 63%]
tests/test_219_test_lanes.py::test_a_skip_requires_its_current_declared_expectation[unexpected-live-reason] PASSED [ 64%]
tests/test_219_test_lanes.py::test_a_skip_requires_its_current_declared_expectation[inactive-skip-condition] PASSED [ 65%]
tests/test_219_test_lanes.py::test_real_pytest_recorder_writes_exact_phases_junit_and_terminal PASSED [ 66%]
tests/test_219_test_lanes.py::test_complete_verifier_refuses_consistently_sealed_subsets[one-routine] PASSED [ 67%]
tests/test_219_test_lanes.py::test_complete_verifier_refuses_consistently_sealed_subsets[all-families-minus-one-routine] PASSED [ 68%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[none] PASSED [ 69%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[missing] PASSED [ 70%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[duplicate] PASSED [ 71%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[foreign] PASSED [ 72%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[failed] PASSED [ 73%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[skip] PASSED [ 74%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[stale] PASSED [ 75%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[attempt] PASSED [ 75%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[dirty] PASSED [ 76%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[staged] PASSED [ 77%]
tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[untracked] PASSED [ 78%]
tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[setup-setup] PASSED [ 79%]
tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[setup-call] PASSED [ 80%]
tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[teardown-setup] PASSED [ 81%]
tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[teardown-call] PASSED [ 82%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[missing-duration] PASSED [ 83%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[string-duration] PASSED [ 84%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[negative-duration] PASSED [ 85%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[boolean-duration] PASSED [ 86%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[nan-duration] PASSED [ 87%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[phase-object] PASSED [ 88%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[candidate-object] PASSED [ 89%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[inventory-node-object] PASSED [ 90%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[empty-run-id] PASSED [ 91%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[zero-run-attempt] PASSED [ 92%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[boolean-run-attempt] PASSED [ 93%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[boolean-exit] PASSED [ 94%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[boolean-terminal-exit] PASSED [ 95%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[policy-object] PASSED [ 96%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[missing-results] PASSED [ 97%]
tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[malformed-results] PASSED [ 98%]
tests/test_219_test_lanes.py::test_complete_regression_workflow_is_read_only_and_release_is_gated PASSED [ 99%]
tests/test_219_test_lanes.py::test_us3_execution_sources_and_public_signatures_are_untouched PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
12.34s setup    tests/test_219_test_lanes.py::test_inventory_partitions_exact_nodes_and_execution_envelopes
2.20s call     tests/test_219_test_lanes.py::test_collection_cannot_change_the_candidate
2.19s call     tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[setup-call]
2.18s call     tests/test_219_test_lanes.py::test_a_skip_requires_its_current_declared_expectation[inactive-skip-condition]
2.18s call     tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[teardown-call]
2.18s call     tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[teardown-setup]
2.17s call     tests/test_219_test_lanes.py::test_expected_skip_still_requires_complete_phase_evidence[setup-setup]
2.17s call     tests/test_219_test_lanes.py::test_a_skip_requires_its_current_declared_expectation[unexpected-live-reason]
1.51s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[missing]
1.49s call     tests/test_219_test_lanes.py::test_malformed_complete_evidence_produces_hold[boolean-terminal-exit]
1.49s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[skip]
1.49s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[duplicate]
1.49s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[none]
1.49s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[foreign]
1.49s call     tests/test_219_test_lanes.py::test_complete_verifier_refuses_consistently_sealed_subsets[all-families-minus-one-routine]
1.49s call     tests/test_219_test_lanes.py::test_closed_packet_verifier_reconciles_every_identity[failed]
1.16s call     tests/test_release_path.py::test_long_listing_with_present_member_reaches_the_no_publish_stop
1.09s call     tests/test_release_path.py::test_long_metadata_with_an_early_name_reaches_the_no_publish_stop
1.01s call     tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off
1.00s call     tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on
======================== 104 passed in 70.36s (0:01:10) ========================
```

## Approved notes and artifact identity

```text
$ cmp docs/releases/0.9.0.md specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/release-notes-0.9.0.md
exit status: 0 (identical)
```

Metadata read directly from the two artifacts left by the passing identity
test above, under its own `candidate/dist` directory:

```text
Artifacts retained from test_portable_artifacts_carry_one_release_identity_and_skills:
ergane_cli-0.9.0-py3-none-any.whl
Name: ergane-cli
Version: 0.9.0
ergane_cli-0.9.0.tar.gz
Name: ergane-cli
Version: 0.9.0
```

The existing in-process banner and installed-version assertions passed in
that run. The 0.8.0, 0.7.0 and 0.6.0 notes and the approved artifact have
no diff from the assignment base. All existing test names are retained;
only the three planned tests were added.

No `ergane` command, tag, publish, repository-variable change or promotion
was performed. The factory owns its native output check, declared gates
and independent verification. The clean installed-wheel CLI release check
remains with the Operator after landing.

## Attempt 2: release recheck and required-gate blocker

The preserved test-first and implementation commits were already present on
this attempt. No release source or test changes were needed. The development
command was rerun unchanged, with artifacts retained under this run's ignored
`.cache/us1-retry-tmp`. Excerpts copied from `.cache/us1-retry-development.log`:

```text
$ TMPDIR="$PWD/.cache/us1-retry-tmp" uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills PASSED [  0%]
tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on PASSED [ 29%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off PASSED [ 30%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on PASSED [ 31%]
======================== 104 passed in 72.18s (0:01:12) ========================
```

The artifacts produced by that run's identity test were read directly:

```text
ergane_cli-0.9.0-py3-none-any.whl
Name: ergane-cli
Version: 0.9.0
ergane_cli-0.9.0.tar.gz
Name: ergane-cli
Version: 0.9.0
```

```text
$ cmp docs/releases/0.9.0.md specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/release-notes-0.9.0.md
exit status: 0
```

An AST comparison against the assignment base found no removed test names and
only the three planned additions. A parsed workflow comparison confirmed that
only the PyPI step condition and canonical notes path changed in executable
workflow data. Historical release notes and the approved artifact have no diff.

The prior independent gate's failure is outside the release slice. Its retained
worker log contains:

```text
    def test_the_launcher_is_an_executable_posix_shell_script():
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
1 failed, 2221 passed, 3 skipped, 10 warnings in 548.26s (0:09:08)
```

The same one-test check reproduced the failure in this worktree (exit 1).
The exact-mode assertion expects 0755; the filesystem supplies 0775 while Git
records the existing executable bit correctly at the assignment base:

```text
$ stat -c '%a %n' operator/wake-current.sh .cache/parallel-e8e18edc3d5447c3ba799d5a9c365f6a/worker-5/checkout/operator/wake-current.sh
775 operator/wake-current.sh
775 .cache/parallel-e8e18edc3d5447c3ba799d5a9c365f6a/worker-5/checkout/operator/wake-current.sh
$ git ls-tree 52ba2a26904c440afd93f5d815e89ee73b23e195 operator/wake-current.sh
100755 blob 03c685ad3fac12b100bdc0f8a28d95e4952a479f	operator/wake-current.sh
```

Neither `operator/wake-current.sh` nor that test is an authorized write. No
permission, test or gate was changed to hide the failure. The blocking scope
question was sent through `ATTEMPT_ARCHIVE/question` with a three-minute window
ending 2026-12-09 03:52:41 UTC. The proposed resolution is operator-owned checkout
permission repair; a source/test fix would require separate refinement.

No complete gate, factory CLI, release command, tag, publish, variable change or
promotion was run. The factory's output measurement and independent gates remain
required.

At 2026-12-09 03:52:49 UTC the bounded ferry window had elapsed without an
answer. The final handoff uses the required `OPERATOR QUESTION` marker for
this out-of-scope gate blocker.


## Attempt 3: current release checks and recurring external blocker

The inherited test-first and implementation commits required no source changes.
The scoped development command completed with exit 0. Copied from
`.cache/us1-attempt3-development.log`:

```text
$ TMPDIR="$PWD/.cache/us1-attempt3-tmp" uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills PASSED [  0%]
tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on PASSED [ 29%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off PASSED [ 30%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on PASSED [ 31%]
======================== 104 passed in 71.86s (0:01:11) ========================
```

A focused identity run with explicit `--basetemp` retained its artifacts for
metadata inspection (the first command began before its TMPDIR existed):

```text
$ uv run pytest -q tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills --basetemp=.cache/us1-attempt3-identity
tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills PASSED [100%]
============================== 1 passed in 0.79s ===============================
ergane_cli-0.9.0-py3-none-any.whl
Name: ergane-cli
Version: 0.9.0
ergane_cli-0.9.0.tar.gz
Name: ergane-cli
Version: 0.9.0
$ cmp docs/releases/0.9.0.md specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/release-notes-0.9.0.md
exit status: 0
```

The same unrelated permission failure reproduced in the focused check:

```text
$ uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
>       assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
E       AssertionError: assert 509 == 493
FAILED tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
============================== 1 failed in 0.10s ===============================
$ stat -c '%a %n' operator/wake-current.sh
775 operator/wake-current.sh
$ git ls-tree 52ba2a26904c440afd93f5d815e89ee73b23e195 operator/wake-current.sh
100755 blob 03c685ad3fac12b100bdc0f8a28d95e4952a479f	operator/wake-current.sh
```

No existing test names were removed; the only additions are the three planned
tests. Historical release notes and the approved artifact still have no diff.
The launcher, its test and the gate runner remain outside US1's declared writes.
The operator question asks for checkout permission repair or explicit scope
refinement; its three-minute ferry window ends at 2026-12-09 04:10:21 UTC.
No complete gate or factory CLI was run. No release operation was performed.

At 2026-12-09 04:10:34 UTC, the attempt 3 ferry window had expired
without an answer. The final handoff uses `## OPERATOR QUESTION` for the
recurring checkout-permission blocker; no out-of-scope fix was made.


## Operator-directed permission recovery

The Operator directed `chmod 0755 operator/wake-current.sh` in this worktree.
It changes the checkout's permissions without changing Git's executable bit;
no launcher contents, test or gate changed. The earlier permission blocker
is resolved. The requested confirmations produced:

```text
$ chmod 0755 operator/wake-current.sh
$ stat -c %a operator/wake-current.sh
755
$ git status --short operator/
```

Both requested commands exited 0. Excerpts copied from the ignored logs
`.cache/us1-operator-answer-launcher.log` and
`.cache/us1-operator-answer-development.log`:

```text
$ uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script
tests/test_280_us3_the_brief_shows_the_wake.py::test_the_launcher_is_an_executable_posix_shell_script PASSED [100%]
============================== 1 passed in 0.08s ===============================
$ uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on PASSED [ 29%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off PASSED [ 30%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on PASSED [ 31%]
======================== 104 passed in 74.43s (0:01:14) ========================
```

The preserved US1 implementation required no further source changes. Stopping
for the factory's declared gates and independent verification as instructed.


## Current attempt: release validation and deadline-test recheck

The inherited US1 implementation needed no source changes. Repeated historical
change-summary snapshots above were removed; the current snapshot follows.

The latest independent gate's retained worker output names
`tests/test_us4_boundary.py:238` and reports:

```text
E       AssertionError: SIGTERM not delivered; signals=[]
1 failed, 278 passed, 12 skipped in 80.36s (0:01:20)
```

One focused run of that unchanged test exited 0:

```text
$ uv run pytest -q tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors
tests/test_us4_boundary.py::test_hanging_agent_is_killed_at_deadline_with_no_survivors PASSED [100%]
============================== 1 passed in 3.40s ===============================
```

This isolated result does not establish a complete-gate PASS. No deadline,
signal handler, test or gate was changed. The launcher remains mode 0755.

Current development-command output (exit 0), excerpted from the ignored
`.cache/us1-current-development.log`:

```text
$ TMPDIR="$PWD/.cache/us1-current-tmp" uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on PASSED [ 29%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off PASSED [ 30%]
tests/test_release_path.py::test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on PASSED [ 31%]
======================== 104 passed in 93.95s (0:01:33) ========================
```

Metadata read from this run's identity-test artifacts in its `candidate/dist`:

```text
ergane_cli-0.9.0-py3-none-any.whl
Name: ergane-cli
Version: 0.9.0
ergane_cli-0.9.0.tar.gz
Name: ergane-cli
Version: 0.9.0
$ cmp docs/releases/0.9.0.md specs/283-the-0-9-0-release-reaches-pypi-only-when-asked/artifacts/release-notes-0.9.0.md
exit status: 0
```

AST comparison confirms all existing test names remain and exactly the three
planned tests were added. Parsed workflow comparison confirms only the PyPI
step condition and notes path changed in executable data. Historical notes and
the approved artifact remain byte-identical to the assignment base.

No complete gate, factory CLI or release operation was run. The factory owns
output measurement, required gates and independent judgment.

Current change-summary snapshot before appending its output:

```text
$ git diff 52ba2a26904c440afd93f5d815e89ee73b23e195 --stat
 .github/workflows/release.yml                      |  13 +-
 README.md                                          |   9 +-
 docs/cli/README.md                                 |   2 +-
 docs/getting-started.md                            |   2 +-
 docs/onramp.html                                   |   6 +-
 docs/releases/0.9.0.md                             | 102 ++++
 docs/releases/README.md                            |   4 +
 pyproject.toml                                     |   2 +-
 .../artifacts/us1-evidence.md                      | 573 +++++++++++++++++++++
 tests/test_087_us3_skills_status.py                |   4 +-
 tests/test_release_identity.py                     |   6 +-
 tests/test_release_notes.py                        |  75 +--
 tests/test_release_path.py                         |  61 ++-
 uv.lock                                            |   2 +-
 14 files changed, 810 insertions(+), 51 deletions(-)
```
