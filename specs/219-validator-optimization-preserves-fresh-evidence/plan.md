# Plan: CI-B — Measured validator optimization

## Source and architecture

Rechecked cited source and line anchors on accepted `ergane-buildout` at
`283464e0c2154205146857f261a7cbe452ee312d`. The original refinement review used `6f6ce13150e91f921eff953bc37226275b829e0e`;
symbol names govern and line numbers remain checked hints. Existing sources:

- `factory/roadmap/models.py:351` — `_parse_frontmatter`. Reuse only its inspected responsibility.
- `factory/roadmap/models.py:419` — `_shape_entry`. Reuse only its inspected responsibility.
- `factory/roadmap/models.py:497` — `_cross_validate`. Reuse only its inspected responsibility.
- `factory/spec/composition.py:65` — `validate_spec`. Reuse only its inspected responsibility.

The current workflow is `.github/workflows/test.yml`; the manifest retains
`uv run pytest -q` and its 1800-second local boundary. New paths below are
planned outputs, not claimed existing APIs. Standard library and existing pytest/
PyYAML suffice; no new dependency is implicitly approved.

## US1: approach, ownership and checks

The selected repair and exact seams are pinned in `evidence-selection.md`, supported by the bounded refinement profile. Before this epic compiles, accepted CI-A evidence must confirm that measured parsing waste at the dispatch revision. Use bounded reuse of pure frontmatter parsing after fresh enumeration and byte reads; do not cache read_roadmap results, findings or SpecValidation. Preserve _parse_frontmatter/_shape_entry/_cross_validate call contracts and fresh monkeypatch behavior. Content equality, not size/mtime, is the invalidation proof. If A identifies a different repair or no useful waste, revise this unstarted trio rather than expanding an in-flight story. No required change to corpus assertions is presumed.

**Writes**: `factory/roadmap/models.py`, `factory/spec/layers.py`, `tests/test_219_validator_freshness.py`, `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us1-evidence.md`.

**Excluded**: No process-wide verdict cache, frozen corpus list, changed diagnostics, test sample, concurrency or CLI relocation.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_219_validator_freshness.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## US2: approach, ownership and checks

Reuse 218 profiling and add a separate comparison driver; execute reference and candidate in separate processes/trees with isolated findings stores and the same input corpus overlay. Normalize only declared root prefixes, never ordering or semantic fields. Existing 133 library-versus-CLI parity is retained but is not itself old-versus-new proof. Do not rewrite goldens to the optimized output without a explained, authorized behavioral change; this spec permits none. Preserve the original source and summary hashes, not a huge copied corpus in the story diff.

**Writes**: `scripts/ci_evidence/compare_validator.py`, `docs/ci/validator-qualification.md`, `tests/test_219_validator_parity.py`, `specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us2-evidence.md`.

**Excluded**: No modifications to legacy corpus tests or generic runtime configuration.

**Sizing**: 30–48 KiB estimated code/tests plus up to 8 KiB compact evidence, below the 64 KiB total diff bound. Split before dispatch if the real patch will exceed it; never drop controls.

**Development checks**: `uv run pytest -q tests/test_219_validator_parity.py`; then relevant preserved controls listed in the record. Full declared handoff gate and independent pipeline remain mandatory. Evidence records exact command, revision, output/exit and source-artifact hashes; full logs stay outside the judged diff.

## Named traps and independent review

- **Timeout masks failure** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): retain earlier FAILED/ERROR evidence and require a complete terminal summary; timeout is never speed-only proof.
- **Shared-host residue** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): isolate temporary stores and compare before/after path identities; never clean unrelated operator data to make a test pass.
- **Candidate is not landing** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): a green shipped suite has missed reserved controls; require independently failing counterexamples and requalification of the exact final tree.
- **Speculative merge is its own revision**: PR source head, synthetic PR checkout, merge-group SHA and landed SHA differ. Each phase checks actual checkout and event identity; no artifact reuse across revisions/attempts.
- **Same computation is not independent evidence**: compare independent frozen inputs and intentionally corrupted results, not two readers of one cached verdict.
- **A frozen baseline is an input, not ambient checkout history**: pin accepted pre-US1 revision `787ba8503855dca30a5b67c39feca463d0663666` and expected `factory/roadmap/models.py` SHA-256 `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`; probe that exact commit object before creating the reference worktree and, when a shallow checkout lacks it, fetch only that revision from the declared origin, then refuse unless the detached worktree has the pinned HEAD and source hash. Add a regression that exercises this missing-object path from a one-commit shallow clone. Never infer the baseline with `HEAD^` or `git log`, widen generic checkout history, copy baseline source/corpus into the story, or weaken the independent process/tree/store checks.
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
reviewed_revision: 283464e0c2154205146857f261a7cbe452ee312d
stories:
  US1:
    tests:
    - path: tests/test_219_validator_freshness.py
      status: new
      disposition: add
      assertion: Run differential validation against a frozen baseline implementation using fresh independent
        inputs; count the proven hotspot work and mutate specs, source, registry and corpus between calls.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md US1
    - path: tests/test_089_validate_checks_fixes.py
      status: existing
      disposition: preserve
      assertion: Unknown fixes keys refuse with key/store attribution; archived/open findings keep their
        existing routing; current and legacy store roots remain isolated under test.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_102_unprovable_criteria.py
      status: existing
      disposition: preserve
      assertion: Unevidenced runtime clauses refuse; committed-test or declared-gate evidence admits;
        absent manifest is an honest skip and corpus verdict remains unchanged.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: Library composition preserves layer execution and checked ordering, report channels and
        honest absent-input coverage without importing the CLI back into the library.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_219_validator_freshness.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - factory/roadmap/models.py
    - factory/spec/layers.py
    - tests/test_219_validator_freshness.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_219_validator_parity.py
      status: new
      disposition: add
      assertion: Exercise the real library and CLI over every corpus member, compare all report channels
        to a separate baseline checkout and deliberately corrupt a result; run before/after profiles on
        matched inputs.
      decision: specs/219-validator-optimization-preserves-fresh-evidence/spec.md US2
    - path: tests/test_089_validate_checks_fixes.py
      status: existing
      disposition: preserve
      assertion: Unknown fixes keys refuse with key/store attribution; archived/open findings keep their
        existing routing; current and legacy store roots remain isolated under test.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_102_unprovable_criteria.py
      status: existing
      disposition: preserve
      assertion: Unevidenced runtime clauses refuse; committed-test or declared-gate evidence admits;
        absent manifest is an honest skip and corpus verdict remains unchanged.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: CLI/library parity compares every dynamically globbed corpus spec and all report channels;
        corrupted reports fail; the CLI runs in-process and a newly minted spec is included.
      decision: Existing landed contract; no behavior change authorized
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: Library composition preserves layer execution and checked ordering, report channels and
        honest absent-input coverage without importing the CLI back into the library.
      decision: Existing landed contract; no behavior change authorized
    preserved_behavior:
    - Local serial test and its 1800-second declaration remain unchanged.
    - Required test context, native merge-group checks and pre-CI judge remain authoritative.
    - No accepted evidence, landed story identity, deferred activation or publication authority is altered.
    checks:
      development:
      - uv run pytest -q tests/test_219_validator_parity.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator collects exact candidate, native merge-group and landed evidence under docs/ci-q07-refinement-2026-09-22/contracts.md.
    writes:
    - scripts/ci_evidence/compare_validator.py
    - docs/ci/validator-qualification.md
    - tests/test_219_validator_parity.py
    - specs/219-validator-optimization-preserves-fresh-evidence/artifacts/us2-evidence.md
    shared_writes: []
    open_questions: []
```
