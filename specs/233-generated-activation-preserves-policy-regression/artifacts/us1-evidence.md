# US1 regression evidence

This is offline regression evidence. It grants no live activation, pilot, measured speed, publication, or release credit. Fixture approval/evidence fields remain inert; every generated authority flag is false.

## Source and generated identities

- Frozen source base: `3f0bc0583864ae4c8b969a17586a82bb02de2baf`.
- Verified implementation checkpoint: `820e32eab05453d4028827b9ac83a3faf52d76a5`; tree `1540face0a687260f7646ea991e108c68fedd829`. The final evidence commit changes only this artifact.
- Reviewed serial workflow and fixture SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`. The fixture also equals the frozen base workflow byte for byte; the reviewed PR object need not survive a fresh checkout.
- Active template SHA-256: `d92b07671dc26ecf2128cfb208f175e2b8b0b515cafbe4faa932cf095018ac49`.
- Unchanged selector/policy SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Workflow forward SHA-256: `91360c42ba3b513f7ab6145ba8c8b6ac4991933dbb0242e4500ff5878f604661`.
- Workflow inverse SHA-256: `7160987a66786cfb4e0c16cae3095279033f9ca0713716843b89b70d7d040a32`.
- Original 160-ID canonical recorder digest: `39f9e5f7289edfbd9e1bccd54cc7db02c8d0fc72fc90f6409071bf6df949ebd2`.

Every emitted owner path, original owner hash and forward/inverse identity is bound below; the manifest schema remains `ergane.ci-evidence.activation-proposal/1`.

| Owner | Original SHA-256 | Forward SHA-256 | Inverse SHA-256 |
| --- | --- | --- | --- |
| `tests/test_185_required_ci_headroom.py` | `641cce9152bc99238a5244eac73b927d9e8df0cc96e4da002f68fe28ddb32a36` | `a1a98ef85164684f9a715d8d41fb8da0312019c9ab6117ff691bb6954d933fe2` | `09ecd6132171cf53a44196f09867ad96a9ed5058f5f43b1d4981fa4dc46e8bd8` |
| `tests/test_220_shadow_workflow.py` | `0afb9ca61a0c4b92acbc122a999a7f8eb0fc58982c46cd807d937ad037269c8f` | `7faaa09efbba22749829981a791eb0d3f919436ee176022eecc0f0834a7b4d84` | `47f8fbc3d1293435cb58f81ad52b41df730b05c8e985cdfc45a0634b65692d58` |
| `tests/test_229_planning_only_ci.py` | `8a5c82f15e01c6c7131253d06ca6e19259eb3377dd824b3525e499728fd05aa2` | `3bb442b694004209807dc3146d070ac4ce62dc6444b8ab7ce57449f5aa3c0bd0` | `6b0e53162910022d9612308d34987d20c5788633ceb521d4e226e718dd385257` |
| `tests/test_230_required_ci_evidence.py` | `83faff38615870102ee251959675f18cf4844156a7d2777fb9e8262348c4da86` | `d49ba3349e40300f9dd9e913ab78062b8173cb5be5137b1dd9a1645e1e4eab21` | `9f3d0ced7dbbd437758b9ad2ddf19b9379059b9a8abbb3670fea87c4c1baba76` |

## Completed execution

Actual command output, preserved verbatim:

```text
original_collection_exit: 0
original_count: 160 current_count: 160 identical: True
================== 42 passed, 1 warning in 299.44s (0:04:59) ===================
============================== 1 passed in 0.17s ===============================
========== 8283 passed, 58 skipped, 25 warnings in 1765.08s (0:29:25) ==========
```

The 42-case development command was `uv run pytest -q tests/test_233_activation_stage_regression.py tests/test_221_activation_patch.py`. The subsequent one-case check verified the corrected frozen-base byte anchor. The complete native command and actual process receipt are:

```json
{"command":"uv run pytest -q","elapsed_seconds":1766.373,"exit_code":0,"log_sha256":"64f24ebda829f0c61c6f8c643f0552ac1bccc60656bbb9152764b9f9b13ac221","source_commit":"820e32eab05453d4028827b9ac83a3faf52d76a5","summary":"========== 8283 passed, 58 skipped, 25 warnings in 1765.08s (0:29:25) ==========","timed_out":false,"timeout_seconds":1800}
```

| Stage | Process exit | Original IDs passed | Raw phases |
| --- | --- | --- | --- |
| Source, within the complete native gate | 0 | 160/160 | all original cases passed |
| Real generated active copy, literal seven-module child | 0 | 160/160 | 480/480 passed |
| Exact inverse copy, literal seven-module child | 0 | 160/160 | 480/480 passed |

All three stages bind the same original IDs. Both children have complete setup/call/teardown phases and no xfail; none of the original seven-module cases skipped, failed, errored or deselected. The native gate collected 8341 cases; its 58 skips are outside those original modules. No collection, assertion, negative control or gate selection was dropped.

Actual recorded phase-file SHA-256 values:

- Active: `ffdb35a5dd3ae7d62bd0e232dec1a16c4a8bd66993f32ba18001c852003d20f9`.
- Restored: `7f2a3dcd8a50e0cc604dc09030d173be52167fca58627db61fffa8115e717553`.

Both source and already-active driver fixtures produced identical nonempty forward/inverse reviews without editing their input checkout. Every real inverse restored all five original patch-owned files exactly. All 17 active mutations reached their intended diagnostics; the rendered shell preflight returned 1 for either failed dependency, while its exit-masked control returned 0 and was refused. The real generator refused empty activation, missing approval/evidence, workflow/policy hash drift and missing owner anchors. Original 221 activation/pilot cases, event identities, full inventory/envelope and selector assertions remained executable.

The rendered recorder completed a successful child beyond the scaled old cutoff under the 3300/1800 ratio. Its failing child retained real exit 1 and failed evidence; its beyond-new-bound child retained timeout exit 124, incomplete evidence and no seal. Only the protected-push template argument changed to 3300: the 60-minute job reserves 300 seconds; native/local and worker limits remain 1800, with four workers and unchanged queue/concurrency controls.

Owned child scratch and disposable Git copies were removed after termination and complete diagnostic capture. Raw logs, XML, phases, generator manifest and compact completed receipts remain under ignored `.cache/us1-native-stage/`, `.cache/us1-native.log`, and `.cache/us1-native-result.json`; no unrelated temporary roots or stores were pruned.

## Preserved failure provenance and remaining boundary

The first new control reproduced the active-driver refusal (1 failed / 1 passed). A digest-format mismatch then produced 21 passed / 20 setup errors; independent frozen collection proved all 160 IDs equal before the canonical digest assertion was corrected. The earlier 34- and 41-case development runs and scaled four-case control passed. Two native starts were deliberately interrupted for the real dependency-mask control and portable frozen-base anchor: exit 143 after 569.079s and 616.309s, respectively, with no completed summary or gate credit. Their full logs/results remain outside this patch. The completed native receipt above is separate.

Prior return `4b4530880365a05129cc33aafa2bdf53da838247` remains rejected. Supplied independent native row29 proves 8272 passed / 57 skipped in 1676.73s, wrapper 1678.139s, Kimi PASS; the capped attempt3 archive and prose reporting 8271/58 do not replace it. All three prior attempts remain historical. The hosted disk-full failure supplied no successful summary and remains distinct from the separate local memory incident and active-driver failure.

Exact frozen-base output preflight passed before the complete gate at 69555 bytes / 98304. The final output/hygiene check is repeated after this compact artifact. Independent judgment, exact protected head/native/full-push checks, complete Operator triple-stage/full activated qualification and any concrete pilot remain outside this builder evidence. Planning, live workflow, selector, registry, services, models, and historical acceptance were not edited.
