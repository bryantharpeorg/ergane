# US3 payload

source: 2bc3846b14c309b23a45bd6776cf31696a47d03a

Packaging/install and validator fixtures (`uv run pytest -q tests/test_198_us3_refinement_delivery.py`):

============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.1.1, pluggy-1.6.0 -- /home/admin/code/ergane/.factory/worktrees/198-refinement-reconciles-instructions-tests-and-shared-ownership/us3/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/admin/code/ergane/.factory/worktrees/198-refinement-reconciles-instructions-tests-and-shared-ownership/us3
configfile: pyproject.toml
plugins: asyncio-1.4.0, anyio-4.14.2
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 11 items

tests/test_198_us3_refinement_delivery.py::test_packaged_accepted_replacement_passes_real_validator PASSED [  9%]
tests/test_198_us3_refinement_delivery.py::test_packaged_unresolved_intent_blocks_validator PASSED [ 18%]
tests/test_198_us3_refinement_delivery.py::test_packaged_stale_reference_refuses PASSED [ 27%]
tests/test_198_us3_refinement_delivery.py::test_packaged_shared_decision_write_uses_derived_merge_order PASSED [ 36%]
tests/test_198_us3_refinement_delivery.py::test_packaged_integration_ownership_preserves_immutable_log PASSED [ 45%]
tests/test_198_us3_refinement_delivery.py::test_packaged_independent_writers_keep_parallelism PASSED [ 54%]
tests/test_198_us3_refinement_delivery.py::test_declared_workflow_names_complete_evidence_and_boundaries PASSED [ 63%]
tests/test_198_us3_refinement_delivery.py::test_capability_evidence_keeps_declared_available_executed_distinct PASSED [ 72%]
tests/test_198_us3_refinement_delivery.py::test_declared_validation_command_resolves_with_explicit_roots PASSED [ 81%]
tests/test_198_us3_refinement_delivery.py::test_local_templates_reconcile_with_canonical_guidance PASSED [ 90%]
tests/test_198_us3_refinement_delivery.py::test_source_wheels_sdist_rebuild_and_installer_preserve_refine_spec PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
4.66s call     tests/test_198_us3_refinement_delivery.py::test_source_wheels_sdist_rebuild_and_installer_preserve_refine_spec
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_shared_decision_write_uses_derived_merge_order
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_independent_writers_keep_parallelism
0.02s setup    tests/test_198_us3_refinement_delivery.py::test_packaged_accepted_replacement_passes_real_validator
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_integration_ownership_preserves_immutable_log
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_accepted_replacement_passes_real_validator
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_unresolved_intent_blocks_validator
0.02s call     tests/test_198_us3_refinement_delivery.py::test_packaged_stale_reference_refuses
0.02s call     tests/test_198_us3_refinement_delivery.py::test_declared_validation_command_resolves_with_explicit_roots

(11 durations < 0.005s hidden.  Use -vv to show these durations.)
============================== 11 passed in 4.94s ==============================

Existing skill lifecycle and distribution (`uv run pytest -q tests/test_release_skill_payload.py tests/test_087_us2_skills_install.py tests/test_087_us3_skills_status.py tests/test_087_us4_skills_teardown.py tests/test_distribution_install.py`):

============================= test session starts ==============================
platform linux -- Python 3.12.3, pytest-9.1.1, pluggy-1.6.0 -- /home/admin/code/ergane/.factory/worktrees/198-refinement-reconciles-instructions-tests-and-shared-ownership/us3/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/admin/code/ergane/.factory/worktrees/198-refinement-reconciles-instructions-tests-and-shared-ownership/us3
configfile: pyproject.toml
plugins: asyncio-1.4.0, anyio-4.14.2
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 43 items

tests/test_release_skill_payload.py::test_archive_and_sdist_rebuild_preserve_the_canonical_payload PASSED [  2%]
tests/test_release_skill_payload.py::test_generated_skill_file_parity_has_no_fixed_count PASSED [  4%]
tests/test_release_skill_payload.py::test_release_validation_command_executes_the_sdist_rebuild_route PASSED [  6%]
tests/test_release_skill_payload.py::test_source_validation_refuses_forbidden_skill_payload_mutations[escaping symlink-SYMLINK-ESCAPE-<lambda>] PASSED [  9%]
tests/test_release_skill_payload.py::test_source_validation_refuses_forbidden_skill_payload_mutations[dangling symlink-SYMLINK-DANGLING-<lambda>] PASSED [ 11%]
tests/test_release_skill_payload.py::test_source_validation_refuses_forbidden_skill_payload_mutations[cyclic symlink-SYMLINK-CYCLE-<lambda>] PASSED [ 13%]
tests/test_release_skill_payload.py::test_source_validation_refuses_forbidden_skill_payload_mutations[credential-shaped file-CREDENTIAL-<lambda>] PASSED [ 16%]
tests/test_release_skill_payload.py::test_stale_claude_compatibility_copy_is_refused_by_name PASSED [ 18%]
tests/test_release_skill_payload.py::test_retired_collections_and_lockfile_names_are_not_allowed PASSED [ 20%]
tests/test_087_us2_skills_install.py::test_clean_home_install_writes_canonical_skills_and_schema_manifest PASSED [ 23%]
tests/test_087_us2_skills_install.py::test_identical_install_is_byte_and_timestamp_idempotent PASSED [ 25%]
tests/test_087_us2_skills_install.py::test_collision_truth_table_preserves_exact_paths_and_installs_siblings PASSED [ 27%]
tests/test_087_us2_skills_install.py::test_identical_unowned_entries_are_reusable_but_never_adopted PASSED [ 30%]
tests/test_087_us2_skills_install.py::test_owned_stale_path_upgrades_and_modified_owned_path_is_preserved PASSED [ 32%]
tests/test_087_us2_skills_install.py::test_parent_symlink_cannot_redirect_the_declared_destination PASSED [ 34%]
tests/test_087_us2_skills_install.py::test_invalid_manifest_path_refuses_without_writing PASSED [ 37%]
tests/test_087_us2_skills_install.py::test_interrupted_file_write_does_not_replace_or_claim_destination PASSED [ 39%]
tests/test_087_us2_skills_install.py::test_failed_manifest_replacement_leaves_prior_ownership PASSED [ 41%]
tests/test_087_us2_skills_install.py::test_manifest_follows_declared_state_while_client_roots_stay_exact PASSED [ 44%]
tests/test_087_us2_skills_install.py::test_cli_exposes_the_explicit_install_verb PASSED [ 46%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[absent] PASSED [ 48%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[current-filesystem] PASSED [ 51%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[stale] PASSED [ 53%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[modified] PASSED [ 55%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[collided] PASSED [ 58%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[broken-alias] PASSED [ 60%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[unavailable-version] PASSED [ 62%]
tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[unsupported-manifest] PASSED [ 65%]
tests/test_087_us3_skills_status.py::test_checkout_without_package_metadata_or_manifest_is_explicitly_unavailable PASSED [ 67%]
tests/test_087_us3_skills_status.py::test_newer_incompatible_manifest_is_explicitly_unsupported PASSED [ 69%]
tests/test_087_us3_skills_status.py::test_status_command_is_read_only_without_client_or_network_execution PASSED [ 72%]
tests/test_087_us3_skills_status.py::test_parent_symlink_reports_collided_without_following_escape PASSED [ 74%]
tests/test_087_us3_skills_status.py::test_current_filesystem_presentation_does_not_claim_client_loading PASSED [ 76%]
tests/test_087_us4_skills_teardown.py::test_unchanged_owned_entries_are_removed_without_unrelated_loss PASSED [ 79%]
tests/test_087_us4_skills_teardown.py::test_modified_canonical_and_retargeted_alias_entries_are_preserved PASSED [ 81%]
tests/test_087_us4_skills_teardown.py::test_repeated_partial_teardown_is_idempotent_and_states_are_distinct PASSED [ 83%]
tests/test_087_us4_skills_teardown.py::test_wide_uninstall_purge_preserves_only_needed_skill_evidence PASSED [ 86%]
tests/test_087_us4_skills_teardown.py::test_check_drives_real_skill_and_state_surveys_without_performs PASSED [ 88%]
tests/test_087_us4_skills_teardown.py::test_malformed_manifest_refuses_before_the_wider_teardown_acts PASSED [ 90%]
tests/test_distribution_install.py::test_clean_install_version_reports_built_version PASSED [ 93%]
tests/test_distribution_install.py::test_clean_install_registry_resolves_inside_package PASSED [ 95%]
tests/test_distribution_install.py::test_clean_home_skill_status_reports_installed_release PASSED [ 97%]
tests/test_distribution_install.py::test_installs_alongside_unrelated_ergane_distribution PASSED [100%]
================================== live tiers ==================================

live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
3.31s call     tests/test_distribution_install.py::test_clean_home_skill_status_reports_installed_release
3.13s call     tests/test_distribution_install.py::test_installs_alongside_unrelated_ergane_distribution
2.95s call     tests/test_distribution_install.py::test_clean_install_version_reports_built_version
2.28s call     tests/test_distribution_install.py::test_clean_install_registry_resolves_inside_package
1.61s call     tests/test_release_skill_payload.py::test_release_validation_command_executes_the_sdist_rebuild_route
1.25s call     tests/test_release_skill_payload.py::test_archive_and_sdist_rebuild_preserve_the_canonical_payload
0.58s call     tests/test_release_skill_payload.py::test_generated_skill_file_parity_has_no_fixed_count
0.03s call     tests/test_087_us3_skills_status.py::test_status_command_is_read_only_without_client_or_network_execution
0.03s call     tests/test_087_us2_skills_install.py::test_cli_exposes_the_explicit_install_verb
0.03s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[collided]
0.03s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[broken-alias]
0.03s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[modified]
0.03s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[stale]
0.03s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[current-filesystem]
0.02s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[absent]
0.02s call     tests/test_087_us3_skills_status.py::test_status_truth_table_reports_state_and_remedy[unavailable-version]
0.02s call     tests/test_087_us2_skills_install.py::test_identical_install_is_byte_and_timestamp_idempotent
0.02s call     tests/test_087_us3_skills_status.py::test_current_filesystem_presentation_does_not_claim_client_loading
0.02s call     tests/test_087_us2_skills_install.py::test_failed_manifest_replacement_leaves_prior_ownership
0.02s call     tests/test_087_us2_skills_install.py::test_owned_stale_path_upgrades_and_modified_owned_path_is_preserved
============================= 43 passed in 15.96s ==============================

Real CLI validator reports (`ergane spec validate ... --json`):

### accepted-replacement
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}
### unresolved-intent
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [
    {
      "layer": "refinement_record",
      "message": "refinement_record: US1.open_questions: unresolved questions remain (redacted: Which product behavior wins?)",
      "severity": "refusal"
    }
  ],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}
### stale-reference
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}
### shared-decision-write
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [
    {
      "layer": "slice_contention",
      "message": "inferred, not declared: US2's task slice and US1's both name `docs/decisions.md`, and the spec declares no ordering between them. Raced, whichever lands second is rejected for the other's change, so US2 \u2014 the later-declared of the two \u2014 waits for US1 to merge. Declare `concurrent_with: [US1]` on US2 to run them together anyway (069-US2 FR-007)",
      "severity": "advisory"
    }
  ],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}
### integration-owner
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}
### independent-files
{
  "checked": [
    "frontmatter",
    "workgraph_derivation",
    "persona_registry",
    "scenario_coverage",
    "prompt_assembly",
    "slice_coverage",
    "slice_contention",
    "refinement_record",
    "sentinels",
    "anchor_resolution"
  ],
  "findings": [],
  "information": [],
  "skipped": [
    {
      "layer": "refinement_record",
      "reason": "references: target unavailable; reference checks not run"
    },
    {
      "layer": "refinement_record",
      "reason": "semantic correctness not reviewed; record completeness is not semantic approval"
    },
    {
      "layer": "symbol_anchors",
      "reason": "target repository None is not a readable directory"
    },
    {
      "layer": "evidence",
      "reason": "cannot read the gates None declares: None/ergane.yaml: [missing_manifest] cannot be read (No such file or directory); every target repo must commit a ergane.yaml declaring its gates"
    }
  ]
}

Focused rerun after final fixture reconciliation (`uv run pytest -q tests/test_198_us3_refinement_delivery.py`):

11 passed in 4.79s

Complete declared gate (`uv run pytest -q`):

7139 passed, 58 skipped, 21 warnings in 838.31s (0:13:58)
