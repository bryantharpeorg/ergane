# 234 implementation attestation

234-US1 implementation landed through PR #779 at `2596ee5df4c8bf9c10207f40c448ca75c6f82bdd`.
Its reviewed source is `38ce5c5858693526a9c61560781e551b1e6f795c` and its tested tree is
`22b7f57c48cb8d84c048c2b1fd3b992984db533f`. Exact native verification and protected PR,
merge-group and push evidence are indexed by `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/stage-b/234/debugger-recovery-01/implementation-landing-proof.json`.
The recovery dispatch is `01a104c4-ed39-7a25-980b-6c874256a44e`.

The debugger reproduced the hosted interruption failure with a slow prefix,
then changed the test fixture to arm its timeout after the intended hanging
control had durably recorded setup. The scalable failed and interrupted
controls remain real executions whose results cannot pass aggregation.
The sole production change raises the result publisher's finite bound from
1 MiB to 8 MiB. Parser limits, schema, independent identities, raw phases,
outcomes, durations, seals, and hashes retain their existing contracts.

## Direct execution evidence

The debugger's completed full local handoff ran `uv run pytest -q`:
`8250 passed, 58 skipped, 26 warnings in 1527.28s (0:25:27)`. Its completed command exit and full saved log are bound
by `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/stage-b/234/debugger-recovery-01/builder-complete-gate-proof.json`. The final production and test hashes match this receipt.

The independent factory gate ran the unchanged `uv run pytest -q`:
`8251 passed, 57 skipped, 25 warnings in 1516.45s (0:25:16)`. The recorded gate duration, including its wrapper, was
1517.673 seconds. Kimi K2.7 Code returned PASS
with the gates shown and no input truncation. The exact scheduled judge input
and actual gate objects reconstruct 45304
content bytes, within 96 KiB. This is scheduled-input and assembly evidence;
no direct backend payload capture is claimed.

## Retained failures and limits

PR #777 was closed unmerged after its hosted interruption control failed.
The two earlier implementer attempts and their local/native passes remain
historical evidence; they do not qualify this repaired source. The original
consumer-oversize fixture constructed 402,653,203 bytes; the repaired fixture
asserts exactly 67,108,865 bytes. The current committed evidence explains the
correction and preserves the earlier return as history.

This attestation preserves all 46 selected story identities and all prior
40 accepted stories. Only 234-US1 adds acceptance after this metadata has
passed protected delivery. 233 follows, then the bounded independent
qualification. The separate Stage A SIGTERM failure remains unresolved.
No live activation, pilot performance, or restored story-delivery time is
claimed. Broader release and live activation retain separate review.
