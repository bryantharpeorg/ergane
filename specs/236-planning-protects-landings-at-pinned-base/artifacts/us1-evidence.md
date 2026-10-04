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
