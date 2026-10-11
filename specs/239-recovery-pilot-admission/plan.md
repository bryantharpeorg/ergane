# Plan: prospective recovery-pilot preparation

## Frozen source and authority

Recovery runtime: b2d5368624ed8cd782a2c34bff564e34f760f4de. US2 refinement reviewed against genuinely accepted US1 landing eb3b8d480ed036d95e1d9a042398094255ba154d; prior factory-produced US2 source is archived at79cba7b47ebe0d56de0cfb81626444c53b713747. US1 is already accepted; this revision changes only unlanded US2 planning. The Operator must stage a fresh immutable next-run projection without overwriting the earlier sealed corpus or its receipts. The graph declares the canonical target. Authored trios and input-manifest.json sit beneath that target's read-only .operator-pilot/inputs root. The user selected the ten maintained scopes; existing recovery-through-pilot approval and its stop conditions remain. The general roadmap is paused. Existing recovery237/US2 admits the eleven trios and truthful corpus metadata first. This feature then runs prospective US1 followed by serial-profile US2, each after genuine predecessor landing and refreshed native per-run admission.

Current owners:

- `tests/test_218_profile_validator.py:62` — `test_scenario_1_profile_names_named_work_and_actual_identity`
- `scripts/ci_evidence/pilot_preflight.py:485` — `authorize`
- `scripts/ci_evidence/pilot_preflight.py:218` — `_validate_authority`
- `scripts/ci_evidence/pilot_preflight.py:1570` — `evaluate_window`
- `scripts/ci_evidence/prepare_activation.py:120` — `prepare`
- `tests/test_237_combined_pipeline.py:227` — `test_successor_template_and_live_owners`

- `scripts/ci_evidence/qualification_pair.py:84` — `audit_serial`
- `scripts/ci_evidence/qualification_pair.py:149` — `audit_native`
- `scripts/ci_evidence/qualification_pair.py:234` — `admit`
- `scripts/ci_evidence/partition.py:275` — `collect_inventory`
- `scripts/ci_evidence/record_serial.py:91` — `bind_identity`
- `factory/verify/criteria.py:450` — `load_criteria`
- `factory/verify/diffcheck.py:377` — `judge_input`
- `factory/verify/judge.py:322` — `build_prompt`
- `factory/verify/git_evidence.py:45` — `_tree_or_commit`

## US1 design: freeze prospective identities and bind genuine later observations

Add a small closed/versioned prospective receipt and explicit binding interface beside the current pilot_preflight contract. Keep existing schema1/2 validators and final thresholds unchanged. The original reviewed authority freezes story fingerprints, source, target, cohort mapping, applicable exact activation/inverse review and finite attempt/start/expiry limits before first assignment. Later evidence is append-only and binds actual assignment/run/attempt/PR/head identities. Failed, unbound and unfinished attempts remain facts and consume their real allowance. Do not derive authority from candidate-controlled fields or manufacture PR numbers. A derived schema2 real-PR authority can exist only from complete matching bindings and must retain the prospective receipt digest; final evaluation cannot substitute members or renew authority. New schemas must be closed and bounded; no database, Temporal workflow or network/provider call is needed. Use safe actual Git fixtures and an explicit injectable clock. The existing authorize refusal is a legitimate contract, not a reason to bypass it.

**Writes for US1**:
- `scripts/ci_evidence/pilot_preflight.py`
- `tests/test_239_prospective_pilot.py` (new)
- `docs/ci/activation-policy.md` (append a clearly scoped prospective contract; historical policy stays)
- `specs/239-recovery-pilot-admission/artifacts/us1-evidence.md` (new)

## US2 design: qualified comparison profiles on corrected source

Keep the current live parallel workflow unchanged during implementation. Add an explicit inert serial comparison template/profile and review generator support on the corrected source. Preserve the complete inventory and every test; do not restore old worker code or obsolete owner controls. Extend owner qualification so canonical serial and parallel profiles are each checked against independently defined complete contracts, with substitution and failure controls for both. Existing parallel-specific assertions remain meaningful against the parallel profile. Merely weakening the current live-owner equality assertion is forbidden. Preparation emits exact workflow/profile forward/inverse hashes and inert review bound to the prospective cohort; no automatic activation. Qualified live serial and return-to-parallel changes later use normal protected delivery and the preserved exact pilot grant. Local/native parallel verification and independent Kimi remain unchanged; this comparison isolates hosted scheduling. Update the source-bound review/pilot protection vocabulary only as required for these explicit profiles, preserving historical schema controls. No new dependency, runtime, resource ceiling, selector byte or test-cadence reduction.

**Writes for US2**:
- `scripts/ci_evidence/prepare_activation.py`
- `scripts/ci_evidence/pilot_preflight.py`
- `scripts/ci_evidence/record_serial.py` (existing CLI; change only if a demonstrated production need remains)
- `scripts/ci_evidence/qualification_pair.py` (add a closed current-recovery admission; preserve the historical contract)
- `tests/test_237_qualification_pair.py` (retain all historical IDs and meaningful controls)
- `docs/ci/pilot-serial-template.yml` (new inert material)
- `docs/ci/activation-policy.md` (append exact comparison contract)
- `tests/test_239_serial_comparison.py` (new)
- `tests/test_237_combined_pipeline.py` (preserve original meaningful parallel assertions and add explicit serial ownership controls)
- `specs/239-recovery-pilot-admission/artifacts/us2-evidence.md` (new)

**Development**: the actual validator and existing corpus profile test for US1; the named new regression files plus all existing affected pilot/activation controls for US1/US2.
**Handoff**: unchanged `declared_gates`; all source slices stay comfortably below ordinary98304.
**Independent**: unchanged `declared_pipeline` and genuine independent Kimi; protected PR/native merge-group/push and factual attestation remain.

## Named traps

- **Planning is useful prerequisite work, not a matched landing**: none of these prerequisite slices supplies one of the five ordinary pilot pairs.
- **Actual PRs do not exist before assignment**: keep frozen prospective story identities and later actual PR observations distinct; never put strings or placeholders into real-PR fields.
- **Serial workflow alone is not a qualified inverse**: the retained current owner control actually refuses the old workflow. Preserve the parallel contract while explicitly proving a complete serial profile; a test waiver is not qualification.
- **Corrected code stays corrected**: comparison arms differ in hosted scheduling, not historical product defects, model routing, inventory or omitted tests.
- **Clock starts with admitted work**: seal exact start/expiry together before assignment; do not spend the48h window retroactively from the earlier grant or silently extend it.
- **Timeout is not a performance diagnosis**: preserve earlier assertion failures separately from resource/time containment (memory lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures only**: use isolated temporary roots, fake transports and before/after identities; never scan or delete ambient host state (memory lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown is not success**: retain unavailable identity, usage, response and failed outcomes; a focused check does not establish full acceptance.
- **Comfortable patch size**: measure the factory's actual assembled output against the same frozen base before expensive gates and before return. Ordinary98304 and complete independent review remain; reopen refinement if the coherent slice no longer fits comfortably.

## Prospective source-chain trap

The factory fetches the real landing head for each story. Freeze the corrected initial cohort root and exact allowed advancement rules, not a fictional single base for all ten assignments. Preserve each actual assignment base and previous accepted member/profile commits; refuse unrelated changes, edited criteria, substituted members and clock renewal. Tests must accept a valid declared predecessor landing and reject an unrelated or altered predecessor, using owned Git histories. This is source provenance within prospective US1, not permission for additional product work.

## Preserved operator grants and experiment boundary

The existing explicit recovery-budget-block removal overrides the historical aggregate24-hour text: no aggregate recovery executor-hour cap and no overall Astra launch quota, with no replacement ceiling. Preserve all actual charges and unknown money, finite per-run watchdogs, source/owner/cleanup controls and the unchanged eighteen comparison cells: ten consumed, eight remaining at this preparation snapshot. Ordinary Full/Sol/Kimi routing stays fixed. Do not recycle a prior intent or reservation.

D-067/D-068 routine parallel verification remains the ordinary contract. This feature prepares only the explicitly approved, finite matched-pilot comparison on corrected source; inert serial-profile support supplies no live activation, general routine-policy change, extra comparison cell or acceptance evidence. Exact local serial PASS, independent native/Kimi and source-bound qualification precede any hosted comparison and later separately bound pilot activation. Preserve every existing meaningful parallel control.

## US2 verification order and stable evidence

Before returning the actual comparison-profile correction, finalize the complete tracked candidate, including its compact evidence note and predetermined raw-record links. Obtain complete full parallel builder PASS, then full local serial PASS on the same file/mode source identity, dependency lock and complete collected inventory, then return for the unchanged independent native gate and Kimi. A focused test, fixture result or earlier-source serial run supplies no prerequisite credit. Preserve the approved finite serial watchdog and owned-child/cleanup controls, every failure and all raw outcomes.

Keep later measured receipts outside tracked source so adding timing prose cannot silently change the candidate after the matched builder/serial runs. The tracked evidence note may point to predetermined actual raw records and explain how to inspect them; it must not anticipate their success. Retain actual Git head/base and file/mode identities separately. If any tracked byte changes after either prerequisite, rerun the invalidated verification in the required order on the finalized candidate. Native/hosted acceptance remains factual and separately recorded.


## Diagnosed US2 recovery boundary

The first US2 attempt completed a genuine full builder/raw audit for8609 IDs on file/mode SHAfebe39ffcc2116b7b8547f050d210cd6282f1c83e2c43084805ddf999193ecee. Its actual serial identity omitted local_inventory_sha256, so the existing admission could never consume that run. The real recorder refuses changing that identity afterward. The Operator stopped it before native/Kimi; exact produced code, complete builder records, partial serial stream and actual canceled cost remain retained. This is missing prerequisite evidence, not a claimed test failure, native PASS or pilot result. Reuse the prior factory-produced serial-profile implementation from archive79cba7b47ebe0d56de0cfb81626444c53b713747 only after pre-dispatch input readiness proves that exact object is visible to the new attempt. Re-resolve function names after importing prior code; its Git head differs from the protected base. Do not rerun US1, edit its criteria, recycle its native evidence or overwrite old receipts.

### Current native admission, without identity substitution

The existing qualification_pair reader hardcodes237/US1 and its exceptional oversized-input grant. A real call with accepted239/US1 evidence refuses its genuine spec_ref. Extend the real admit/audit boundary with a closed version for this current239/US2 recovery only; retain historical schema1 behavior and every old positive/negative control. Preserve the explicit qualification branch and existing workflow topology unless a demonstrated interface requirement demands a separately refined change. No live workflow/protection edit is in this slice.

Bind the actual target,239 feature,US2 node/story, immutable base, real dispatch, complete dispatched criteria/scenarios, source, lock, ordinary output check, all native gates and actual independent Kimi evidence. Re-derive the real node's requirement keys from its declared graph; reload and compare the complete criterion snapshot, not only a source-file hash or a candidate-supplied subset. Rebuild the actual candidate and ordinary judge prompt. Require the existing ordinary 98,304-byte output and combined diff/gate allowance, no hygiene/size refusal, untruncated input, gates shown and genuine agreement for every scenario. Rebuild and measure the full ordinary messages, preserving their criteria/system sections; the diff/gate allowance is not a newly invented provider-message ceiling. Do not invent the older grant/provider receipt or enlarge any ordinary limit. The legacy exceptional-input path stays strict.

Native Git head, native tested tree, actual PR head, genuine protected landing and hosted checkout are distinct recorded facts. US1 itself was natively tested with Git head8445ea0bddb002934b60e1fb13c6718a5cb868cc and delivered as a different genuine landing. A new admission must preserve original native source metadata and prove exact complete file/mode/lock equality across those real boundaries, plus source-bound protected-delivery provenance for the actual hosted checkout. Never rewrite an exported native head to a later commit or accept an arbitrary unrelated head merely because a claimed hash matches. Actual raw source equality and the real current subject remain required. For fresh local-serial policy auditing, reconstruct the genuine recorded native/serial head with the verified identical produced files in an owned private source view. Keep the original exported source and packet unchanged and keep the clean hosted checkout unchanged. Reuse the strict legacy audit_serial/audit_record checks against that truthful original source view; do not relax their existing source, inventory, raw phase or identity controls globally.

Hash-bind contained staged evidence and the existing current Operator's recovery-through-pilot grant plus the preserved historical delegation/budget-removal chain. Earlier approval owners and the explicitly appointed successor are real different identities; do not fabricate equality or derive authority from candidate-controlled strings. Preserve all18 comparison cells, replay/nonce/start/expiry/attempt checks, removed aggregate-hour cap, actual costs and unknown billing. This reader remains inert and cannot dispatch, claim authority, activate CI/protection, renew a pilot, answer a question or resume broader work.

Exercise the real admit boundary with owned unit fixtures for the current ordinary subject and independently substituted feature/node/dispatch/base/criteria/scenario/source/tested tree/ordinary capacity/prompt/protected head/owner/receipt controls. Preserve every historical237 complete-input control. Fixtures grant no actual native or performance credit. Actual admission smoke testing uses the new story's genuine full accepted evidence after its native/Kimi/protected delivery; hosted submission remains pending until that passes.

### Complete serial invocation before native return

Finalize all tracked bytes first, including a compact truthful note naming fresh predetermined raw links. After complete default parallel builder PASS, use this candidate's own modules and the same uv Python/pytest toolchain to collect the complete -q inventory with no deselection. Export schema ergane.local-serial-inventory/1 with exact source, original inventory policy and UTC captured_at before recorder launch. Freeze its bytes and pass its SHA256 as --run-input local_inventory_sha256=... at first identity binding. The dependency-lock path/root and actual tool versions must agree. Importing an old worker module while merely changing cwd is insufficient: partition.collect_inventory prepends its own module root.

Execute exactly full -q through the existing recorder with5400-second inner and5760-second outer bounds. Record actual pre/post source, dependency lock, the wrapper's real child return code and actual owned PID/start-tick/session/process-group identities. Write observed.json from those observations, never from a summary's claim. Record the outer timer and owned-child/temporary-root cleanup; snapshot relevant identities before execution and compare after-minus-before. On interruption preserve raw history before cleanup and terminate only the owned descendants/groups. A missing timer, uncertain cleanup, reused identity, after-launch inventory, hash drift, unexpected skip/phase gap, nonzero actual exit or unavailable independent exit refuses prerequisite credit.

Independently re-read packet/events/observed/inventory through the actual library and prove all8609 inherited IDs plus declared necessary additions remain, no selectors or policy weakened, and the last builder worker finished before serial launch. Keep original Git heads/base and identical file/mode hashes separately. The full source and compact note must remain unchanged across builder, serial and subsequent independent native/Kimi. Keep later timing/exit/raw-audit receipts outside tracked source; any tracked change invalidates prerequisites and requires rerunning the sequence. Do not return to native while any required serial evidence is absent. A parallel partition recorder is not a full serial run, and uv plus its Python child are one invocation, not two successful runs.

### Additional named traps

- **Inventory identity cannot be repaired after launch**: first-attempt omission caused a controlled stop after a valid8609-ID builder. Export and bind before execution, not after a convenient PASS.
- **Current evidence is not legacy evidence**:239/US2 and ordinary complete input must not be relabeled237/US1 or supplied with an invented exceptional grant.
- **A full source hash is not every Git identity**: preserve actual native metadata and prove legitimate protected checkout provenance rather than overwriting heads or accepting unrelated history.
- **An archive survives a canceled attempt**: preserved factory-produced code may be reused with explicit provenance; old builder results never establish new-source acceptance.
- **Sealed archives preserve judge history**: the separate open evaluation-ID finding remains recorded; this slice does not change live judge persistence, worker code or old archives. Export each accepted actual subject before any later dispatch can reuse a legacy scoring key.


## Diagnosed retry02: inherited identities and ordinary capacity

The second US2 attempt is terminal KILLED and unverified. Its actual factory-produced source is preserved at archive/factory/239-recovery-pilot-admission/us2/98de1e65c7ae, commit98de1e65c7aeeaf28647b0dc87a3e3827bee093a, with matching pre-stop files/modes. Reuse that actual current source and its provenance rather than restarting from the earlier79c archive. Partial raw results are retained externally and confer no builder, serial, native/Kimi, delivery or pilot credit.

The finalized candidate collected8623 IDs with zero deselection but replaced four required inherited IDs by shorter parameter IDs. This is an inventory-identity refusal, not proof that the underlying assertions failed. Before expensive full gates, compare the actual complete collection against the sealed inherited8609-ID inventory and independently require every inherited ID, including:

- `tests/test_239_serial_comparison.py::test_both_profiles_retain_complete_contracts_and_exact_checkouts[parallel-path1]`
- `tests/test_239_serial_comparison.py::test_both_profiles_retain_complete_contracts_and_exact_checkouts[serial-path0]`
- `tests/test_239_serial_comparison.py::test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped[parallel-path1]`
- `tests/test_239_serial_comparison.py::test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped[serial-path0]`

Restore those exact inherited parameter identities while preserving every original assertion and necessary new test. The failed attempt's replacement short IDs are not additional inherited requirements: do not manufacture8627 as a required count or preserve both old and replacement names just to inflate coverage. Retain a factual original/missing/added inventory comparison and fail before full builder launch if any inherited ID remains absent. A count alone proves nothing about membership.

The archived candidate's actual source-only output check against3afee29924c66536a6a03882064b726ad2e0a1c6 measured96243 bytes under the ordinary98304 limit, with2061 bytes of source-only headroom. That PASS does not prove assembled diff-plus-gate capacity or full ordinary message completeness. Remeasure the finalized actual candidate against its fresh genuine planning base before full gates and return; retain actual combined diff/gate sizing and full ordinary messages without omission or a new ceiling/grant. Reduce avoidable duplication if needed without removing assertions, weakening identity/refusal/legacy controls or obscuring implementation. If a coherent correction cannot fit the unchanged ordinary contract, reopen refinement before an expensive run.

All pilot planning in this revision precedes fresh qualification because source_identity binds every tracked/nonignored file and mode, including authored trios. The next run needs a fresh immutable projection; never overwrite sealed revision7 or reuse source-bound qualification across an unrelated planning landing. US1 remains genuinely accepted and structurally subtracted. Preserve builder -> prebound full local serial -> independent native/Kimi -> protected delivery -> actual current-subject admission -> hosted qualification order, all raw evidence, finite watchdogs, costs and unknowns.


## Current US2 retry03 refinement: real authority and protected provenance

The third US2 attempt is terminal KILLED, unverified and without a PR. Reuse the actual finalized factory source at archive/factory/239-recovery-pilot-admission/us2/eaa095c7685f, commit eaa095c7685f558935a1ee27ccb3711fba9d7ace. The separate factory salvage commit6ded4c00211d3860274e2735c2b791b3cc031e1b has identical produced files; retain both actual heads. This paragraph supersedes the earlier archive98de reuse instruction for the next attempt. Do not import older authored trios over this planning base. The original code and partial raw records remain immutable external evidence, not builder/serial/native/Kimi/protected acceptance.

Retry03 correctly restored the inherited identities: its full builder collected8624 IDs with zero deselection and every sealed inherited8609 ID present. Preserve the meaningful expected-inventory pre-execution refusal and all inherited test identities/assertions. The15 additions and total8624 are observations, not a required inflated future count. Pre-dispatch stages the genuine sealed inherited inventory, its source/digest and original outcome policy in a fresh read-only input projection; validate actual membership before full execution. A fixture-generated inventory cannot establish inherited membership.

### Trap: a passing fixture can share the defect it claims to test

The actual retry03 admit_current accepts its existing _current_admission fixture, but a real call refuses both a genuine factory-generated receipt digest and three distinct real private Git commits with identical complete file/mode/lock source. Production compared comparison_review.prospective_receipt_sha256 to the literal 'a' repeated64 times and required native_git_head == actual_pr_head == landing_commit. The fixture manufactured those exact values. This is a reproduced contract failure, independent of the interrupted builder; preserve its raw result and canceled cost. Do not carry either fixture assumption into the operational reader.

Bind the actual source-bound review and immutable authority documents by their genuine validated digests using the existing canonical receipt/hash helpers. Re-read contained bytes against independently pinned references, owner/delegation provenance, target, exact source chain and finite attempt/start/expiry/nonce controls. A candidate's own strings, self-consistent fabricated approval, arbitrary64-digit value or syntactically valid digest is insufficient. Keep qualification pending and all execution/hosted/pilot/automatic-application flags false until their real external prerequisites pass. Preserve the earlier-owner/current-appointed-owner distinction and the actual recovery-budget-removal chain; do not manufacture equal owners or renew controls.

Exercise the actual public admit_current boundary and real CLI with independently constructed valid evidence. The positive fixture must use a real generated and recomputed receipt/review digest, real source/authority references, and distinct real native, PR and protected-landing commits holding the same verified produced files. Reuse existing fixture bodies where appropriate, retaining every inherited test ID and meaningful assertion. Independently tamper receipt bytes, digest, owner, target, source chain, dispatch, criteria/scenario coverage, ordinary prompt/capacity, tested tree, protected provenance, clock and raw identity; each must refuse. Repair a negative fixture that treated every non-dummy digest as invalid so it tests actual substitution of the bound document, retaining the refusal assertion. Tests that merely repeat new production constants do not meet this requirement. Private fixture native/provider results supply zero real acceptance credit.

### Trap: equal produced source does not make distinct Git facts interchangeable

Preserve the exported native Git head, immutable assignment base, native tested tree, actual PR head, genuine protected landing and hosted checkout separately. Compare the complete independently read file/mode map and dependency lock at each boundary, plus the actual protected delivery chain for that native subject and PR. Native source metadata and its original criterion/gate/Kimi records are immutable; do not rewrite them to the hosted head. Require genuine recorded protected provenance, not bare equality of claimed source hashes or mere presence/ancestry of an unrelated Git object. Include a refusal for an unrelated real commit with identical files but no accepted subject/PR/landing provenance, as well as changed-file/mode/lock and substituted protected-head controls.

Reconstruct the genuine original native/serial head and identical produced files in an owned private view for the unchanged strict audit_serial/audit_record readers and the original ordinary candidate/prompt reconstruction. The clean hosted checkout remains independently bound to its actual head. Keep source-before/after, original local inventory/run-input binding, wrapper exit/cleanup, native criteria, all declared gates and full genuine Kimi agreement mandatory. Do not loosen legacy serial checks, relabel raw heads, omit full ordinary messages or conflate a native commit with its tested tree.

### Current operator selection and model override

The user replaced the ten-fix/five-pair experiment with three directional fixes:240-findings-credential-boundaries/US1,246-bounded-build-status/US1 and249-size-refusal-base/US1. The other seven reviewed trios are backlog. The current private selection/preparation is preparation only, with no first assignment, frozen pilot clock, source freeze, measured result or activation. Keep the accepted US1 prospective minimum-five-pair schemas, old237 exceptional-input admission and all historical controls unchanged; they remain historical contracts and are not a mandatory experiment for this reduced pilot. Do not pad three stories into five pairs or invent a prospectively accepted three-story receipt.

Current US2 inert review/admission may explicitly bind the genuine closed/versioned qualification-only three-story selection and the current approved recovery chain instead of falsely presenting that selection as a legacy prospective receipt. Keep those authority types explicit and independently validated, reusing current review/template/hash helpers. The resulting record must still say qualification pending, live activation false and no pilot authority or throughput credit. Preserve the legacy prospective comparison path and its positive/negative tests. This is the source-bound preparation needed for the same US2 qualification contract; it grants no dispatch or live configuration change. Ordinary full tests, independent judgment, native speculative merge, protected delivery, attestation, factual timing/retries and unknown money remain required for each eventual selected fix.

The explicit current user upgrade replaces GLM for the recovery implementer with GPT-6.1 Sol/subscription/xhigh. Closer/debugger remain Sol and the independent judge remains Kimi K2.7 Code with no fallback. The existing shared finite launch allowance and one-producing-attempt native bounds remain; changing persona configuration does not start an attempt or expand authority. This explicit override and the three-story selection govern subsequent preparations while historical goal/approval text remains preserved.

### Trap: source-only PASS can leave no usable ordinary review headroom

Actual finalized retry03 source measured97421 bytes against the unchanged ordinary98304, only883 bytes of source-only headroom. This supersedes the earlier96243 reading and proves no combined diff/gate or full-message capacity. Before costly full gates and before return, remeasure the actual finalized correction against its genuine fresh planning base. Reuse existing criteria, gates, prompt, source-identity, owner/receipt and hashing helpers; reduce avoidable duplicated validators and fixture scaffolding without removing any assertion/test identity, accepting foreign provenance, weakening closed schemas or obscuring code. Do not raise a limit, truncate messages or fabricate an exceptional grant. If a coherent faithful correction cannot fit the ordinary source and combined review contract, reopen refinement/splitting before an expensive run; a source-only size check cannot grant combined capacity.

Finalize the compact tracked note and all code first. Fresh inputs must be immutable revision9 or later, preserving old revisions7/8 and their actual diagnostic provenance. Include accessible actual approval/selection/model-override references and the genuine inherited inventory before dispatch; verify them through the existing sandbox with no model. Then retain the required sequence: complete parallel builder PASS -> prebound full local serial PASS on identical source/lock/inventory with5400 inner/5760 outer and independently observed exit/owned cleanup -> unchanged native/Kimi -> genuine protected delivery and sealed attestation -> actual current-subject admission -> bounded hosted qualification. No earlier canceled work supplies prerequisite credit. The three-fix directional pilot follows its genuine prerequisites; Bubblewrap235, broader0.7 resume, promotion and publication stay separate.

## US3 design: record routing at the existing activity boundary

### Latest diagnosed inherited-test conflict and factory-source reuse

The first Sol US3 run01a1295c-ed63-7cab-b9b4-57565d9a210c is now COMPLETED/KILLED, unverified, with no PR or Kimi/delivery acceptance. Reuse its actual factory-produced source1bd9fd576e667b12baf3e2859fc1bffae87a8fbf and preserve its distinct factory salvage/archive head8ec38c25cee9fbe7b9f2ef6fbe9a8741471abaab (archive/factory/239-recorded-persona-routing/us3/8ec38c25cee9); neither is a landing. The immutable assignment base was7794f420aa8c5094c2007518ea9a230e46a35000. Do not replace this current spec trio with archived authored planning. Full builder2b574a2f4800803068aefa96035d75d237eb9c91 collected8654 IDs with zero deselection and recorded three inherited assertion failures before clean cancellation after873.0128688189434s. Its predecessor cancellation400.36072870309s remains separate. The original accepted inherited inventory is8600, not the unaccepted US2 inventory8609; preserve every ID and meaningful assertion without requiring an inflated future total.

**Trap — a historical whole-file pin can conflict with declared later work.** tests/test_237_complete_review_input.py:20 pins eight whole files to independently qualified readerd511a60b8312bd5c3feabef7aa4ed6caff4d19a2. US3 necessarily changes the routing activity/workflow composite files, while the qualified complete-input reader must remain protected. The final1bd9fd source independently reproduces this remaining failure. You may correct this named fixture boundary only: preserve its test ID, original READER commit and the other six exact full-file comparisons. For the two composite routing modules, use independently pinned comparisons of the actual complete-input reader owners and meaningful behavioral checks for any reader-bound orchestration touched. Retain/add an independent negative control demonstrating a real reader mutation is refused. Reuse the existing accepted reader and real complete-input fixtures. Do not repin to this candidate/current HEAD, delete/skip/xfail a test, manufacture a self-consistent upgrade, relax acceptance or change production reader policy. If the protection cannot be preserved, report the concrete remaining conflict.

**Trap — result and validation failures are distinct from query/transport failures.** The stopped full run also exposed the dynamic guard sweep and unknown-exception negative control in tests/test_ergane_status.py. The factory's1bd9fd correction separates completed-result validation from the Temporal await guard and names the SDK's WorkflowFailureError explicitly. Its focused guard set157passed and compatibility set350passed are intermediate source-specific evidence, not a full gate. Preserve discovery of every Temporal-awaiting CLI function, real SDK exception identities, exact supported handler expectations and the unknown-exception refusal; only update expectations for the genuine completed-result contract. No246 deadline work is added.

**Trap — declared input paths are not sandbox visibility.** The first attempt could not see .operator-pilot/replay-correction-02 despite its declared staging. Its exact ten inputs were later copied without changing mounts/runtime into the owned attempt archive/operator-replay-inputs, and the implementer verified every digest against original input-manifest.json SHA46a3cc0d65fac8b7a676abff0322a33e691cded890e8218e74882ef44a975619. The actual GLM history remains SHAca32eb546d6434550e134fae361e8da26f08af639268846a3e10f7c4736b8da8. For the retry, the Operator must provide the same explicit archive path and prove actual owned-sandbox file visibility/digests before compatibility/full verification; await missing declared input rather than inventing history or starting an expensive gate without it. This permits targeted input delivery only, not generic ferry/Bubblewrap repair, new mounts/services or credential inspection. Bind fresh attempt identities and retained paths; do not claim old-source replay/CLI receipts prove changed source.

Finalize the truthful compact note after input qualification and the diagnosed compatibility correction, with predetermined external receipt links. A failed/cancelled gate supplies no passing source-freeze boundary. All code/note bytes must then remain fixed across fresh required full builder/native/Kimi/protected verification; later timings/proofs stay external. Run the three originally failing inherited IDs and the relevant complete-input/guard behavior controls before a full gate. This is a same-scope diagnosed retry under the existing conditional grant, with fresh finite native admission, not an extra attempt silently added to the old run. Stop conditions, no test/judge weakening, all five US3 scenarios and the later US2/pilot holds remain.

### Frozen source and actual counterexample

Refined against genuine PR812 landing bfa75ff12f665e9015471cd58b73191549522a9f; current worker is b2d5368624ed8cd782a2c34bff564e34f760f4de. The real closed239/US2 run01a128ac-2cd3-7ae7-8530-6a0bac554dc8 is COMPLETED with an actual KILLED/unverified GLM result and preserved archiveeaa095c7685f558935a1ee27ccb3711fba9d7ace. It replays with original registry SHAd5030071423d936c28c53eba020abbf53ba573eeaf057032b35a7269bb99aef4. After the explicit idle switch to Sol/subscription, registry SHA27ef12b4196d7e5823876534d27094e0004cd9a1802a7c8e7e03ba27df65e26f, the same actual history refuses with TMPRL1100: standards-resolved-per-attempt patch marker has no corresponding change command. Source/worker code did not change. Direct completed-result reads remain truthful and keep the original GLM model. This is a routing replay defect, not an unfinished or failed new Sol attempt.

The Operator stages actual retained history, original persona declaration, replay proof, direct completed result and current explicit model/authority references beneath the target's read-only .operator-pilot/replay-correction-02 root before admission. Pre-dispatch must prove exact file digests and visibility in the existing sandbox. Do not inspect ambient credentials or import operator modules as factory production code. Do not copy actual private history into shipped test fixtures; use owned minimal histories and retain the real-history qualification externally.

### Current owners to reuse

- `factory/activities/agent_activities.py:273` — resolve_graph already reads/validates the registry once and returns recorded ResolvedNode values.
- `factory/activities/agent_activities.py:303` — _resolve_node retains model, fallback list, timeout, context, effort and allowance but omits agent/route.
- `factory/activities/agent_activities.py:348` — resolve_persona resolves the independent judge; reuse its conversion semantics.
- `factory/workgraph/models.py:284` — ResolvedNode; `factory/workgraph/models.py:309` — ResolvedPersona carries agent/route.
- `factory/workgraph/workflow.py:1817` — EpicWorkflow._resolve currently supplements recorded activity data by _read_registry, and then constructs rung routing from that live file.
- `factory/workgraph/workflow.py:1989` — _read_registry explicitly documents its workflow filesystem defect.
- `factory/workgraph/workflow.py:1280` — startup resolution precedes owner/allowance admission; `factory/workgraph/workflow.py:1322` — judge resolution occurs separately.
- `factory/cli/nouns/build.py:1409` — _query_status queries before describe and degrades on query refusal; preserve its factual formatting and transport behavior.
- `factory/worker.py:118` — existing activity registration; keep actual worker/CLI registrations coherent if a changed interface genuinely requires it.
- `tests/test_interpreter.py:1283` — ScriptedWorld activity fixtures record existing schemas/command expectations; preserve every inherited test ID and meaningful assertion.

Resolve moved names again on the actual dispatched tree before editing.

### Design

Prefer the existing resolve_graph activity and additive typed recorded snapshot data over a parallel resolver/controller. It already owns one validated registry read. Carry complete applicable persona values from that read, including the judge and selectable rungs, so startup does not mix two versions of the registry. Reuse the existing node/persona conversion and validation helpers. Keep a single coherent frozen decision for agent, route, actual model/fallbacks, effort, timeout/context, write scope and allowance; never route by model-name heuristics. Deterministic/nonselected roles keep their existing optional semantics. No credential material enters history.

Distinguish new complete snapshot payloads from legacy data using a compatible recorded shape or proper Temporal patch boundary. New-history node, rung and judge selection must use recorded data only; its workflow path must not call _read_registry/load_personas or read an environment/config file. Preserve the legacy activity names/payloads/command order where older histories require them. Legacy fields missing from recorded data are actually unavailable: retain the original declaration for historical replay, do not guess a route from an alias, rewrite the history, add an activity to old history or claim arbitrary-current-registry replay support for those old payloads.

The supported completed-status boundary must identify the exact execution and consume its real recorded completion result, avoiding a replay-backed query when that completed result supplies the facts. Pin result lookup to the described run_id: completion-result APIs must never follow a newer or continued run. Require the expected result shape and preserve failure/unavailable/transport facts rather than manufacturing a completed document. Running executions continue their supported query path. Keep existing JSON/human vocabulary, optional usage behavior and graceful query-refusal behavior for cases with no usable completed result. This is terminal provenance, not the separately selected246 deadline change; do not implement that future maintenance fix here.

New independent controls should record a real Temporal history using production snapshot resolution, then change/remove the owned registry and make workflow registry reads raise if touched. Exercise ordinary gateway and Sol subscription nodes, independent Kimi routing and a selected recovery rung with distinct model/effort/allowance values. Compare actual selected identity/argv/owner/key constraints and replay launch count, not a mirrored expected constant. Validate malformed/foreign snapshot and missing selected-role refusals plus owned cancellation/cleanup. Existing scripted fixtures that still return legacy payloads remain legacy coverage; they cannot substitute for the new recorded-path positive and negative tests. Change fixture bodies only where an actual interface requires it, preserving original assertions and IDs.

### Named traps

- **A filesystem snapshot is not recorded history**: reading personas once in workflow code still repeats with today's bytes during replay. Only an activity result/history value freezes the actual decision.
- **Legacy facts cannot be invented**: the actual old resolve_graph payload lacks agent/route. Preserve original-config replay and exact terminal results; never report the new Sol route for the old GLM attempt.
- **The judge can drift too**: a separately timed registry read can disagree with node/rung selection. Freeze applicable roles from one validated read while keeping Kimi independent.
- **An old fake can hide the new path**: returning a legacy ResolvedNode from every fixture can make a new branch entirely untested. At least one owned actual history must execute production complete-snapshot resolution and replay after registry removal.
- **A result must belong to the described run**: pin the closed run and refuse foreign/malformed/failed/unavailable outcomes; no result-following or implicit retry/start.
- **Owned fixtures only**: use isolated registry files/transports and before/after path identities (memory3157c0b3-9356-4999-ae27-ff968c118f87). Never alter the real operator registry, owner credentials or actual history from tests.
- **Timeout is not diagnosis**: preserve earlier assertion failures separately from containment (memory4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **An ordinary correction stays ordinary**: measure actual source and combined diff/gate input against the immutable base under98304. No truncation, exceptional grant, test deletion, limit increase or automatic extra producing attempt.

### Writes

- factory/activities/agent_activities.py
- factory/workgraph/models.py
- factory/workgraph/workflow.py
- factory/cli/nouns/build.py
- factory/worker.py only if a demonstrated registration/interface change requires it
- tests/test_239_recorded_persona_snapshot.py (new)
- tests/test_interpreter.py, tests/test_builder_reasoning_effort.py and tests/test_subscription_judge_workflow.py only for genuine fixture/interface compatibility; retain IDs/assertions
- existing focused build-status tests only where the terminal-result contract requires a real expectation change
- tests/test_ergane_status.py only for the genuine completed-result guard expectation, preserving dynamic discovery and negative SDK-exception checks
- tests/test_237_complete_review_input.py only for the diagnosed two-composite-file compatibility boundary, preserving original qualified reader identity, six remaining full-file pins and actual-reader-mutation refusal
- specs/239-recovery-pilot-admission/artifacts/us3-evidence.md (new compact truthful note)

No live persona/config, Temporal history, database, CI/protection, worker service, standards, dependency,239/US1 or239/US2 production/spec edits, or240–249 edits are in scope.

### Verification and handoff

First reproduce the new-history routing drift and the exact completed-result behavior with owned independent controls. Prove both newly recorded config-independent replay and actual retained GLM original-registry replay using candidate modules, not merely cwd changed under old imports. Preserve the actual history bytes/digest and registry; all read-only real-history qualification is external, with no provider or activity execution.

Run the affected meaningful interpreter/subscription/reasoning/status controls, then unchanged full declared_gates and output/hygiene under ordinary98304. Finalize the compact tracked note and predetermined external evidence links before full verification; record later timing/proof externally so source identity stays fixed. Return for unchanged declared_pipeline, independent Kimi, genuine native speculative merge, protected delivery and factual attestation. This prerequisite does not require a new full local-serial comparison;239/US2 retains that separate complete prerequisite. Any code/source change invalidates affected verification and must be honestly rerun.

The Operator separately qualifies replay of the retained actual epic and paused roadmap, accepts genuine protected raw outcomes, prepares exact tested worker deployment and rollback, and only then resolves the US2 dispatch hold. The currentUS3 implementer route is GPT-6.1 Sol/subscription/xhigh, independent judge Kimi/no fallback, one producing attempt and finite unchanged recovery controls. No dispatch, deployment, activation, pilot clock, comparison cell, broader resume or publication is performed by this spec.

### US3 scope and corpus trap

All five scenarios and all four routing/terminal-result requirements from the250 proposal remain mandatory asUS3-S1 throughUS3-S5 andFR-006 throughFR-009. This packaging restores229 actual spec members; tests/test_218_profile_validator.py, its pinned count and all assertions remain unchanged. US3 alone is the current correction; every US2-only archive/admission/serial-comparison instruction earlier in this plan remainsUS2 scope. Do not implementUS2 or the246 deadline change from this task. Do not relabel the failed/cancelled PR813 push as success. Source anchors below were checked against its actual protected planning base; production bytes are identical to PR812. A new unique native epic will select onlyUS3, with no historical239 query/restart or reused judge identity.
