# US1 builder evidence

## Approved 45-minute recovery

This recovery restores the five feature paths from
`f0d0c62dab028ceb8d6ef7154468984481a1bbf0` at the same frozen attempt base
`c6fdac7eb30995c55262b423c1085e97c5894cb1`. Its four production/test/doc paths
remain byte-identical to that source. The only additional policy change is the
separately approved `ergane.yaml` `timeouts.test: 1800` to `2700`; every other
manifest byte is preserved. Admitted planning files and existing tests remain
unchanged. The prior launch consumed one of the distinct three-launch allowance;
this recovery does not reset or borrow an allowance.

The following earlier builder receipts are retained historical evidence, including
the failed 1800-second gate. Current recovery command receipts are appended below.
Independent pipeline, Kimi, hosted delivery and attestation remain pending until
their owners supply actual results; this artifact grants no acceptance or speed credit.

## Retained earlier builder evidence

Attempt base: `c6fdac7eb30995c55262b423c1085e97c5894cb1` on
`factory/236-planning-protects-landings-at-pinned-base/us1`.
Only the five declared Writes were restored from retained terminal seed
`cb26f0690a61f38dc97a5edd92f9541a48b0998e`; admitted planning files were retained.
This record supersedes the seed's inaccurate mixed-story positive claim: that
candidate had been dirty, while the guard read HEAD. The revised positive commits
its candidate and separately proves changed US2 and unchanged US1 fingerprints.

## Completed builder checks

The reported independent failures against source `437307191e7df198de21882a34d74979ffffea8d`
were reproduced against the restored seed before repair. Its retained external
review script was unavailable here; new executable regressions constructed the
same complete Git histories (local branch and tag `origin/<base SHA>` redirected
the reader; a missing existing base blob bypassed protection).

```text
uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py -k 'actual_reader_resolution or existing_unreadable or mixed_base_expected'
3 failed, 1 passed, 11 deselected in 4.29s
uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py
15 failed, 37 passed, 1 warning in 60.62s (0:01:00)
```

An interim repaired run failed four actual router controls because helper growth
moved `_validate_release` beyond the admitted plan's citation. The helper was
relocated without editing that plan or weakening validation. Failed logs remain
retained, including the interim focused result (4 failed, 162 passed).

The revised source's full focused command completed:

```text
uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py tests/test_landed.py
166 passed, 1 warning in 178.91s (0:02:58)
```

Controls execute the workflow-rendered command against real committed PR,
merge-group and push histories. They preserve the original 229/230/landing tests
unchanged; allow existing unlanded refinement and a committed mixed-story
positive; reject criterion/FR/graph/removal mutations for all four landing
provenances; protect shared FRs and base attestation; test moving declared branch
refs, candidate-only attribution/attestation, both missed origin aliases, missing
blobs/commits, shallow history, failed reads and malformed/unreachable facts.
Planning failures retain their named failed check and nonzero exit, with a
nonzero recording fallback child. That child proves routing only; it does not
prove full-regression completion. Boundary Git calls are recorded as read-only
and the before/after refs are equal. New-trio absence remains admissible.

Full raw logs remain in this attempt's archive outside the judged patch. Original
failed/stopped attempts and their retained verification history are not credited
as successful evidence.

## Frozen source and actual command replay

The implementation checkpoint is `9e65189e979fc8b3b9878532162c76d569687468`,
tree `134a3ed071685ca0bfd117961c4e5c18bc312e5d`. The focused result above used
these same production/test bytes; subsequent changes append only this evidence.

SHA-256 source bindings:

```text
5e2dcba44d438b400bec7192d926eb799bde319807199d8d5e9c524d8f9941aa  scripts/ci_evidence/planning_only.py
34a10d67bcf21115d38712ee407c3ce99c5383f2faf69d563f94902004a91852  tests/test_236_planning_landings_use_pinned_base.py
77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314  .github/workflows/test.yml
17443243f887666ed22b743fb3ddf299322b424faf710e57ad9d1a3fb258bc17  ergane.yaml
```

A separate completed builder replay rendered the unchanged workflow command for
all three events against six committed-history controls each. Full argv, event
hashes, source identities, reports and Git histories are retained in the attempt
archive (`236-executable-controls.json`, SHA-256
`92a6a617aa8e37947dab27d0e5e60c1c238bb7f94dc41c05efeb798e72040187`).
Its completed tool output was:

```text
18 rendered-command controls completed: 6 planning PASS, 12 named planning FAIL; unchanged refs
```

Each event passed the existing-unlanded and mixed-unlanded candidates (exit 0);
landed FR drift, local `origin/<SHA>` branch, local `origin/<SHA>` tag and
unreadable existing base blob returned exit 2, `planning_checks` FAIL, with
`failed_check: supported planning validation and release reconciliation`.
The full-fallback recording child returned 97 if invoked, so these passes and
refusals cannot conceal a successful fallback. Full-suite completion is assessed
separately below.

One actual rendered PR invocation (working directory is its disposable fixture):

```text
uv run python /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/236-event-pull_request-unlanded/fixture/scripts/ci_evidence/planning_only.py --event-name pull_request --event-file /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/236-event-pull_request-unlanded/event/event.json --checked-out 088f0b71e092fe6d904a85c499e9f69d0cb76fa8 --repo-root . --report /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/236-event-pull_request-unlanded/report.json
```

Compact projections of its positive and two reproduced negative reports (tool-produced fields):

```json
{"base_commit": "9e65189e979fc8b3b9878532162c76d569687468", "checked_tree": "3d091bda6bb022e5f6ec12f4af2e729fb8262527", "failed_check": null, "reason": "exact supported planning content", "route": "planning_checks", "source_commit": "422bf6e1671c4498810d68f52fb7939f69ff53b6", "tested_commit": "088f0b71e092fe6d904a85c499e9f69d0cb76fa8", "verdict": "pass"}
{"base_commit": "9e0007cc196507cb56cea4151879916a94d262ee", "checked_tree": "8c0fb26e96aa6fcd1b75a1ac00e15ff77a0cffae", "failed_check": "supported planning validation and release reconciliation", "reason": "planning validation refused: ambiguous landing reference for 9e0007cc196507cb56cea4151879916a94d262ee: reader resolves to 9e65189e979fc8b3b9878532162c76d569687468", "route": "planning_checks", "source_commit": "9f4a5da3663277a9a8dafa8195d5b58814801ea6", "tested_commit": "2af0c2dc0f88d1c434c7094c0641e815b06dcdeb", "verdict": "fail"}
{"base_commit": "37d09aa8beaf6a3c32f4f4e4f9130ac7243b5f34", "checked_tree": "8c0fb26e96aa6fcd1b75a1ac00e15ff77a0cffae", "failed_check": "supported planning validation and release reconciliation", "reason": "planning validation refused: base spec unavailable for specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md: existing tree entry could not be read", "route": "planning_checks", "source_commit": "8dc4c5a083b409224a26498dee9c8b28784a0511", "tested_commit": "c737fa8233d4c1b757b4cdcd7928dd1409b16a2d", "verdict": "fail"}
```

## Actual native gate and output check

The manifest was read and asserted unchanged: gate `uv run pytest -q`, timeout
1800, pipeline `[diff_check, gates, judge]`. The complete declared native command
was launched once at the checkpoint above. It **timed out**, with wrapper exit
124 after 1800.0015954700066 seconds. This is a failed/incomplete native gate;
there is no terminal pytest summary and no full-gate PASS is claimed. Inspection
of the earlier output found no reported assertion failure; the available tail
ended while the 230 launcher was active. That launcher's `main2` thread was
observed waiting at `folio_wait_bit_common` (filesystem I/O). The deadline and
all checks were retained, and the full gate was not repeated to manufacture a
completion receipt.

The bounded runner's actual terminal record (compact fields):

```json
{"command": ["uv", "run", "pytest", "-q"], "duration_seconds": 1800.0015954700066, "ended_at": "2026-10-04T20:01:11.066008+00:00", "exit_code": 124, "final_worktree_status": "", "log_sha256": "48e5d8e52bec40cf42a6a62b02993a0e210e5ace4e1d4bb93b26bc3324489eb6", "started_at": "2026-10-04T19:31:11.064360+00:00", "timed_out": true, "timeout_seconds": 1800}
```

Available actual pytest tail:

```text
tests/test_229_planning_only_ci.py::test_release_and_trio_integrity_refuses_independent_corruption[local-order-local schedule runs us3 before] PASSED [ 26%]
tests/test_229_planning_only_ci.py::test_release_and_trio_integrity_refuses_independent_corruption[no-local-schedule-local schedules] PASSED [ 26%]
tests/test_229_planning_only_ci.py::test_release_and_trio_integrity_refuses_independent_corruption[empty-matrix-has no schedule matrix] PASSED [ 26%]
tests/test_230_required_ci_evidence.py::test_opened_pr_without_merge_metadata_uses_exact_checkout_proof[missing] PASSED [ 26%]
tests/test_230_required_ci_evidence.py::test_opened_pr_without_merge_metadata_uses_exact_checkout_proof[null] PASSED [ 26%]
tests/test_230_required_ci_evidence.py::test_present_pr_merge_sha_must_agree_with_exact_checkout_input 
```

Exact output/hygiene check, before the native command and again after it:

```text
ergane check output . --base-ref c6fdac7eb30995c55262b423c1085e97c5894cb1 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 45315
limit_bytes: 98304
```

Both checks passed at the checkpoint's 45,315 bytes. A final exact recheck
follows this evidence-only commit; its full output is retained in the archive.
Native full-gate completion and independent pipeline delivery remain blocked or
pending; focused and private command results grant no acceptance or speed credit.

## Pending receipts

The independent declared pipeline (`diff_check`, `gates`, `judge`), independent
Kimi verdict, protected head/merge-group/push delivery and genuine per-story
attestation remain pending with their actual owners after builder return.
Acceptance also requires complete cost/retry/timing history. No hosted admission,
acceptance, activation, pilot, release or speed benefit is claimed.

## Completed current recovery receipts

All current commands below used committed checkpoint `8e2b9b73c9392ecc51294547eb592e24c35ca8f6`,
tree `e01001dac2e55c68004ae7906422e2a7c982bbaf`, against frozen attempt base
`c6fdac7eb30995c55262b423c1085e97c5894cb1`. Subsequent changes append only this
artifact. The four restored production/test/doc hashes remain fixed to `f0d0c62`;
the original 229/230/landing test files and every earlier decision remain unchanged.

```text
5e2dcba44d438b400bec7192d926eb799bde319807199d8d5e9c524d8f9941aa  scripts/ci_evidence/planning_only.py
34a10d67bcf21115d38712ee407c3ce99c5383f2faf69d563f94902004a91852  tests/test_236_planning_landings_use_pinned_base.py
c806f53462aae206ad5296877fa9dc0c3825dbdbfcb0f7ed0020c669130c461c  docs/ci/test-strategy.md
ce48c0af74f542f63820c11ebeed3d9e25c0baedceeffe6348a99f575588242c  docs/decisions.md
77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314  .github/workflows/test.yml
d9228f996044e1130d8a7ff77972837d13c055e3e04219a0aaad11f8271ef977  ergane.yaml
```

The production manifest loaders completed with gate `uv run pytest -q`, timeout
2700, watchdog basis 2700, pipeline `[diff_check, gates, judge]` and refusal 98304.
This reads the approved next-dispatch basis; it does not mutate a running dispatch.

Completed focused command and copied terminal output:

```text
uv run pytest -q tests/test_236_planning_landings_use_pinned_base.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py tests/test_landed.py
================== 166 passed, 1 warning in 167.53s (0:02:47) ==================
```

Wrapper exit 0, duration 168.98647468397394 seconds; full-log SHA-256
`e3023ebd9d4fd84b77321eb3ed9158d255b6da4e2687afe35997fff1fa2270d1`.

The current workflow-command replay retained 18 committed Git/event histories,
argv, event hashes and actual reports in `executable-controls.json`, SHA-256
`4bec91cc4b90c60ce3f11f530b95adc97bb4e9372485aa62f63f94f0bf64e819`.
For each PR, merge-group and push event, existing-unlanded and mixed-unlanded
refinements passed (exit 0); landed FR drift, local `origin/<SHA>` branch/tag
aliases and an unreadable existing base blob refused (exit 2). Each refusal kept
its named failed planning check, and all before/after ref identities matched.
The recording fallback child returned 97 if invoked; it proves route selection
only. The copied replay output was:

```text
18 rendered-command controls completed: 6 planning PASS, 12 named planning FAIL; unchanged refs
```

One actual rendered PR argv (cwd is its disposable fixture):

```text
uv run python /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/recovery-2700-20261004T204543Z/event-pull_request-unlanded/fixture/scripts/ci_evidence/planning_only.py --event-name pull_request --event-file /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/recovery-2700-20261004T204543Z/event-pull_request-unlanded/event/event.json --checked-out 7929bfbb783113caded258f8713937e44413999b --repo-root . --report /home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/recovery-2700-20261004T204543Z/event-pull_request-unlanded/report.json
```

Current positive and reproduced-negative report projections, copied from the
actual completed reports:

```json
{"base_commit": "8e2b9b73c9392ecc51294547eb592e24c35ca8f6", "checked_tree": "64d3b203ad062b547fbb95426f4e13fa08806546", "failed_check": null, "reason": "exact supported planning content", "route": "planning_checks", "source_commit": "4069a06b03593e69df44c3802d2ddda441f956d7", "tested_commit": "7929bfbb783113caded258f8713937e44413999b", "verdict": "pass"}
{"base_commit": "64ebd483511b1f1972bd06a84612287b8b5ee2ab", "checked_tree": "40c6238764fb1595de98fbdada4a3f2e9be1ddf7", "failed_check": "supported planning validation and release reconciliation", "reason": "planning validation refused: ambiguous landing reference for 64ebd483511b1f1972bd06a84612287b8b5ee2ab: reader resolves to 8e2b9b73c9392ecc51294547eb592e24c35ca8f6", "route": "planning_checks", "source_commit": "76aef790258c0f402e47aee290f8584c51842e6b", "tested_commit": "c354ff26bee1f9ee0a77cd2799791b712efde6dd", "verdict": "fail"}
{"base_commit": "1a2104ff557237a293bcfdcda013f3ca177e401a", "checked_tree": "40c6238764fb1595de98fbdada4a3f2e9be1ddf7", "failed_check": "supported planning validation and release reconciliation", "reason": "planning validation refused: base spec unavailable for specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md: existing tree entry could not be read", "route": "planning_checks", "source_commit": "80970846f88285bb5920f466d23feb3748eb0ce5", "tested_commit": "0904a1feca6e5d4abc740398926324a909f49c86", "verdict": "fail"}
```

The complete unfiltered builder gate completed with failure, not timeout. Its
copied pytest terminal summary was:

```text
uv run pytest -q
FAILED tests/test_121_manifest_is_not_a_fixture.py::test_this_repositorys_node_worktree_agrees_with_the_landing_branch
FAILED tests/test_184_declared_release_headroom.py::test_the_active_manifest_declares_release_headroom
FAILED tests/test_184_declared_release_headroom.py::test_the_loaded_pin_schedules_the_existing_grace
FAILED tests/test_227_hosted_shadow_execution.py::test_scaled_hosted_deadline_is_failure_with_evidence
===== 4 failed, 8306 passed, 58 skipped, 26 warnings in 1596.22s (0:26:36) =====
```

Actual bounded-runner receipt:

```json
{"base_commit": "c6fdac7eb30995c55262b423c1085e97c5894cb1", "command": ["uv", "run", "pytest", "-q"], "duration_seconds": 1597.613725703035, "ended_at": "2026-10-04T21:16:14.707220+00:00", "exit_code": 1, "final_worktree_status": "", "log_sha256": "a382b79d90e5bbdc53680d8255972609c3c89add2de0a18a564363a4a6cefb82", "source_commit": "8e2b9b73c9392ecc51294547eb592e24c35ca8f6", "source_tree": "e01001dac2e55c68004ae7906422e2a7c982bbaf", "started_at": "2026-10-04T20:49:37.093397+00:00", "timed_out": false, "timeout_seconds": 2700}
```

The unchanged tests conflict with the separately approved timeout policy:
`test_184_declared_release_headroom.py` observed `2700 == 1800` and actual
heartbeat 2760 versus expected 1860; `test_227_hosted_shadow_execution.py` requires
one active `test: 1800` line. The linked-worktree guard in
`test_121_manifest_is_not_a_fixture.py` expects 1800 and also unconditionally
adds a duplicate D-062 verification block to its expected manifest when the
comparison base already contains that block. A read-only diagnostic retained
that exact expected/candidate diff; the candidate preserves one original block.
These three test modules are outside the declared Writes. No assertion, check,
ref or worktree topology was changed to evade the failures, and this unchanged
failed gate was not rerun. The five-minute authorized attempt-archive question
ferry received no answer; policy prerequisite or explicit scope amendment remains
a blocking operator decision.

The exact output/hygiene command completed both before and after the native gate:

```text
ergane check output . --base-ref c6fdac7eb30995c55262b423c1085e97c5894cb1 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 53360
limit_bytes: 98304
```

Full logs, receipts, diagnostic and disposable histories remain outside the patch
at `/home/admin/code/ergane/.factory/transcripts/236-planning-protects-landings-at-pinned-base/us1/attempt-1/recovery-2700-20261004T204543Z`. The earlier exit124 at 1800 seconds remains retained above.
A final exact output recheck follows this evidence-only commit and is retained in
that archive. The builder gate is **FAIL**. Independent `diff_check,gates,judge`
pipeline execution, independent Kimi PASS, protected head/merge-group/push receipts,
genuine per-story attestation and complete cost/retry/timing history remain pending
with their actual owners. No full-gate PASS, acceptance, speed benefit, hosted
admission, activation, pilot or release credit is claimed.


## Completed bounded policy alignment recovery

The operator's answer resolved the preceding three-test scope fork and approved
its exact patch on the preserved `4e1cfb1` worktree. Checkpoint
`d1df92568b3c8413ef6a3f564a8fa2f261ca6b29`, tree
`936236048be9df9dd2fcf909fcb57706c57c8dc8`, contains that alignment in modules
121, 184 and 227. The four feature-file hashes listed above remain fixed to
`f0d0c62`; D-065, every earlier decision, the original 229/230/landing tests,
the shared landing reader, workflow and standards remain preserved. The manifest
still differs from the frozen base solely by `timeouts.test: 1800` to `2700`.
The production loaders returned gate `uv run pytest -q`, basis 2700, heartbeat
allowance 2760, pipeline `[diff_check, gates, judge]` and refusal 98304.

Completed focused command, including every test in the three aligned modules:

```text
uv run pytest -q tests/test_121_manifest_is_not_a_fixture.py tests/test_184_declared_release_headroom.py tests/test_227_hosted_shadow_execution.py tests/test_236_planning_landings_use_pinned_base.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py tests/test_landed.py
================= 205 passed, 2 warnings in 193.34s (0:03:13) ==================
```

Preserved failures and corrections used the same committed source. The initial
focused run placed disk-backed temporary files inside the checkout; nested
pytest discovered the parent configuration, so four hosted-shadow controls
failed. A mount-bootstrap invocation then refused `/dev/null` before collection.
The corrected focused invocation passed all 205 cases. Its emitted rendered
PR/merge-group/push reports contain six planning passes and twelve named planning
refusals, including branch/tag aliases and an unreadable base blob. Report bundle
SHA-256: `b8671c10227bc39710dd458c904bf73caed2eec5ceb298ff9fe675a373c1187e`.

The first complete current gate finished with 13 failures, 8297 passes and 58
skips. Its archive-named scratch mount produced long transcript/socket paths,
operator-home-prefix refusals and a changed nested collection node ID. All 13
failed node IDs and their error traces remain in the raw archive. Tail-only
progress updates missed those earlier failures; this completed receipt corrects
them. Binding fresh owned disk storage at `/tmp` inside Bubblewrap, with
`TMPDIR=/tmp`, made all 13 diagnostic controls pass without a source or assertion
change. The outer host `/tmp` and retained earlier histories were untouched.
This diagnosed configuration correction preceded the complete rerun.

Copied terminal outcomes, in execution order:

```text
focused: ============ 4 failed, 201 passed, 2 warnings in 186.74s (0:03:06) =============
focused-mounted: PermissionError: [Errno 13] Permission denied: '/dev/null'
focused-private: ================= 205 passed, 2 warnings in 193.34s (0:03:13) ==================
full-gate: ==== 13 failed, 8297 passed, 58 skipped, 25 warnings in 2219.00s (0:36:58) =====
diagnosed-controls: ============================== 13 passed in 3.78s ==============================
full-gate-standard: ========== 8310 passed, 58 skipped, 25 warnings in 2170.35s (0:36:10) ==========
```

Raw logs and exact argv/started/ended/duration/exit receipts for every row remain
in `$ATTEMPT_ARCHIVE/policy-alignment`, with durable copies in this worktree's
ignored `.factory-tmp/policy-alignment/receipt-backup`. The initial failed full
gate and completed full rerun receipts are copied here:

```json
{"base_commit": "c6fdac7eb30995c55262b423c1085e97c5894cb1", "command": ["uv", "run", "pytest", "-q"], "duration_seconds": 2220.390003838984, "ended_at": "2026-10-04T22:16:14.944357+00:00", "exit_code": 1, "log_sha256": "8a01227e94e1569d5a1415f1151bc8b0ecffd854d7ed69892c7c39af15f9cf2d", "source_commit": "d1df92568b3c8413ef6a3f564a8fa2f261ca6b29", "source_tree": "936236048be9df9dd2fcf909fcb57706c57c8dc8", "started_at": "2026-10-04T21:39:14.555606+00:00", "timed_out": false, "timeout_seconds": 2700}
{"base_commit": "c6fdac7eb30995c55262b423c1085e97c5894cb1", "command": ["uv", "run", "pytest", "-q"], "duration_seconds": 2171.720430460002, "ended_at": "2026-10-04T22:55:46.954859+00:00", "exit_code": 0, "log_sha256": "484b18548f398ac2a68c16b9d8eba51b143dd6d89eb43e73445ea24fb64a78fe", "source_commit": "d1df92568b3c8413ef6a3f564a8fa2f261ca6b29", "source_tree": "936236048be9df9dd2fcf909fcb57706c57c8dc8", "started_at": "2026-10-04T22:19:35.234237+00:00", "timed_out": false, "timeout_seconds": 2700}
```

The actual complete declared builder command was literal, unfiltered
`uv run pytest -q`, with the approved 2700-second bound and Bubblewrap/private
disk-backed temporary storage. It exited 0; the recorded worktree status was
clean both before and after. Source-binding and environment-diagnosis JSON,
failed node IDs, rendered reports and raw logs are retained alongside the receipts.
The prior 1800-second exit124 and previous four-failure full gate remain visible
above. The module 227 timeout-child control passed; this supplies no resolution
or replacement receipt for the separate historical Stage A SIGTERM failure.

The exact frozen-base output/hygiene command ran before both current complete
commands and after the completed rerun:

```text
ergane check output . --base-ref c6fdac7eb30995c55262b423c1085e97c5894cb1 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 66128
limit_bytes: 98304
```

This append is the only subsequent tracked change to the tested checkpoint.
A final exact output recheck follows its commit; that actual receipt is retained
in the archive and durable mirror. Builder checks are complete. Independent
native `diff_check,gates,judge`/Kimi, actual full hosted PR speculative-merge proof,
protected head/merge-group/push receipts, genuine per-story attestation and
complete owner-held cost/retry/timing history remain pending. No acceptance,
speed benefit, activation, pilot, release, promotion or publication is claimed.
