# US1 recovered regression evidence

This is completed builder evidence for an offline correction with a failed mandatory handoff gate. US1 is blocked; no gate PASS is claimed. It grants no acceptance, live activation, pilot, measured speed, publication or release credit. Fixture approvals remain inert; every generated authority flag is false. Later Factory and Operator results are pending.

## Tested source and preserved identities

- Frozen accepted base: `42b93e063eae30681fbd134aef64001c0fb7acd6`.
- Tested implementation checkpoint: `9e4c7ef0b6c50b5da7d4523dc28e1f029cf4e60e`; tree `e971f99b5f68efafe693d9714bf6537f3cb3c153`. The final evidence commit adds only this artifact.
- Retained correction: `de6bf9ea7f58dc60b75b70b1cbc991c855040798`, based on `3f0bc0583864ae4c8b969a17586a82bb02de2baf`. Its production/test bytes were merged onto the accepted base. Both 227's accepted native assertion and the new driver's corresponding assertion expect 2700; worker assertions remain 1800.
- Accepted manifest SHA-256: `d9228f996044e1130d8a7ff77972837d13c055e3e04219a0aaad11f8271ef977`; unchanged command `uv run pytest -q`, native limit 2700, pipeline `diff_check, gates, judge`.
- Serial fixture/live-source SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`. The retained fixture is byte-identical to the reviewed serial baseline; it supplies only disposable test inputs.
- Active template SHA-256: `d92b07671dc26ecf2128cfb208f175e2b8b0b515cafbe4faa932cf095018ac49`.
- Unchanged selector SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Workflow forward SHA-256: `91360c42ba3b513f7ab6145ba8c8b6ac4991933dbb0242e4500ff5878f604661`.
- Workflow inverse SHA-256: `7160987a66786cfb4e0c16cae3095279033f9ca0713716843b89b70d7d040a32`.
- Original collected-ID digest: `39f9e5f7289edfbd9e1bccd54cc7db02c8d0fc72fc90f6409071bf6df949ebd2`.

The original/current collection both returned 0, collected exactly 160 cases and matched in order. Module counts are 185:13, 220:23, 221 activation:9, 221 pilot:15, 227:22, 229:43 and 230:35. The literal child command is:

```text
uv run pytest -q tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_221_activation_patch.py tests/test_221_pilot_protocol.py tests/test_227_hosted_shadow_execution.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py
```

Only the new integration driver is absent from that nested command to avoid recursion. The unchanged outer native command includes the driver. Collection/result recording adds only diagnostic options. Every owner, original owner hash and emitted forward/inverse patch is bound by the real manifest, schema `ergane.ci-evidence.activation-proposal/1`:

| Owner | Original SHA-256 | Forward SHA-256 | Inverse SHA-256 |
| --- | --- | --- | --- |
| `tests/test_185_required_ci_headroom.py` | `641cce9152bc99238a5244eac73b927d9e8df0cc96e4da002f68fe28ddb32a36` | `a1a98ef85164684f9a715d8d41fb8da0312019c9ab6117ff691bb6954d933fe2` | `09ecd6132171cf53a44196f09867ad96a9ed5058f5f43b1d4981fa4dc46e8bd8` |
| `tests/test_220_shadow_workflow.py` | `0afb9ca61a0c4b92acbc122a999a7f8eb0fc58982c46cd807d937ad037269c8f` | `7faaa09efbba22749829981a791eb0d3f919436ee176022eecc0f0834a7b4d84` | `47f8fbc3d1293435cb58f81ad52b41df730b05c8e985cdfc45a0634b65692d58` |
| `tests/test_229_planning_only_ci.py` | `8a5c82f15e01c6c7131253d06ca6e19259eb3377dd824b3525e499728fd05aa2` | `3bb442b694004209807dc3146d070ac4ce62dc6444b8ab7ce57449f5aa3c0bd0` | `6b0e53162910022d9612308d34987d20c5788633ceb521d4e226e718dd385257` |
| `tests/test_230_required_ci_evidence.py` | `83faff38615870102ee251959675f18cf4844156a7d2777fb9e8262348c4da86` | `d49ba3349e40300f9dd9e913ab78062b8173cb5be5137b1dd9a1645e1e4eab21` | `9f3d0ced7dbbd437758b9ad2ddf19b9379059b9a8abbb3670fea87c4c1baba76` |

## Completed commands and stages

Actual completed command output and native process receipt:

```text
================== 42 passed, 1 warning in 303.13s (0:05:03) ===================
==== 10 failed, 8333 passed, 58 skipped, 26 warnings in 1849.05s (0:30:49) =====
```

```json
{"command": ["uv", "run", "pytest", "-q"], "elapsed_seconds": 1850.622, "exit_code": 1, "log_sha256": "fc1a2b846ca7e2290d875761df0edeeefce2ac279852bb8d8203c5ebd060c0f4", "source_commit": "9e4c7ef0b6c50b5da7d4523dc28e1f029cf4e60e", "summary": "==== 10 failed, 8333 passed, 58 skipped, 26 warnings in 1849.05s (0:30:49) =====", "timed_out": false, "timeout_seconds": 2700.0}
```

The development command was `uv run pytest -q tests/test_233_activation_stage_regression.py tests/test_221_activation_patch.py`, exit 0. The mandatory full native gate returned exit 1 and collected 8401 cases. Its ten failures are listed below and remain binding. Its complete log contains a PASSED outcome for each of the original 160 IDs; its skips are outside those seven modules.

| Stage | Process exit | Original IDs passed | Phases | Raw phase-file SHA-256 |
| --- | --- | --- | --- | --- |
| Source, unchanged full native gate | 1 (full gate failed) | 160/160 | Actual completed PASSED lines for every ID | Full log bound by native receipt |
| Active, literal seven-module child | 0 | 160/160 | 480/480 passed | `72e4a7385ca069cea3dbb3c21d5dd23b69251a0a060a37a126c93a2604692077` |
| Restored, literal seven-module child | 0 | 160/160 | 480/480 passed | `26a2328582acd81505ab6116689c4065d0c6fea05ad8e9b085244ec644896d9d` |

Active/restored children have all 160 identical IDs, complete setup/call/teardown phases, exit 0, and no skipped, xfailed, failed, missing or deselected original case. These rows bind this run, not prior receipts. Every actual forward artifact was applied with checked prefixes; every inverse restored all five original patch-owned files exactly. The source and already-active driver controls prepare identical nonempty inert reviews without editing their input checkout.

All 17 active mutations reached their intended owner diagnostics after a valid generated baseline. The rendered preflight returned 1 for either failed dependency; its exit-masked control returned 0 and was refused by the policy assertion. Generator controls retained empty-activation, missing approval/evidence, workflow/policy hash and anchor refusals. All original authority, event, fallback, inventory/envelope and selector controls remained executable.

The real rendered recorder completed a scaled successful child past the old cutoff under the 3300/1800 ratio. A failing child preserved real exit 1 and failed evidence; a beyond-bound child preserved timeout exit 124, incomplete evidence and no seal. The template changes only the protected-push recorder argument to 3300 inside the unchanged 60-minute job, leaving 300 seconds reserved. The accepted native limit is 2700; active workers remain 1800, with four workers and unchanged queue/concurrency controls.

## Retained failures and causal boundary

The completed full gate failed these ten existing #236 cases:

- `tests/test_236_planning_landings_use_pinned_base.py::test_rendered_router_allows_unlanded_refinement_at_pinned_base[pull_request]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_rendered_router_allows_unlanded_refinement_at_pinned_base[merge_group]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_rendered_router_allows_unlanded_refinement_at_pinned_base[push]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_candidate_only_attestation_does_not_create_a_base_landing`
- `tests/test_236_planning_landings_use_pinned_base.py::test_every_landing_provenance_protects_every_fingerprint_component[criterion-attested]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_every_landing_provenance_protects_every_fingerprint_component[requirement-attested]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_every_landing_provenance_protects_every_fingerprint_component[graph-attested]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_every_landing_provenance_protects_every_fingerprint_component[remove-attested]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_existing_unlanded_keys_cannot_disappear[unlanded-story]`
- `tests/test_236_planning_landings_use_pinned_base.py::test_existing_unlanded_keys_cannot_disappear[whole-spec]`

The existing 236 fixture clones current history while requiring an unlanded/ready 236. The genuinely attested accepted base already has 236's rescued landing and `state: landed`. The unlanded-route cases consequently see a real US1 landing, and candidate-only/attested-fixture cases cannot find `state: ready`. Two representative failures were independently reproduced on untouched frozen base `42b93e063eae30681fbd134aef64001c0fb7acd6`:

```text
============================== 2 failed in 1.48s ===============================
accepted_base_exit: 1
```

This was not repaired by changing 236 files, its actual landing facts, gate selection or accepted policy. Those repairs exceed the current declared Writes. The operator scope question was sent through the declared attempt archive with a 180-second window. This failed handoff cannot reach an independent PASS or acceptance; a separate prerequisite/fresh accepted base is recommended.

This recovery first restored the driver alone: collection exited 2 for its missing baseline helper. The policy merge control then failed once on historical 1800 versus accepted 2700; its corrected source/active controls passed 3 cases. The first focused run used a long worktree temporary path: its active child completed 156 passed / 4 failed, and its outer command completed 21 passed / 21 setup errors in 147.22s, exit 1. Long fixture node IDs were truncated. Restoring the normal temporary environment, with no production/test change or dropped case, produced the completed 42-case development result above. All failed logs and phases remain separate from successful receipts.

The prior `4b4530880365a05129cc33aafa2bdf53da838247` return remains rejected: supplied independent native row29 proves 8272 passed / 57 skipped in 1676.73s, wrapper 1678.139s, Kimi PASS. Capped attempt3 events and builder prose saying 8271/58 do not replace it. All three attempts and the hosted run 37197527766/job111422361942 disk-full failure remain historical; the latter had no successful pytest summary and remains separate from the local tmpfs incident and active-driver failure.

The retained `de6bf9ea7f58dc60b75b70b1cbc991c855040798` recovery's supplied independent row30 proves 8284 passed / 57 skipped in 1767.12s, wrapper 1770.3417016979656s. Kimi passed S1–S5 and returned RETRY for S6's former future-evidence requirement. That rejection and both recovery attempts remain historical; they grant no current PASS. The clarified S6 changes evidence timing only.

Exact frozen-base output preflight before this full native gate returned:

```text
output: PASS
has_diff: yes
patch_bytes: 67106
limit_bytes: 98304
```

The final output/hygiene check is repeated after this bounded artifact. No tested implementation bytes changed after the native gate. Complete raw logs, collection IDs, XML, phases, manifests, hashes and actual process receipts remain under ignored `.cache/us1-recovery/`; they were not truncated. Integration-owned child scratch and disposable Git copies were released after termination and diagnostic capture. Only the completed first run's explicitly owned long-path scratch was removed; no unrelated roots or stores were pruned. Citations were resolved by their named symbols where their line hints moved.

Blocked/pending, outside builder evidence: the #236 fixture prerequisite; Factory's rerun of unchanged deterministic gates and independent Kimi judgment; Operator's actual final-source/run binding, protected speculative-merge and landing receipts, complete triple-stage/full activated qualification and genuine per-story attestation before acceptance. Omitted or cancelled delivery runs have no PASS, and approved temporary delivery exceptions retain their original bound and expiry. No prior-run receipt substitutes for a current receipt. Admitted planning, live workflow, selector, manifest, #236 router, models, services and historical acceptance remain unchanged.
