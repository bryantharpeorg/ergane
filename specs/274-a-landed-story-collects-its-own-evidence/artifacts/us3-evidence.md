# US3 evidence

Initial control on the unchanged implementation (only the test was added):

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_landed_story_attaches_rule_matched_json FAILED [100%]
_________________ test_landed_story_attaches_rule_matched_json _________________
    def test_landed_story_attaches_rule_matched_json(tmp_path: Path) -> None:
        forge = evidence_world(tmp_path)
>       from factory.attestation.intake import collect_landed_evidence
E       ModuleNotFoundError: No module named 'factory.attestation.intake'
tests/test_274_us3_a_landed_story_collects_its_evidence.py:29: ModuleNotFoundError
============================== 1 failed in 0.40s ===============================
```

Source citations are resolved by symbol; line numbers have moved at this base.
The factory's output check and complete declared gates are left to its native
handoff run, per D-081 and the implementer inner-loop instructions. No factory
CLI is invoked.

## Development run

All listed existing suites are unedited relative to the assignment base.
This run covers packet policy and attachments, native packet lifecycle, CI
examples, existing CLI verbs, worker registration, payload defaults, the
interpreter, manifest rewrites, the forge seam and the final source sweeps.
The new module covers all eleven US3 scenarios with real journals, the
scripted forge, real Temporal interpreter runs and a git-backed back-fill.

Command and bounded verbatim output excerpt (full log kept outside the patch):

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py tests/test_attestation_policy.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_ci_examples.py tests/test_attestation_cli.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_interpreter.py tests/test_120_rewrite_carries_forward.py tests/test_forge_seam.py tests/test_final_sweep.py
collecting ... collected 1284 items
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_landed_story_attaches_rule_matched_json PASSED [  0%]
tests/test_attestation_policy.py::test_packet_policy_defaults_are_explicit_and_enabled_values_are_typed PASSED [  4%]
tests/test_attestation_attachments.py::test_attachment_policy_is_declared_and_validated PASSED [  4%]
tests/test_attestation_lifecycle.py::test_terminal_lifecycle_captures_then_finalizes_the_node_packet[merged-MERGED] PASSED [  4%]
tests/test_attestation_ci_examples.py::test_documented_attachment_and_private_export_example PASSED [  5%]
tests/test_attestation_cli.py::test_cli_selects_export_relocates_and_offline_verifies PASSED [  6%]
tests/test_worker.py::test_the_scan_finds_all_four_surfaces PASSED       [  6%]
tests/test_temporal_payload_shape.py::test_roadmap_status_reconstructs_from_a_payload_that_predates_the_bound PASSED [  7%]
tests/test_interpreter.py::test_a_three_node_graph_runs_to_epic_completion PASSED [ 20%]
tests/test_120_rewrite_carries_forward.py::test_a_non_interactive_rewrite_keeps_a_declared_standards PASSED [ 28%]
tests/test_forge_seam.py::test_the_forge_protocol_declares_exactly_the_seam_operations PASSED [ 30%]
tests/test_final_sweep.py::test_no_failure_path_renders_the_master_key[a_worker_host_with_no_proxy_url] PASSED [ 31%]
================= 1284 passed, 1 warning in 116.79s (0:01:56) ==================
```
