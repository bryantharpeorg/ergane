# US1 evidence

This is inert regression evidence only. It grants no activation, pilot, release,
speed, or publication authority.

## Identities

- Source head: `45fb9089beb4a9e239853a9c84685538295c28c6`.
- Reviewed serial workflow and retained fixture SHA-256: `77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314`.
- Active template SHA-256: `d92b07671dc26ecf2128cfb208f175e2b8b0b515cafbe4faa932cf095018ac49`.
- Accepted policy SHA-256: `652b6d68b6c797af72da7e3c5566fd30c1045ee53a634f76af73eb366ab8b9f3`.
- Forward workflow patch SHA-256: `91360c42ba3b513f7ab6145ba8c8b6ac4991933dbb0242e4500ff5878f604661`.
- Rollback workflow patch SHA-256: `7160987a66786cfb4e0c16cae3095279033f9ca0713716843b89b70d7d040a32`.
- Seven-module collected case count: `160`.
- Seven-module collected-ID digest: `0a27ad91ae21eff14f838c9c11139468b745180cf0d074ae0657613b72f5d776`.

## Generated policy patch identities

| Owner | Forward SHA-256 | Rollback SHA-256 |
| --- | --- | --- |
| `tests/test_185_required_ci_headroom.py` | `a1a98ef85164684f9a715d8d41fb8da0312019c9ab6117ff691bb6954d933fe2` | `09ecd6132171cf53a44196f09867ad96a9ed5058f5f43b1d4981fa4dc46e8bd8` |
| `tests/test_220_shadow_workflow.py` | `7faaa09efbba22749829981a791eb0d3f919436ee176022eecc0f0834a7b4d84` | `47f8fbc3d1293435cb58f81ad52b41df730b05c8e985cdfc45a0634b65692d58` |
| `tests/test_229_planning_only_ci.py` | `ee328c79c481ebd7804fa13f675266cc0e8e97e005d969ba578ace3d510eb47f` | `968c96fafc9942534d034dd1739e1bcb05b6926e2098f0eaadc4bf8ce1763c17` |
| `tests/test_230_required_ci_evidence.py` | `d49ba3349e40300f9dd9e913ab78062b8173cb5be5137b1dd9a1645e1e4eab21` | `9f3d0ced7dbbd437758b9ad2ddf19b9379059b9a8abbb3670fea87c4c1baba76` |

## Actual outcomes

- Source seven-module command: process exit `0`; `160/160` collected IDs passed; no skip, xfail, deselect, failure, error, or missing-layout exception.
- Activated disposable copy: source and activated collected-ID sets were equal; the literal seven-module child command excluded only `tests/test_233_activation_stage_regression.py`; process exit `0`; all `160/160` outcomes were `passed`.
- Restored disposable copy: every emitted forward and rollback patch was applied; all workflow and policy-owner bytes compared exactly equal to the original source bytes; restored collected IDs matched source and activated IDs; the literal seven-module child command excluded only `tests/test_233_activation_stage_regression.py`; process exit `0`; all `160/160` outcomes were `passed`.
- Active baseline: constructed successfully and passed the active owner policy.
- Active mutation controls: all ten declared job/step skip, exit-masking, identity, evidence, worker-envelope, nested-fanout, dependency-failure, and deadline mutations reached their intended owner diagnostics.
- Generator refusal controls: the real generator refused empty activation, missing approval, missing correctness evidence, both hash-drift inputs, and a missing policy-owner anchor.
- Scaled protected recorder: a successful child past the scaled old cutoff completed with a complete seal; a child beyond the aligned bound retained real timeout status and incomplete evidence; a failing child retained failed evidence without a seal.
- Local/native gate deadline, active-worker deadline, four-worker envelope, and queue/concurrency bounds remained unchanged.
- Declared development command: process exit `0`; `30/30` cases passed.
- Unchanged complete native gate: process exit `0`; `8271` passed and the pre-existing `58` environment skips remained; no seven-module skip, xfail, deselect, failure, error, or missing-layout exception was introduced.
