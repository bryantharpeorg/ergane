# Plan: Independent diff admission and judge evidence budgets

> **Re-refined 2026-10-14** against `ergane-buildout` at
> `bccc92699a63e95990eda45f2aa19a0d519a1634`. That revision carries D-076
> (#843), and D-077 with constitution 2.17.0 (#853). The Operator's rulings of
> 2026-10-14 are applied here:
>
> - the undeclared default stays at 98,304;
> - the early refusal is "before gates" where `diff_check` is declared first;
> - FR-006 is met by a committed fit check over synthetic windows, plus the
>   release canary;
> - the work is split into US1 admission and US2 evidence, with governance in
>   US2.
>
> Symbols govern; line numbers are hints. Reuse and extend the landed seams; add
> no second preflight and revert none of their regressions.

## Dispatch preconditions (Operator)

- **Order in the log is satisfied.** #843 has landed, so D-076 precedes D-077 on
  the base. The new decision takes the next free id after the highest
  `## D-0NN` on the assignment base: **D-078** as of 2026-10-14. The
  constitution moves to the next minor after the base's `**Version**` line:
  **2.18.0** as of 2026-10-14, from 2.17.0. The implementer reads both values
  from the base. The literals here are orientation, never authority.
- **Re-validate immediately before dispatch.** These files are hot:
  - `factory/verify/diffbounds.py`
  - `factory/verify/judge.py`
  - `factory/workgraph/workflow.py`
  - `tests/test_190_us3_governance.py`

  A landing between this review and dispatch can move every anchor below.
- **Scope is D-076's.** 225 is the 0.8 scope item beside the stability plan's
  R1–R7. Nothing here widens it.
- **US2 waits for US1's merge** (`depends_on_merged`). Both write
  `factory/verify/diffbounds.py`.

## What landed since the 2026-09-25 review

1. **D-060 (#682, `5e80014`).** `DIFF_INPUT_LIMIT` (`factory/verify/diffbounds.py:48`)
   is 96 KiB. `DIFF_REFUSAL_THRESHOLD` (`factory/verify/diffbounds.py:58`) is
   defined *as* that limit, so the undeclared refusal default is 98,304, and
   `_read_diff_refusal_bytes` floors any declaration at 98,304. Ergane declares
   `diff_refusal_bytes: 98304` (`ergane.yaml:50`). Per the Operator's ruling the
   value stays 98,304; US1 only removes the alias and the floor.
2. **D-062 (#709, `9730500`).** The scratch index is base-seeded
   (`factory/workgraph/worktree.py:1577` — `diff`), proven by
   `tests/test_worktree.py:732` — `test_diff_does_not_fabricate_deletion_for_tracked_file_newly_ignored`.
   Ergane declares `verify: [diff_check, gates, judge]` (`ergane.yaml:56`).
   `factory/workgraph/workflow.py:3602` — `EpicWorkflow._verify` runs the output
   check before `run_gates` and again after them. The implementer preflight is
   `factory/cli/check.py:84` — `output_check_command`, rendered into the prompt
   by `factory/workgraph/workflow.py:994` — `_output_preflight_command`. FR-003's
   scratch-index half and FR-004's "before gates" half are therefore already
   true for Ergane. US1 proves them at its own boundaries and changes neither.
3. **238 / D-066 (`4a1e53a`).** `factory/verify/judge.py:322` — `build_prompt`
   has a `complete_input` branch that measures with
   `factory/verify/diffbounds.py:224` — `complete_review_size` and refuses with
   `factory/verify/models.py:1585` — `CompleteInputRefused`. US2 reuses that
   measurement and that refusal type for the ordinary branch. It never routes
   an ordinary attempt through a grant.

## Source anchors at the reviewed revision

Measurement and limits:

- `DIFF_INPUT_LIMIT` (`factory/verify/diffbounds.py:48`), `DIFF_REFUSAL_THRESHOLD` (`factory/verify/diffbounds.py:58`), `OVERSIZE_FILES_NAMED` (`factory/verify/diffbounds.py:65`).
- `factory/verify/diffbounds.py:129` — `assembled`
- `factory/verify/diffbounds.py:151` — `abridgement`
- `factory/verify/diffbounds.py:174` — `size_refusal`
- `factory/verify/diffbounds.py:224` — `complete_review_size`
- `factory/verify/factory_yaml.py:906` — `_read_diff_refusal_bytes`
- `factory/verify/models.py:383` — `_default_diff_refusal_bytes`

Output check, record and readback (US1):

- `factory/verify/diffcheck.py:148` — `decide_passed`
- `factory/verify/diffcheck.py:180` — `check_output`
- `factory/verify/diffcheck.py:425` — `judge_input`
- `factory/verify/models.py:584` — `DiffSizeRefusal`
- `factory/verify/models.py:663` — `OutputCheck`
- `factory/verify/store.py:1215` — `_output_check_to_dict`
- `factory/verify/store.py:1329` — `_output_check_from_dict`
- `factory/cli/check.py:110` — `_render_output`

Judge prompt, refusal chain and descriptions (US2):

- `factory/verify/judge.py:322` — `build_prompt`
- `factory/verify/judge.py:450` — `_gate_blocks`
- `factory/verify/judge.py:514` — `prepare_diff`
- `factory/verify/judge.py:793` — `run_judge`
- `SYSTEM_PROMPT` (`factory/verify/judge.py:142`), `TRUNCATION_NOTICE` (`factory/verify/judge.py:255`), `MAX_OUTPUT_TOKENS` (`factory/verify/judge.py:113`).
- `factory/activities/verify_activities.py:508` — `_complete_output_check`
- `factory/activities/verify_activities.py:655` — `run_judge`
- `factory/workgraph/workflow.py:4147` — `EpicWorkflow._score`
- `factory/workgraph/workflow.py:2349` — `EpicWorkflow._reap_finished`
- `factory/workgraph/workflow.py:582` — `_failure_detail`
- `factory/spec/evidence.py:289` — `_JudgeEvidenceReport`

Judge declaration and capability surfaces (read, never written):

- `personas.yaml:338` is the `judge` entry: `ollama-cloud/kimi-k2.7-code`, `fallback: null`, and a comment forbidding `context_window`.
- `factory/discovery/llm_enrichment.py:52` — `enrich_aliases`
- `factory/discovery/llm_enrichment.py:216` — `_records_from_litellm`
- `factory/config.py:495` — `_optional_context_window`

Re-reviewed at `df73e47e` on 2026-10-15 (Operator, before dispatch), after
257, 256 US1 and 137 landed. Four of the files below changed, and their
hashes are updated. All of the changes are additive and outside this design:

- 137 gave `check_output` an optional `dispatched_spec_dir` and a third
  `HygieneViolation` shape (`dispatched spec: <dir>/`). `decide_passed`,
  `DiffSizeRefusal` and `OutputCheck`'s fields are unchanged.
- 257 changed `run_gates` (the gate-slot wait).
- 256 US1 and 137 changed landing code and `_verify`'s inputs.

The 13 anchors into those files were remapped through the diff, and validate
reports 0 refusals. D-078 and constitution 2.18.0 are still the next free
values. Since 137, this node's diff may not touch this spec's `spec.md`,
`plan.md` or `tasks.md`. Write evidence under `artifacts/` only.

Source identities (SHA-256 at the reviewed revision):

| Path | SHA-256 |
| --- | --- |
| `factory/verify/diffbounds.py` | `2388bd094e0b181a598c737648293b4b11bc22653cf2dfeff145055d6a05b13f` |
| `factory/verify/factory_yaml.py` | `1c395436cdf3977e0879d62450744187f84d7b08a8093a7bc7ff1b30047b2138` |
| `factory/verify/diffcheck.py` | `e036516107bdc38f30d689e65682b81ae5e19c3723f0349ac47386942da881d9` |
| `factory/verify/judge.py` | `b0e7501eed77c8215e30b3600006f4ba30168428d64868d3220773f442482a73` |
| `factory/verify/models.py` | `f458673a8102e07690bf1012e0785c93553e4e61b0c529a54b0f06d2a44cd32d` |
| `factory/verify/store.py` | `e9160032b39a6c633eda57d3600a625caaad9ae240019a0f756390386c204ec2` |
| `factory/cli/check.py` | `504dca7eb55a8d6e76aef5e49faa0d3d21c42cc072707a8064d89a8274214b58` |
| `factory/spec/evidence.py` | `9324debf55373d48e2574bf3c13ff73251b7a8b2d7b2e76e013e3fb68f5d4b0b` |
| `factory/workgraph/workflow.py` | `f456ee61791ca642437c48b8ec1a4298579400b541f4df0344bdf61febd4cbdf` |
| `factory/workgraph/worktree.py` | `72062d033ba250af4dca143e54c1acc984255c534ef681e290d9e64f1630199a` |
| `factory/activities/verify_activities.py` | `4735bce2eac487ab1c2f042bd3e9400ca7f08219998811b9eeb388af50db1a7f` |
| `ergane.yaml` | `65ab68ee760799730d2eda442db9c9b74b71382eda485f172badc52ae0826991` |
| `personas.yaml` | `aaccb428a84bccd60cd44e89de050e4e7274be081afc977bb56923b8983e28f3` |
| `.specify/memory/constitution.md` | `ec38f8c678172c7b92737a812018bf26b89df35271af84e6094b3e9b07c3aa1b` |
| `docs/decisions.md` | `05bbbe1338f40773b803c69ed39fd39b43a5464fd87333527d2b7c0bd5d6ac5d` |

The observed 219 candidate measured 71,083 assembled bytes. That included a
reproduced 5,581-byte false deletion from the empty scratch index, while its
four owned files were being reduced around the configured 65,536-byte refusal.
D-062 fixed the measurement and the late suite in 0.7. Committed 0.8
regressions keep that baseline and derive their own exact boundary payloads.

## US1 approach — admission

1. **Two named admission values in `factory/verify/diffbounds.py`.** A preferred
   size of 65,536 assembled bytes. `DIFF_REFUSAL_THRESHOLD` gets its own
   `96 * 1024` definition instead of `= DIFF_INPUT_LIMIT`, so moving a judge
   limit can never move the refusal default. Leave `DIFF_INPUT_LIMIT` and every
   judge-side name alone; the evidence limit is US2's.
2. **Parser.** `_read_diff_refusal_bytes` loses the `value < DIFF_INPUT_LIMIT`
   floor. Keep the type rung (bool and null still refuse), turn the `_min` rung
   into "must be positive", and keep the default read from
   `DIFF_REFUSAL_THRESHOLD`. Undeclared manifests and Ergane both resolve to
   98,304.
3. **Preferred warning.** In `diffcheck.check_output`, take the same
   `judge_input` patch and the same `assembled` sections. When the total is
   above the preferred size and the diff is not refused, record a durable
   warning carrying:
   - the total bytes;
   - the preferred bytes;
   - at most `OVERSIZE_FILES_NAMED` largest files.

   `decide_passed` never reads it. It is an optional `OutputCheck` field
   defaulting to `None`. A new warning record with required measured fields
   needs an allowlist entry in `tests/test_temporal_payload_shape.py`; never
   default a measurement. Encode and decode it explicitly in `store.py`, where
   an absent key reads as "no warning". `_render_output` prints it, and the
   exit status is unchanged.
4. **Early refusal is already wired; prove it, do not rebuild it.** Ergane's
   declared order makes `_verify` run `check_output` before `run_gates`. The
   refusal is that same check at the ceiling pinned in
   `EpicInput.diff_refusal_bytes`. Add no preflight, activity or workflow edit.
   The committed control drives the real `_verify` with the real `check_output`
   activity over real bytes and counts activity calls, using the harness in
   `tests/test_238_complete_review_input.py:367` — `test_workflow_serialized_boundaries_and_unavailable_cannot_pass`.
   Gates-first repositories keep their declared order (D-062).
5. **US1 descriptions** are the warning in `ergane check output`, the warning's
   record docstrings, and the corrected `DIFF_REFUSAL_THRESHOLD` comment. The
   `spec validate` report's judge clause stays as it is until US2, because it
   remains true until the judge stops abridging.

## US2 approach — evidence and governance

1. **Complete judge evidence.** Add the 131,072-byte judge evidence limit to
   `diffbounds.py`, beside US1's names. Factor the measurement
   `complete_review_size` already performs into one helper: `assembled(diff)`
   plus each gate block's UTF-8 bytes plus one separator. Both prompt branches
   call it, so there is no third formula. In `build_prompt`'s ordinary branch
   (`complete_input is None`):
   - if the total is above 131,072, raise
     `CompleteInputRefused(..., kind="INCOMPLETE_REVIEW_INPUT")`, naming the
     diff, gate, total and limit bytes;
   - otherwise pass the diff through whole, with `truncated_input` false.

   The `complete_input` branch keeps its behaviour and messages byte-for-byte.
   `DIFF_INPUT_LIMIT` keeps its 96 KiB value as the default of the legacy
   `prepare_diff` and `abridgement` helpers, because `tests/test_judge.py`,
   `SYSTEM_PROMPT` and the 002 judge contract pin it. Correct its comment.
2. **The overflow outcome reuses the landed chain.** No new status, receipt or
   verdict field is needed:
   - `judge.run_judge` builds the prompt before any transport;
   - the activity's `except CompleteInputRefused` raises a non-retryable
     `ApplicationError` of that kind;
   - `_score` turns only `JUDGE_UNAVAILABLE` into an UNAVAILABLE verdict and
     re-raises everything else;
   - `_reap_finished` ends the node KILLED with `_failure_detail`'s innermost
     message.

   Admitted 98,304-byte diffs cannot reach this path, because a passing gate
   block carries no output tail. The path exists for repositories that declare
   a ceiling near or above 131,072, and for direct callers.
3. **Route-preserving model fit (FR-006 per the Operator's ruling).** Add a pure
   function in `judge.py`. It takes an assembled `JudgePrompt` and a declared
   input window in tokens (`int` or `None`). It refuses unless the UTF-8 bytes
   of every message, plus a stated chat-template allowance, plus
   `MAX_OUTPUT_TOKENS`, fit the window. Bytes serve as a sound upper bound on
   byte-level BPE tokens, never as an estimated ratio. It is wired into
   nothing.

   Committed tests build the maximum prompt through the real `build_prompt`:
   a 98,304-byte assembled diff, complete gate evidence, and the largest
   criteria set the production parser renders from the base corpus. They show:
   - a sufficient synthetic window is accepted;
   - `None` and an insufficient window refuse;
   - the `judge` entry in `personas.yaml` is byte-identical.

   The real window is the Operator's release canary, outside acceptance.
4. **Truthful descriptions.** `factory/spec/evidence.py` tells every
   `spec validate` reader "Abridged for the judge above 98304 bytes". Replace
   that clause, and the JSON `diff` block's `abridged_above_bytes`, with the
   judge evidence limit; `refused_above_bytes` stays as it is. Regenerate the
   four `tests/golden/spec_validate` captures in the same commit. Leave
   `check_output`'s `abridgement` record on `DIFF_INPUT_LIMIT`: it decides
   nothing, and re-pointing it ripples into
   `tests/test_092_abridged_is_recorded.py`.
5. **Governance, atomically with the evidence change.** Append the next free
   decision (D-078 as of 2026-10-14) to `docs/decisions.md`. It:
   - supersedes D-060's coupling while keeping the 98,304 value for undeclared
     repositories and for Ergane;
   - leaves D-062, D-066–D-068 and the D-066 grant path intact;
   - states that landing is not activation.

   Amend Principle VIII in `.specify/memory/constitution.md` to the next minor
   version (2.18.0 as of 2026-10-14). Keep every D-062 phrase that
   `tests/test_190_us3_governance.py:106` — `test_d062_makes_size_a_safeguard_and_keeps_225s_broader_scope_at_08`
   requires. Move the version pin in
   `tests/test_190_us3_governance.py:48` — `test_d057_appends_after_d056_and_keeps_the_private_cell_closed`
   from 2.17.0 to the new version. Add one test that the new entry follows the
   base's last entry and states the three limits in both documents.

## Measured ripple inventory

Method:

1. Export `f37725cf` to a scratch tree. Between it and the reviewed revision
   only governance, spec and planning files differ, and none of them is in
   this inventory except the governance test's version pin.
2. Apply the combined mutation:
   - `DIFF_REFUSAL_THRESHOLD = 96 * 1024` by its own definition;
   - the parser floor removed;
   - a preferred warning populated on `OutputCheck`;
   - an ordinary `build_prompt` that refuses above 128 KiB evidence.
3. Run the 64 test files that reference the constants, `build_prompt`,
   `check_output` or the goldens, before and after the mutation.
4. Rerun every file whose result was environmental one at a time, on the
   baseline and the mutation alike, with an on-disk `TMPDIR`.

Exactly 13 tests newly fail. Each is an assertion of the coupling or the
abridging behaviour this spec removes. Replace each assertion; delete none.

US1 (admission):

- `tests/test_092_manifest_threshold.py:340` — `test_a_threshold_below_the_attention_budget_is_accepted` (renamed from `…_is_refused_naming_both` by US1, `dfab669b`). The floor is gone. Assert that a declared ceiling below the judge limit is accepted and a nonpositive one refuses.

US2 (evidence):

- `tests/test_092_two_limits.py:179` — `test_a_diff_between_the_two_limits_reaches_the_judge_abridged`
- `tests/test_116_judge_sees_gates.py:385` — `test_the_gate_section_is_spent_from_the_diffs_own_allowance` and `tests/test_116_judge_sees_gates.py:406` — `test_the_gate_section_and_the_diff_together_stay_under_the_input_limit`
- `tests/test_diff_size.py:245` — `test_an_oversized_diff_is_refused_before_the_judge_is_asked` and `tests/test_diff_size.py:333` — `test_with_the_size_check_disabled_the_diff_reaches_the_judge_truncated`
- `tests/test_judge.py:834` — `test_an_oversized_diff_is_capped_and_flagged`, `tests/test_judge.py:844` — `test_truncation_is_disclosed_before_the_diff_begins`, `tests/test_judge.py:905` — `test_criteria_are_never_truncated_no_matter_the_diff`, `tests/test_judge.py:1221` — `test_a_truncated_diff_is_flagged_on_the_verdict`. Assert truncation on `prepare_diff` and refusal on `build_prompt`.
- `tests/test_237_complete_review_input.py:54` — `test_full_237_criteria_and_multibyte_patch_reach_the_same_reader` and `tests/test_238_complete_review_input.py:207` — `test_complete_prompt_and_actual_transport`. The ordinary-branch control expects refusal; leave the grant assertions alone.
- Not exercised by the mutation, but it follows from item 4: `tests/test_102_judge_evidence_report.py`, `tests/test_133_us8_evidence_report_relocation.py` and the four `tests/golden/spec_validate` captures.

Unaffected because the default keeps its value: every 98304 literal (`test_238`, `test_interpreter`, `test_121`), `tests/test_195_us5_scorer_boundary.py`, and both tests that assert `DIFF_REFUSAL_THRESHOLD == DIFF_INPUT_LIMIT` by value (`tests/test_092_two_limits.py:242` — `test_at_default_configuration_nothing_moved`, `tests/test_092_manifest_threshold.py:293` — `test_an_undeclared_threshold_refuses_where_it_refuses_today`). No `OutputCheck` equality test sits between 65,536 and 98,304, so the warning field moved nothing.

Environmental and identical on baseline and mutation in the scratch tree, so not ripple: `test_killed_node_leaves_a_resettable_epic` (6), `test_epic_escalation_child` (4), `test_ergane_build` (4, test-server timeouts), `test_external_completion` (6), `test_233_activation_stage_regression` (22), `test_237_combined_pipeline` (5). The targeted `test_interpreter` output-first and recovery tests fail identically on both, because the scripted worker does not register `resolve_allowance_owner` in that shell. `test_workgraph_sweep` passes on rerun.

## Sizing (pre-dispatch, D-062)

| Story | Source | Rippled tests and goldens | New tests | Governance | Evidence | Raw estimate | After ~16% bias |
| --- | --- | --- | --- | --- | --- | --- | --- |
| US1 | ~7–8 KB | ~2 KB | ~10–12 KB | — | ~2.5 KB | **22–28 KB** (34–43% of 65,536) | ~19–24 KB |
| US2 | ~5 KB plus ~1 KB report | ~13 KB | ~8–10 KB | ~5.5 KB | ~2.5 KB | **33–40 KB** (50–61% of 65,536) | ~28–34 KB |

Both stories fit comfortably. If a pre-suite `ergane check output` reports a
story materially above 45 KB, stop and return for decomposition. Do not prune
tests, controls or prose (D-062 rule 3).

> **Ruling and prior attempt, 2026-10-15 (US2).** US2's first build, base
> `17148c14`, measured 56,333 bytes, and 60,320 with evidence, and stopped
> at this rule. Bryan ruled at 1:50 PM CT: continue at the measured scope,
> with no decomposition and nothing trimmed. The protected rule is still
> D-062 rule 3. 60,320 is under `DIFF_PREFERRED_BYTES` (64 KiB, from US1)
> and well under the 96 KiB refusal. If the final assembled output passes
> 64 KiB, stop and ask again. That build is on `origin` at `f3d855c6`,
> branch `operator/225-us2-attempt1`. Start from `820de3e` (the checkpointed
> US2 work); `f3d855c` is the salvage record. Treat it as a draft, and
> produce your evidence fresh. Do not edit
> `scripts/ci_evidence/hosted-timings.json`. The Operator refreshed it
> separately after it made 251's 780 s bound fail.

## Owned writes and exclusions

US1 writes:

- `factory/verify/diffbounds.py`
- `factory/verify/factory_yaml.py`
- `factory/verify/models.py`
- `factory/verify/diffcheck.py`
- `factory/verify/store.py`
- `factory/cli/check.py`
- `tests/test_225_us1_admission.py`
- `tests/test_092_manifest_threshold.py`
- `tests/test_temporal_payload_shape.py`
- `specs/225-independent-diff-and-judge-budgets/artifacts/us1-evidence.md`

US2 writes:

- `factory/verify/diffbounds.py`
- `factory/verify/judge.py`
- `factory/spec/evidence.py`
- the four `tests/golden/spec_validate` captures
- the US2 tests in the ripple inventory
- `tests/test_102_judge_evidence_report.py`
- `tests/test_133_us8_evidence_report_relocation.py`
- `.specify/memory/constitution.md`
- `docs/decisions.md`
- `tests/test_190_us3_governance.py`
- `tests/test_225_us2_evidence.py`
- `specs/225-independent-diff-and-judge-budgets/artifacts/us2-evidence.md`

Shared: `factory/verify/diffbounds.py` only. The stories touch disjoint
functions there, and the `depends_on_merged` edge stays.

Not written by either story:

- `factory/workgraph/workflow.py`, `factory/activities/verify_activities.py`,
  `factory/workgraph/worktree.py` and `tests/test_worktree.py`. D-062 delivered
  these.
- `ergane.yaml`. A node edit fails `tests/test_121_manifest_is_not_a_fixture.py:472` — `test_this_repositorys_node_worktree_agrees_with_the_landing_branch`.
  Refreshing its stopgap comment is Operator work at activation.
- `personas.yaml`.

Excluded: model, persona or route changes; a new judge invocation; a second
diff assembly; file-type or directory exemptions; generated-file discounts; a
new service or dependency; a declared judge context window; release-DAG edits;
active workflow changes; edits to the D-066 grant admission; edits to
`factory/discovery/`; unrelated test cleanup; and instructions to compress
readable code.

## Development and independent checks

US1 builds its boundary matrix with `tests/test_092_two_limits.py:112` — `sized_diff`
for pure measurement, and with `tests/test_diff_size.py`'s `write`, `commit`,
`base_of` and `payload` for the real reader. It includes an untracked file, and
a base-tracked file matched by a new ignore rule that stays out of the patch.

US1 development command:

`uv run pytest -q tests/test_225_us1_admission.py tests/test_092_manifest_threshold.py tests/test_092_two_limits.py tests/test_092_abridged_is_recorded.py tests/test_diff_size.py tests/test_worktree.py tests/test_output_preflight.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py tests/test_121_manifest_is_not_a_fixture.py tests/test_238_complete_review_input.py`

US2 development command:

`uv run pytest -q tests/test_225_us2_evidence.py tests/test_092_two_limits.py tests/test_116_judge_sees_gates.py tests/test_diff_size.py tests/test_judge.py tests/test_237_complete_review_input.py tests/test_238_complete_review_input.py tests/test_190_us3_governance.py tests/test_final_sweep.py tests/test_102_judge_evidence_report.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us8_evidence_report_relocation.py tests/test_237_combined_pipeline.py`

Each story runs `ergane check output` with its dispatch-pinned arguments before
the complete suite and again before return, then the complete declared gate. It
records bounded evidence in its own `artifacts/usN-evidence.md`. Raw logs stay
outside the diff.

## Named traps

- **Raw patch bytes are not assembled bytes.** Headers and the always-complete
  file listing count. Every threshold assertion uses `assembled` over the
  scratch-index output.
- **Untracked work is still work.** Use the existing staged scratch index. A
  committed-only `git diff` makes the early check and the judge disagree.
- **The seeded index has landed; keep it.** Preserve `tests/test_worktree.py:732` — `test_diff_does_not_fabricate_deletion_for_tracked_file_newly_ignored`
  and do not re-implement it.
- **The default keeps its value and loses its alias (ruling 1).** The
  undeclared refusal stays 98,304, now defined on its own line. Do not lower it,
  and do not let the 131,072 evidence limit or `DIFF_INPUT_LIMIT` move it. The
  two tests asserting `DIFF_REFUSAL_THRESHOLD == DIFF_INPUT_LIMIT` pass by
  value. Preserve them.
- **The corpus test cannot see Ergane.** `tests/test_092_manifest_threshold.py:246` — `test_every_manifest_in_the_corpus_loads_exactly_as_it_does_today`
  keys results by file name, so a fixture named `ergane.yaml` overwrites the
  root manifest's value. Prove 98,304 by loading the root manifest directly.
- **A warning is not a refusal.** 65,537 through the applicable ceiling
  continues through gates and judge while keeping an actionable notice.
- **Early means before cost, through the declared order (ruling 2).** An
  oversize Ergane attempt starts zero gate and judge activities because
  `diff_check` precedes `gates`. A second preflight is out of scope.
  Gates-first repositories keep their order.
- **Complete means complete.** No full-review PASS may carry an abridged diff or
  gate section. Overflow is a named deterministic outcome before transport.
- **UNAVAILABLE is a PASS path.** `compose_result` lets an UNAVAILABLE judge
  through behind green gates. The overflow must never raise or map to
  `JUDGE_UNAVAILABLE`. A `judge_outcome: UNAVAILABLE` on any 225 control is a
  red flag; read the diff.
- **The component cannot spell a cap.** `tests/test_final_sweep.py:627` — `test_the_component_cannot_even_spell_a_cap`
  word-splits identifiers and string values under `factory/`. `budget`, `cap`,
  `exceed`, `exceeded`, `quota` and `enforce` fail it. Name the values
  `*_LIMIT` or `*_BYTES` and keep those words out of messages; docstrings and
  comments are exempt.
- **A boundary record needs a default or an allowlist entry.** `OutputCheck`
  crosses the workflow boundary, and `store.py` encodes it field by field. A
  field missing from the codec silently disappears from the durable row.
- **The D-066 grant path is not yours.** `factory/activities/verify_activities.py:508` — `_complete_output_check`
  compares `diff_size_limit` with `DIFF_REFUSAL_THRESHOLD`. Because the value
  stays 98,304, its behaviour is unchanged. Leave it and its tests' grant
  assertions byte-for-byte.
- **The manifest is not a fixture.** Any `ergane.yaml` edit in a node worktree
  fails `test_121`.
- **Model fit is route preserving, and no window is declared (ruling 3).** The
  judge persona forbids `context_window`, and the gateway entry for the judge
  alias declares no input window. `EnrichmentRecord.context_window` prefers
  LiteLLM's `max_tokens`, which can be an output limit. Measure against an
  explicit window argument with synthetic windows, and refuse `None`. Never
  solve a fit defect by changing model, route, fallback or persona.
  `MAX_OUTPUT_TOKENS` stays global.
- **The split has a direction (ruling 4).** US1 touches no judge code, evidence
  report or governance file. US2 starts from a base that contains US1. It adds
  its limit beside US1's names and changes neither of them. Governance lands
  only with US2, the landing that makes the evidence limit effective.
- **This story half-covers a finding; do not declare it fixed.**
  `verify/eject-mode-judging-bypasses-the-deterministic-size-refusal` judges
  without the output check. After US2 that path is judged whole or refused, but
  it still bypasses the repository ceiling. Add no `fixes:` entry.
- **Governance ids are claimed at dispatch.** Read the highest decision id and
  the constitution version from the assignment base. `decisions.md` is
  append-only, and `tests/test_237_combined_pipeline.py` checks that its landed
  prefix is byte-identical.
- **Goldens move once, in US2.** Only the judge clause and its JSON key change.
  The "refused unjudged above 98304" figure is unchanged.
- **The limits are guardrails, not formatting goals.** Keep readable code,
  tests and evidence. Add no exemptions and no cosmetic-shrinking guidance.
- **Activation is not landing.** `OutputCheck` gains a field on the workflow
  boundary, so each landed story stays inactive until the Operator proves an
  empty floor and performs the supported exact-revision refresh.

## Refinement Record

```yaml
version: 1
reviewed_revision: bccc92699a63e95990eda45f2aa19a0d519a1634
stories:
  US1:
    tests:
    - path: tests/test_225_us1_admission.py
      status: new
      disposition: add
      assertion: Undeclared and Ergane manifests resolve to 98,304 with no floor; exact 65,536, 65,537, 98,304 and 98,305 assembled boundaries through the production reader with untracked files and an unchanged ignored base-tracked path; 98,305 starts zero gate, diff-read and judge activities under the declared output-first order while 98,304 warns and proceeds; the warning prints, round-trips through the store and never decides a verdict.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md US1
    - path: tests/test_092_manifest_threshold.py
      status: existing
      disposition: replace
      assertion: Strict integer parsing and manifest threading are kept, and the undeclared default still refuses above 98,304; a declared ceiling below the judge's input limit is now accepted while nonpositive values still refuse by rule name.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-001
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: replace
      assertion: Every boundary field still has a default or an allowlist entry, and the new warning record's measured fields are allowlisted rather than defaulted to fabricated values.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-004
    - path: tests/test_092_two_limits.py
      status: existing
      disposition: preserve
      assertion: One assembled measurement still drives refusal and the legacy abridger, and the default refusal still equals 98,304 at the boundary.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-002
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: The base-seeded scratch index keeps an unchanged base-tracked file matched by a new ignore rule out of the patch while real changes and untracked files appear.
      decision: docs/decisions.md D-062
    - path: tests/test_output_preflight.py
      status: existing
      disposition: preserve
      assertion: ergane check output still returns the production measurement and names oversize and hygiene refusals with the pinned inputs.
      decision: docs/decisions.md D-062
    - path: tests/test_diff_size.py
      status: existing
      disposition: preserve
      assertion: A default refusal still names its total, the 98,304 limit and the biggest files, and a small passing check is byte-identical apart from no warning.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-002
    - path: tests/test_092_abridged_is_recorded.py
      status: existing
      disposition: preserve
      assertion: The abridgement record is still measured against DIFF_INPUT_LIMIT on every weighed diff, and absent rows still read as nobody measured.
      decision: docs/decisions.md D-062
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: Old payloads still default to 98,304 and the D-066 grant admission, binding and capacity checks are unchanged.
      decision: docs/decisions.md D-066
    - path: tests/test_121_manifest_is_not_a_fixture.py
      status: existing
      disposition: preserve
      assertion: The node worktree manifest still equals the landing branch copy plus only the named approved deltas, because no story edits ergane.yaml.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-002
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No module under factory/ spells enforcement vocabulary in code identifiers or string values after the preferred value and warning are added.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - The undeclared and Ergane refusal ceilings stay at 98,304 bytes, Ergane's D-062 output-first order with the post-gate recheck is unchanged, and ergane check output keeps its pinned inputs and exit semantics.
    - Canonical assembled measurement, base-seeded scratch-index inclusion of untracked files, preservation of unchanged base-tracked paths, hygiene checks and bounded largest-file reporting remain authoritative.
    - Judge prompt assembly, DIFF_INPUT_LIMIT, the abridgement record, gate commands, the verdict truth table, retry counts and the judge route are untouched by this story.
    - Historical verification rows remain readable, with an absent warning decoding as no warning.
    checks:
      development:
      - uv run pytest -q tests/test_225_us1_admission.py tests/test_092_manifest_threshold.py tests/test_092_two_limits.py tests/test_092_abridged_is_recorded.py tests/test_diff_size.py tests/test_worktree.py tests/test_output_preflight.py tests/test_temporal_payload_shape.py tests/test_final_sweep.py tests/test_121_manifest_is_not_a_fixture.py tests/test_238_complete_review_input.py
      - uv run ergane check output . --base-ref <pinned base> --write-scope worktree --diff-size-limit 98304
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: the Operator, for 0.8 under D-076'
      - Exact-head and native merge-group gates, exact landed content and a fresh empty-floor exact-revision worker refresh before later dispatches.
    writes:
    - factory/verify/diffbounds.py
    - factory/verify/factory_yaml.py
    - factory/verify/models.py
    - factory/verify/diffcheck.py
    - factory/verify/store.py
    - factory/cli/check.py
    - tests/test_225_us1_admission.py
    - tests/test_092_manifest_threshold.py
    - tests/test_temporal_payload_shape.py
    - specs/225-independent-diff-and-judge-budgets/artifacts/us1-evidence.md
    # Retired 2026-10-15 (Operator): the merge_order entry with US2 on
    # factory/verify/diffbounds.py. US1 landed at dfab669b (#880), so the order it
    # protected has happened. A delta re-dispatch of US2 carries US1 in
    # satisfied_stories with no edge, and build start's contention check does not
    # consult satisfied_stories. Finding:
    # spec/refinement-contention-check-ignores-satisfied-stories-so-a-delta-redispatch-is-refused.
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_225_us2_evidence.py
      status: new
      disposition: add
      assertion: A 98,304-byte assembled diff and complete gate evidence reach build_prompt whole within the 131,072-byte evidence limit; exactly 131,072 assembles and 131,073 raises before transport as a non-retryable error that is not JUDGE_UNAVAILABLE and composes to no PASS; the fit check accepts a sufficient synthetic window, refuses unknown and insufficient ones, and leaves the judge persona byte-identical.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md US2
    - path: tests/test_092_two_limits.py
      status: existing
      disposition: replace
      assertion: A diff above the legacy abridger default is no longer judged abridged through build_prompt; the abridger itself still abridges for direct callers on the same measurement.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_116_judge_sees_gates.py
      status: existing
      disposition: replace
      assertion: The gate section and the diff are both carried whole within the 131,072-byte evidence limit instead of the gate section being spent by abridging the diff.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_diff_size.py
      status: existing
      disposition: replace
      assertion: The oversize and disabled-check controls show an over-limit diff refused by the prompt builder rather than judged truncated, while the output-check refusal assertions are unchanged.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_judge.py
      status: existing
      disposition: replace
      assertion: Truncation disclosure is asserted on prepare_diff for direct callers while build_prompt refuses over-limit evidence; the 96 KiB DIFF_INPUT_LIMIT, prompt and contract pins are unchanged.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_237_complete_review_input.py
      status: existing
      disposition: replace
      assertion: The ordinary branch over the large 237 patch raises an explicit refusal instead of returning a truncated prompt; every complete-input grant assertion is unchanged.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: replace
      assertion: The ordinary-branch control expects refusal rather than truncation; grant admission, binding, capacity and default-value assertions are unchanged.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_102_judge_evidence_report.py
      status: existing
      disposition: replace
      assertion: The validate report's diff block states the judge evidence limit instead of an abridgement size, and the refusal figure is unchanged.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_133_us8_evidence_report_relocation.py
      status: existing
      disposition: replace
      assertion: The relocated report type's as_dict diff block carries the judge evidence limit and the unchanged refusal ceiling.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_133_us1_typed_report_and_golden_captures.py
      status: existing
      disposition: preserve
      assertion: The validate output still matches its committed goldens byte for byte, with the goldens regenerated in the same commit.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-005
    - path: tests/test_190_us3_governance.py
      status: existing
      disposition: replace
      assertion: Every prior governance assertion is kept; the version pin moves from the base value to the next minor, and a new test proves the next decision follows the last base entry and states the independent preferred, hard and complete-evidence limits.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-008
    - path: tests/test_237_combined_pipeline.py
      status: existing
      disposition: preserve
      assertion: The landed decision-log prefix stays byte-identical and the new entry is appended after it.
      decision: specs/225-independent-diff-and-judge-budgets/spec.md FR-008
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No module under factory/ spells enforcement vocabulary in code identifiers or string values after the evidence limit, refusal message and fit check are added.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - US1's preferred value, refusal default and warning are unchanged by this story.
    - The D-066 complete-input grant branch, its admission checks and its messages are unchanged byte for byte.
    - Gate commands, the verdict truth table, the judge parser, retry counts, the judge model alias, route and fallback, and the merge-queue process are unchanged.
    - prepare_diff still abridges with disclosure for direct callers, and DIFF_INPUT_LIMIT keeps its 96 KiB value.
    - Every landed decision and constitution history line stays byte-identical; only an appended entry and the amended Principle VIII text and version change.
    checks:
      development:
      - uv run pytest -q tests/test_225_us2_evidence.py tests/test_092_two_limits.py tests/test_116_judge_sees_gates.py tests/test_diff_size.py tests/test_judge.py tests/test_237_complete_review_input.py tests/test_238_complete_review_input.py tests/test_190_us3_governance.py tests/test_final_sweep.py tests/test_102_judge_evidence_report.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us8_evidence_report_relocation.py tests/test_237_combined_pipeline.py
      - uv run ergane check output . --base-ref <pinned base> --write-scope worktree --diff-size-limit 98304
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: the Operator, for 0.8 under D-076'
      - Exact-head and native merge-group gates, exact landed content, a real current-model maximum-prompt canary, the ergane.yaml comment refresh and a fresh empty-floor exact-revision worker refresh before later dispatches.
    writes:
    - factory/verify/diffbounds.py
    - factory/verify/judge.py
    - factory/spec/evidence.py
    - tests/golden/spec_validate/clean/json.txt
    - tests/golden/spec_validate/clean/stdout.txt
    - tests/golden/spec_validate/defective/json.txt
    - tests/golden/spec_validate/defective/stdout.txt
    - tests/test_092_two_limits.py
    - tests/test_116_judge_sees_gates.py
    - tests/test_diff_size.py
    - tests/test_judge.py
    - tests/test_237_complete_review_input.py
    - tests/test_238_complete_review_input.py
    - tests/test_102_judge_evidence_report.py
    - tests/test_133_us8_evidence_report_relocation.py
    - .specify/memory/constitution.md
    - docs/decisions.md
    - tests/test_190_us3_governance.py
    - tests/test_225_us2_evidence.py
    - specs/225-independent-diff-and-judge-budgets/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
```
