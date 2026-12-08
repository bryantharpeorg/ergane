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

## Retry: sandbox payload regression

The retained failed gate records identify worker 4 timing out (exit 124),
after setup of the existing sandboxed roadmap recovery test. All six other
workers exited 0. Running that test on the assignment base passed; restoring
the US3 sources byte-for-byte reproduced the stall. Live logging exposed the
decoder failure below. The bounded candidate diagnostic exited 124:

```text
$ timeout -k 5s 60s uv run pytest -q tests/test_roadmap_failure_notifications.py::test_clean_run_under_sandbox_with_prior_failure_reaches_completed --log-cli-level=WARNING
NameError: name 'IntakeRule' is not defined
TypeError: Failed converting field packet_policy on dataclass <class 'factory.workgraph.workflow.EpicInput'>
RuntimeError: Failed decoding arguments
```

The passed-through `PacketPolicy` can be decoded before its defining module
exists in the sandbox's module table. Its new nested record annotation must
resolve without that table entry. A new converter regression covers declared
rules, empty rules and an older payload without `intake`. It failed before
the fix, including the historical payload:

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py -k decodes_before
FAILED tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy0-False]
FAILED tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy1-False]
FAILED tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy2-True]
======================= 3 failed, 51 deselected in 0.28s =======================
```

Binding the nested annotation eagerly fixes decoding without changing policy
fields, defaults, or the existing tests. Post-fix output:

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py -k decodes_before
======================= 3 passed, 51 deselected in 0.10s =======================
$ timeout -k 5s 60s uv run pytest -q tests/test_roadmap_failure_notifications.py::test_clean_run_under_sandbox_with_prior_failure_reaches_completed
tests/test_roadmap_failure_notifications.py::test_clean_run_under_sandbox_with_prior_failure_reaches_completed PASSED [100%]
============================== 1 passed in 0.45s ===============================
$ timeout -k 5s 120s uv run pytest -q tests/test_roadmap_failure_notifications.py
============================== 13 passed in 3.96s ==============================
```

Final development run on the corrected tree; every listed existing suite
remains unedited, as does the additional roadmap regression module:

```text
$ uv run pytest -q tests/test_274_us3_a_landed_story_collects_its_evidence.py tests/test_attestation_policy.py tests/test_attestation_attachments.py tests/test_attestation_lifecycle.py tests/test_attestation_ci_examples.py tests/test_attestation_cli.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_interpreter.py tests/test_120_rewrite_carries_forward.py tests/test_forge_seam.py tests/test_final_sweep.py
collecting ... collected 1287 items
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy0-False] PASSED [  0%]
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy1-False] PASSED [  0%]
tests/test_274_us3_a_landed_story_collects_its_evidence.py::test_packet_policy_decodes_before_its_module_is_imported_in_sandbox[policy2-True] PASSED [  0%]
================= 1287 passed, 1 warning in 120.59s (0:02:00) ==================
```

The complete declared gates and native output measurement remain for the
factory handoff. No gate or acceptance requirement was changed.
