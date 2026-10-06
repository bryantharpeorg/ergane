# US1 native prompt bootstrap — focused evidence only

Admission phase: `native_prompt_bootstrap`; integration acceptance remains pending.
No full builder/serial/native/Kimi/hosted/protected-delivery/attestation PASS is claimed.
This prerequisite returns an operator Question as explicitly required by T016 and the admission;
it neither completes US1 nor exempts the retained integration from complete verification.

## Admission and exact source

- Epic: `237-native-bound-repair-20261006-01`; workflow: `epic-237-native-bound-repair-20261006-01`.
- Base: `d107fdd83490cf9069e2ff16d468d35c2bbbacc9`.
- Staged admission: `/home/admin/ergane-ops/0.7/targets/ergane-buildout-230-clean/.factory/operator-admissions/237-native-bound-repair-20261006-01/admission.json`.
- Admission SHA-256: `870b5d76609598799aaf01a18563b9d12a52174a48d290982a808866f375ac32`.
- Invocation policy digest: `1d6b1b20455d096cc176498b5f5876e8b09b81e0a8ef64c0d40402b597c041bb`.
- All eight directly staged receipt hashes and the three landed trio hashes were checked.
  The trio is unchanged. Twenty-two distinct historical receipt references outside the
  mounted target were unavailable; their underlying contents were not independently verified.
  Available staged receipts are the authority/evidence for this narrow return.

Executable/test source was checked in the working tree against the pinned base; these exact
file SHA-256 values identify the focused result (no unrun commit is relabeled passed):

| File | SHA-256 |
| --- | --- |
| `factory/activities/verify_activities.py` | `6faeed8239e6c784874f0bdb8840e3bb937e1bcabacf518e82419fac8728bdf8` |
| `factory/workgraph/workflow.py` | `edacc72124ec425b2d6d1da0a4098f244ead1654a77a0a00aa12c92a1bc68a96` |
| `tests/test_238_complete_review_input.py` | `62cc00713007285c1a037a5e252676d191d38f6bde7b2a3a50109b204aa4751b` |

Only the four admission owners are changed. `verify_activities.py` is byte-identical to
the admitted reader source `99c59d0af0cf6fa5bd3bcfee729eea4f6beee0aa` (blob
`e7ed9551dc3ee37743ee7642a1f80acb17115bcd`). The imported test prefix
matches blob `71da250d0662f34c7cffff43054b8b0f93e28350` exactly:
all 43 original cases, test bodies, decorators and assertions remain. The real resolver is used.
The retained large integration `22d282aa2a05c74c8b1588e412354bb5789da65c` was not imported.

## Change and controls

Both ordinary-node and landing-recovery prompts select `complete_input.grant.output_bytes`
under Temporal patch `attempt-granted-output-preflight-v1`. Histories lacking that marker
keep their ordinary command, and histories lacking the original preflight marker keep no command.
No grant means the declared ordinary limit is preserved, including a nondefault fixture value.
EpicInput, builder metadata, native output guards, schemas, deadlines and the manifest are unchanged.

Thirteen additive cases execute the production workflow attempt paths through serialized
AttemptContext capture and real serialized native output activities. They cover ordinary,
524288 and smaller finite grants, both legacy patch branches, and a valid large-output
baseline followed by the actual conflicting `diff_size_limit=524288` native refusal.
The existing complete diff/read/transport/capacity/replay/refusal cases run unchanged.
Transport responses and agent activity endpoints remain test fixtures, not real provider or builder acceptance.

## Observed command receipts

Full logs and JSON receipts are retained outside the judged patch in
`.cache/237-native-prompt-bootstrap/`. Table wall time is measured subprocess wall time,
including command startup. Failed runs retain their costs. Output lines below are copied from logs.

| Receipt | Actual exit | Wall seconds | Log SHA-256 |
| --- | --- | --- | --- |
| `fixture-error` | 1 | 2.251976 | `a7c0766709a2f1815adb331d0d91311412df8c1d33608a60b8767bbcbf5c0da0` |
| `red` | 1 | 1.008490 | `dc7d13313a19424df9e5ae50f5d02540da9d1cf6bc340e2f1dc51c98134e44c6` |
| `prompt-green` | 0 | 0.937159 | `1cc27153971356e61e27bbbee7623caffa9294a2cc13a60d63afa0e5d6699a03` |
| `preflight-before-checks` | 0 | 0.559532 | `9b0d8e420de941d791b0f16b5fc71ed35b50a4c6ef8867aded16a9b7a0863435` |
| `focused` | 0 | 8.686405 | `d8107bab4570b2fba476d3ba29f5020fcd36f1537c438fdae02f46f08c8e39d0` |
| `interpreter-replay` | 0 | 3.229373 | `88487d7a457f01841eb70afe7ad444f9713b939eb04fe2de0d9242ebf43025f7` |

`fixture-error` initially had an invalid task fixture lacking the required User Story phase heading.
That construction error was fixed before the meaningful red control; it is not a protection refusal.
The valid `red` run passed all eight ordinary/legacy cases and failed the five granted-prompt cases.
The production change then passed all thirteen new cases.

```text
uv run pytest -q tests/test_238_complete_review_input.py -k production_attempt_prompt_bound or granted_prompt_and_serialized_native_limit --tb=short
FAILED tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[granted-node]
FAILED tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[granted-recovery]
FAILED tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[finite-grant-node]
FAILED tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[finite-grant-recovery]
FAILED tests/test_238_complete_review_input.py::test_granted_prompt_and_serialized_native_limit_remain_separate
============ 5 failed, 8 passed, 43 deselected, 1 warning in 0.59s =============
actual exit: 1
```

```text
uv run pytest -q tests/test_238_complete_review_input.py -k production_attempt_prompt_bound or granted_prompt_and_serialized_native_limit --tb=short
================= 13 passed, 43 deselected, 1 warning in 0.50s =================
actual exit: 0
```

```text
uv run pytest -q tests/test_238_complete_review_input.py tests/test_verify_activities.py tests/test_verification_flow.py tests/test_temporal_payload_shape.py tests/test_runtime_root.py
======================= 315 passed, 2 warnings in 8.26s ========================
actual exit: 0
```

```text
uv run pytest -q tests/test_interpreter.py -k output_first_refusal_skips_gates_until_a_later_attempt_passes or checks_failed_syncs_reenqueues_and_increments_recovery or replay_032_fixtures_replay_green or replay_dispatches_nothing_twice
====================== 13 passed, 82 deselected in 2.79s =======================
actual exit: 0
```

The exact factory preflight ran before the focused checks (before this evidence file was added):

```text
ergane check output . --base-ref d107fdd83490cf9069e2ff16d468d35c2bbbacc9 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 13730
limit_bytes: 98304
actual exit: 0
```

The same pinned command is required again after the final evidence/commit; its full receipt
will remain in the ignored log directory so recording it cannot change the measured patch.

## Costs and required next boundary

The six recorded commands above consumed 16.672933 outer wall seconds
(one outer command at a time). This is a bounded command subtotal, not complete producer/child
CPU or monetary accounting. Setup, other inspection commands and final-return checks are not
in that subtotal. Model usage, child CPU and monetary cost are unknown here. No comparison
cell was consumed by these focused controls; the four historical consumed cells remain spent.
The staged reservation records 5.186512472283559 known historical measured hours and 0.25 hours
for bootstrap focused controls; this artifact does not rewrite or refund that ledger.

The unchanged deployed worker cannot use this candidate prompt repair. Required operator
receipt before another integration admission: qualify the exact narrow source/tree and inverse
against immediate rollback `99c59d0af0cf6fa5bd3bcfee729eea4f6beee0aa`, retain focused evidence,
drain owned work and pending reads, then verify the supported versioned deployment physical
checkout/tree, full revision, process identity and both queue registrations. Renew the
integration admission with that worker, final source/trio/scope, ordinary 98304 metadata,
and independently validated finite complete-input/provider grant. No running checkout was edited.
Full parallel/serial/native/Kimi/hosted qualification, genuine protected receipts and attestation
are pending their declared stages; no live CI activation, release or publication was performed.
