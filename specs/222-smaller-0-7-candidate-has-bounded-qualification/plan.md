# Plan: Q-0.7 — Bounded smaller-release qualification

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`c26e98fb9340945a6326f8cb003fc5f75ccab744`. The original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
symbol names govern and line numbers remain checked hints. Existing sources:

- `factory/cli/skills.py:1402` — `validate_release`. Reuse only its inspected responsibility.
- `factory/cli/skills.py:432` — `source_inventory`. Reuse only its inspected responsibility.
- `factory/cli/skills.py:496` — `wheel_inventory`. Reuse only its inspected responsibility.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## US1: approach, ownership and checks

The narrow evidence schema belongs to 222 and consumes exported existing records; do not import future 217 or duplicate its general accounting framework. Require target repository, candidate commit/tree, lock/workflow digests, acceptance source hashes, original story ids and a complete included/deferred ledger. The five core sets are 198-US1/US2/US3, 201-US1/US2/US3/US4, 202-US1/US2/US3, 195-US4/US5/US6/US7/US8/US9 and 205-US1/US2/US3/US4: 20 identities. Preserve the actual 195 merge order US4 -> US7 -> US8 -> US9 -> US5 -> US6 and the 205 US3 local / US4 Hindsight correction split. Require both corrective 205 stories before accepting original US1/US2; never renumber or infer acceptance from counts or ancestry alone. Retained CI must be qualified active partitions for PR and native merge-group events with exact 221 proof of median PR-to-merge <=900 seconds, complete-delivery ratio <=0.70 and all-work cost ratio <=1.20, plus explicit keep-active authority. Optimized serial, shadow-only and inert preparation retain their factual safety evidence but yield release HOLD; they do not fulfill this release speed requirement. Any alternative excluding unaccepted 205 needs a separately reviewed composition, not a flag that weakens this schema.

**Writes**: `scripts/release_07/candidate.py`, `docs/releases/0.7-scope-schema.json`, `tests/test_222_candidate_scope.py`, `specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us1-evidence.md`.

**Excluded**: No attestation, accepted-ledger edit, deleting landed content or full-release pilot substitution.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_222_candidate_scope.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Use the fixed case catalogue in the shared contract. The accepted prerequisite tree supplies `tests/test_195_us7_activity_execution.py`, `tests/test_195_us8_executable_identity.py`, `tests/test_195_us9_deployment_identity.py`, `tests/test_205_us3_boundaries.py` and `tests/test_205_us4_memory_boundaries.py`. Recheck their actual callers against the final target; missing proof refuses rather than skips. The 195 controls reach `factory.activities.agent_activities.run_agent_attempt` with disposable adapters and observed executable/deployment identities; the 205 controls reach local context owners and `HindsightMemoryAdapter` / `MemorySync` with disposable stores and a fake transport. The nine 205 controls span both US3 and US4; neither test count nor a shared-helper-only call proves the owning boundary. Reuse existing actual producer tests and add integration controls only for uncovered seams. Never run the live Operator harness or edit accepted stores. Output one exact case/owner/revision/expected/outcome/negative-control record per required case, with observed fixture evidence distinct from Operator accepted landing evidence. This slice owns source qualification only; portable builds have their own slice.

**Writes**: `scripts/release_07/qualify.py`, `docs/releases/0.7-qualification-cases.json`, `tests/test_222_source_boundaries.py`, `specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us2-evidence.md`.

**Excluded**: No package build, version change, service call, deferred consumer or full-release 199 pilot.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_222_source_boundaries.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US3: approach, ownership and checks

Use existing release artifact and skill validation plus temporary installation conventions; exercise installed help/version and applicable read-only commands outside source with PYTHONPATH cleared. Keep release identity an explicit candidate input; it must match the repository declaration and built metadata. Current tree is 0.6.0: the Operator arranges the normal approved identity change before final 0.7 qualification. This story does not invent a tag/version or edit pyproject.toml. Preserve legacy upgrade/version fixtures. Append the smaller-scope superseding decision using the next available immutable id and preserve previous bytes. This writer is ordered after CI-C US4 through explicit landing prerequisites. Future deferred 208 decision writes must be reserialized if resumed. Runtime source-case evaluation belongs to US2, not this package slice.

**Writes**: `scripts/release_07/package.py`, `docs/releases/0.7-candidate-notes.md`, `docs/decisions.md`, `tests/test_222_package_boundaries.py`, `specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us3-evidence.md`.

**Excluded**: No publication workflow, version bump, container release, 199 pilot, service deployment or new product API.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_222_package_boundaries.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Release speed boundary

The September 26 refinement makes deployed concurrency and measured benefit necessary
for 0.7 qualification. Candidate input must bind the accepted pilot cohort/results,
actual active workflow/policy hashes, four-worker envelope and retention authority.
US1 validates those required fields; US4 independently rejects missing/tampered/stale
proof, a failed threshold or a serial rollback. A safety PASS remains visible even
when performance HOLD prevents final qualification. Changes to code, corpus, grouping,
lock, runner or verification policy require the Operator to reconcile and refresh
affected final proof; a pre-qualification pilot cannot certify a different final tree.
No release report starts a pilot, changes a workflow or publishes a release.

## US4: approach, ownership and checks

The separate post-US3 continuation adds 219-US4's complete-regression packet to
this story's existing final-evidence join. Consume its actual accepted verifier
and schema through the existing 221/whole-219 dependency chain; do not implement
a second recorder or weaken it to count matching. The interface is a proposed
output until 219-US4 lands and must be rechecked before dispatch. Require the
exact final candidate commit/tree, lock and lane-policy digest, workflow revision,
run/attempt, complete raw node/phase outcomes, terminal summary, independently
captured pytest exit and retained artifact hashes. Require all routine and
extended deterministic nodes in one complete execution envelope, with expected
live-tier non-execution and declared deterministic skips reported separately.

A PR/native routine or targeted result proves admission only. Even a valid
complete packet for another revision or workflow attempt cannot qualify this
candidate. Missing, failed, incomplete, stale, foreign or newly skipped work
holds. Exercise independent negative fixtures for each boundary and a genuine
complete positive through the accepted verifier. This requirement supplements,
not replaces, the source/package, full-push, active-concurrency, pilot and
keep-active evidence already required. No workflow or publishing path is written
by 222; the tag-only prerequisite belongs to 219-US4 and release authority remains
separate.

Final candidate is pinned after Q implementation lands; prior-node candidate PASS is not final-release evidence. The Operator reruns required source/package/boundary checks at that exact revision and proves PR, native merge-group and full serial push results, then evaluates the packet. No future hosted run ids belong in the pre-PR judge criteria. Scope and acceptance input can be read from frozen exports but never rewritten by the report. Qualification for deferred end-to-end features remains 199 in 0.8. Do not infer accepted 195/205 evidence from frontmatter alone.

**Writes**: `scripts/release_07/report.py`, `docs/releases/0.7-qualification-runbook.md`, `tests/test_222_release_packet.py`, `specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us4-evidence.md`.

**Excluded**: No promotion, tagging, publication, graph admission or accepted-evidence mutation.

**Sizing**: 20–40 KiB estimated code/tests plus up to 8 KiB compact evidence, with 64 KiB as the preferred total diff size and 96 KiB (98,304 bytes) as the hard ceiling for the complete assembled diff and judge input, including code, tests and evidence. Exceeding 64 KiB alone does not require an exception. Split before dispatch if the complete patch cannot fit within 96 KiB; never truncate evidence or drop controls. All acceptance criteria and verification gates remain required.

**Development checks**: `uv run pytest -q tests/test_222_release_packet.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Current prerequisite and packaging traps

- **A stale count can omit accepted corrections**: the current approved five-spec core has 20 identities, including 195-US8/US9 and 205-US4. Read the selected/deferred ledger and require exact accepted evidence for every identity. A fixture that removes any of those corrections must hold; do not change scope or accepted records to fit the old 17-story prose.
- **A packaging validator does not leave a rebuilt wheel to install**: `factory.cli.skills.validate_release(repo_root, dist_dir)` validates source, wheel, sdist and rebuilt-wheel inventories but returns only `(wheel, sdist)` and deletes its temporary rebuilt wheel. US3 must retain its own disposable sdist rebuild long enough to install and exercise that rebuilt wheel outside source, then clean only paths it created. Reuse the inspected inventory checks without claiming they prove installed behavior. Preserve exact before/after path identities (memory 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Green producer tests do not replace final source proof**: reuse landed caller tests as inspected leads, preserve their positive and negative cases, and bind qualification outcomes to the exact final candidate and accepted landing evidence. The existing candidate-versus-landing trap still applies (memory c42042d6-409a-4d08-b244-de4b52a6ee80).

## Named traps and independent review

- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Shared-host residue** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): isolate temporary stores and compare before/after path identities; never clean unrelated operator data to make a test pass.
- **Candidate is not landing** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): a green shipped suite has missed reserved controls; require independently failing counterexamples and requalification of the exact final tree.
- **Speculative merge is its own revision**: PR source head, synthetic PR checkout, merge-group SHA and landed SHA differ. Each phase checks actual checkout and event identity; no artifact reuse across revisions/attempts.
- **Same computation is not independent evidence**: compare independent frozen inputs and intentionally corrupted results, not two readers of one cached verdict.
- **Local and hosted deadlines are different**: preserve the 1800-second local pin, 60-minute hosted job policy and separately evaluate the queue's end-to-end 60-minute response allowance.
- **Planning readiness is not admission**: branch-local ready frontmatter does not authorize the shared roadmap, pilot, worker refresh or release action.
- **Future observations cannot be pre-PR criteria**: commit bounded local tests/evidence now; the Operator collects genuine hosted/landing proof after return.
- **Four workers can accidentally become five**: the user clarified four per workflow run; collection, serial control and aggregate phases must not overlap the four-worker phase. Multiple runs are not a repository-wide quota claim.

## Verification and checkpoints

Test first at the owning boundary; keep useful incremental checkpoints before risky
or long work. A focused development check is not the full handoff gate. Rerun relevant
checks after changes/failures, then complete the declared gate and independent pipeline.
Retain selected exact output in story artifacts, full raw evidence outside the diff.
The validator checks record structure, not semantics; this refinement's adversarial
review and post-return Operator checks remain distinct. No model/provider or shared
service is required for deterministic fixtures. Rollback preserves evidence and uses
normal protected changes; a failed gate never authorizes bypass.

## Refinement Record

```yaml
version: 1
reviewed_revision: c26e98fb9340945a6326f8cb003fc5f75ccab744
stories:
  US1:
    tests:
    - path: tests/test_222_candidate_scope.py
      status: new
      disposition: add
      assertion: Validate candidate manifests with exact commit ancestry and accepted-evidence fixtures,
        including physically landed but unaccepted work, deferred capabilities and differing CI retention
        choices. Require exact active concurrent CI, all three measured 221 thresholds and retention authority;
        serial/shadow/inert configurations hold.
      decision: specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md US1
    - path: tests/test_release_identity.py
      status: existing
      disposition: preserve
      assertion: Declared release target, wheel/sdist filenames and metadata, installed CLI/skills identity
        and persona/skill payload agree; historical version fixtures remain labelled and generated bytecode
        is not source payload. A normal authorized identity update owns the target literal, not deletion
        of these assertions.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_release_skill_payload.py
      status: existing
      disposition: preserve
      assertion: Canonical and compatibility skills and references survive wheel and sdist rebuild, portable
        installation and existing inventory/collision rules without checkout-only fallback.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Actual builder preflight observes host/runtime/policy and refuses missing or mismatched
        mandatory evidence before adapter launch; delivery identity and legacy behavior remain explicit.
        US7 strengthens actual Temporal activity identity rather than removing this boundary.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_201_us4_receipt_readback.py
      status: existing
      disposition: preserve
      assertion: Construction and direct/JSON/journal readback enforce the closed receipt schema, exact
        round trip and bounded typed refusal of malformed stored data without rewriting it.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us1_context.py
      status: existing
      disposition: preserve
      assertion: Visible-context provenance, bounded history, corrections, deletion and protected-content
        exclusions remain tested through local storage; independent US3 controls supplement rather than
        replace them.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us2_memory.py
      status: existing
      disposition: preserve
      assertion: Memory adapter scope/capability, retain identity, correction/deletion and honest failure
        contracts remain tested; the nine corrective controls supplement rather than hide original assertions.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_222_candidate_scope.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/release_07/candidate.py
    - docs/releases/0.7-scope-schema.json
    - tests/test_222_candidate_scope.py
    - specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_222_source_boundaries.py
      status: new
      disposition: add
      assertion: Run the fixed bounded catalogue through actual landed caller APIs with disposable stores/providers
        and validate per-case provenance and failure controls.
      decision: specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md US2
    - path: tests/test_release_identity.py
      status: existing
      disposition: preserve
      assertion: Declared release target, wheel/sdist filenames and metadata, installed CLI/skills identity
        and persona/skill payload agree; historical version fixtures remain labelled and generated bytecode
        is not source payload. A normal authorized identity update owns the target literal, not deletion
        of these assertions.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_release_skill_payload.py
      status: existing
      disposition: preserve
      assertion: Canonical and compatibility skills and references survive wheel and sdist rebuild, portable
        installation and existing inventory/collision rules without checkout-only fallback.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Actual builder preflight observes host/runtime/policy and refuses missing or mismatched
        mandatory evidence before adapter launch; delivery identity and legacy behavior remain explicit.
        US7 strengthens actual Temporal activity identity rather than removing this boundary.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_201_us4_receipt_readback.py
      status: existing
      disposition: preserve
      assertion: Construction and direct/JSON/journal readback enforce the closed receipt schema, exact
        round trip and bounded typed refusal of malformed stored data without rewriting it.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us1_context.py
      status: existing
      disposition: preserve
      assertion: Visible-context provenance, bounded history, corrections, deletion and protected-content
        exclusions remain tested through local storage; independent US3 controls supplement rather than
        replace them.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us2_memory.py
      status: existing
      disposition: preserve
      assertion: Memory adapter scope/capability, retain identity, correction/deletion and honest failure
        contracts remain tested; the nine corrective controls supplement rather than hide original assertions.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_195_us7_activity_execution.py
      status: existing
      disposition: preserve
      assertion: Actual SDK activity identity, missing or mismatched workflow run provenance, duplicate
        delivery and cancellation retain the original adapter and receipt boundaries.
      decision: Existing accepted corrective contract; no behavior change authorized
    - path: tests/test_195_us8_executable_identity.py
      status: existing
      disposition: preserve
      assertion: Observed concrete executable identities reach the real activity once; malformed JSON-boundary
        identity refuses before adapter use.
      decision: Existing accepted corrective contract; no behavior change authorized
    - path: tests/test_195_us9_deployment_identity.py
      status: existing
      disposition: preserve
      assertion: Versioned worker identity is canonical at boot and receipt readback; raw or malformed
        deployment objects refuse before adapter use.
      decision: Existing accepted corrective contract; no behavior change authorized
    - path: tests/test_205_us3_boundaries.py
      status: existing
      disposition: preserve
      assertion: Local context scope, UTF-8 chunk and page bounds, whole-brief limits and targeted deletion
        preserve all five local corrective controls.
      decision: Existing accepted corrective contract; no behavior change authorized
    - path: tests/test_205_us4_memory_boundaries.py
      status: existing
      disposition: preserve
      assertion: Hindsight API identity, returned recall provenance, bounded polling and honest partial
        sync preserve the remaining corrective controls through actual adapter and sync callers.
      decision: Existing accepted corrective contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_222_source_boundaries.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/release_07/qualify.py
    - docs/releases/0.7-qualification-cases.json
    - tests/test_222_source_boundaries.py
    - specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_222_package_boundaries.py
      status: new
      disposition: add
      assertion: Build the wheel and sdist-rebuilt wheel in temporary directories, install both outside
        source, exercise installed commands/payloads and refuse wrong-version or missing-resource controls.
      decision: specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md US3
    - path: tests/test_release_identity.py
      status: existing
      disposition: preserve
      assertion: Declared release target, wheel/sdist filenames and metadata, installed CLI/skills identity
        and persona/skill payload agree; historical version fixtures remain labelled and generated bytecode
        is not source payload. A normal authorized identity update owns the target literal, not deletion
        of these assertions.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_release_skill_payload.py
      status: existing
      disposition: preserve
      assertion: Canonical and compatibility skills and references survive wheel and sdist rebuild, portable
        installation and existing inventory/collision rules without checkout-only fallback.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Actual builder preflight observes host/runtime/policy and refuses missing or mismatched
        mandatory evidence before adapter launch; delivery identity and legacy behavior remain explicit.
        US7 strengthens actual Temporal activity identity rather than removing this boundary.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_201_us4_receipt_readback.py
      status: existing
      disposition: preserve
      assertion: Construction and direct/JSON/journal readback enforce the closed receipt schema, exact
        round trip and bounded typed refusal of malformed stored data without rewriting it.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us1_context.py
      status: existing
      disposition: preserve
      assertion: Visible-context provenance, bounded history, corrections, deletion and protected-content
        exclusions remain tested through local storage; independent US3 controls supplement rather than
        replace them.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us2_memory.py
      status: existing
      disposition: preserve
      assertion: Memory adapter scope/capability, retain identity, correction/deletion and honest failure
        contracts remain tested; the nine corrective controls supplement rather than hide original assertions.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_222_package_boundaries.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/release_07/package.py
    - docs/releases/0.7-candidate-notes.md
    - docs/decisions.md
    - tests/test_222_package_boundaries.py
    - specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us3-evidence.md
    shared_writes:
    - path: docs/decisions.md
      other_spec: 220-hosted-partitions-prove-complete-execution
      other_story: US4
      disposition: merge_order
      reason: CI-C appends first; Q-0.7 appends after CI-D. Explicit direct prerequisite preserves validator-visible
        ownership.
    open_questions: []
  US4:
    tests:
    - path: tests/test_222_release_packet.py
      status: new
      disposition: add
      assertion: Run a pure report command over complete, tampered, stale, partial and conflicting candidate/package/CI
        packets and compare immutable JSON/Markdown results. Independently reject serial fallback, inactive
        partitions, stale workflow/pilot hashes, missing authority and each failed or missing 900-second/0.70/1.20
        threshold. Join the accepted 219-US4 complete-regression verifier on the exact candidate commit/tree,
        lane policy and workflow attempt; require raw node/phase outcomes, terminal summary, real pytest exit
        and retained hashes. Reject routine-only, targeted-only, neighboring revision, stale attempt,
        incomplete execution and unexpected skips independently; preserve a complete positive.
      decision: specs/222-smaller-0-7-candidate-has-bounded-qualification/spec.md US4
    - path: tests/test_release_identity.py
      status: existing
      disposition: preserve
      assertion: Declared release target, wheel/sdist filenames and metadata, installed CLI/skills identity
        and persona/skill payload agree; historical version fixtures remain labelled and generated bytecode
        is not source payload. A normal authorized identity update owns the target literal, not deletion
        of these assertions.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_release_skill_payload.py
      status: existing
      disposition: preserve
      assertion: Canonical and compatibility skills and references survive wheel and sdist rebuild, portable
        installation and existing inventory/collision rules without checkout-only fallback.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Actual builder preflight observes host/runtime/policy and refuses missing or mismatched
        mandatory evidence before adapter launch; delivery identity and legacy behavior remain explicit.
        US7 strengthens actual Temporal activity identity rather than removing this boundary.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_201_us4_receipt_readback.py
      status: existing
      disposition: preserve
      assertion: Construction and direct/JSON/journal readback enforce the closed receipt schema, exact
        round trip and bounded typed refusal of malformed stored data without rewriting it.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us1_context.py
      status: existing
      disposition: preserve
      assertion: Visible-context provenance, bounded history, corrections, deletion and protected-content
        exclusions remain tested through local storage; independent US3 controls supplement rather than
        replace them.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_205_us2_memory.py
      status: existing
      disposition: preserve
      assertion: Memory adapter scope/capability, retain identity, correction/deletion and honest failure
        contracts remain tested; the nine corrective controls supplement rather than hide original assertions.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_222_release_packet.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/release_07/report.py
    - docs/releases/0.7-qualification-runbook.md
    - tests/test_222_release_packet.py
    - specs/222-smaller-0-7-candidate-has-bounded-qualification/artifacts/us4-evidence.md
    shared_writes: []
    open_questions: []
```
