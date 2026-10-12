# Plan: Record the actual base of a size refusal

## Reviewed source

Reviewed accepted source: 94399cb530d11c7486cecb1fe1d661687193e39e (US3 runtime dd40f7923c190681d51f0d8e9ee74273a5aa5f4d is accepted and deployed). Recheck source anchors at the actual assignment base after current US4 delivery. This ordinary maintenance fix does not consume the deferred comparison/admission APIs or require a serial experiment. Counterexample: size_refusal_provenance.

- `factory/verify/diffcheck.py:343` — `diff_size_refusal`
- `factory/verify/diffbounds.py:183` — `size_refusal`
- `factory/verify/models.py:582` — `DiffSizeRefusal`
- `factory/verify/store.py:1230` — `_size_refusal_to_dict`
- `factory/verify/store.py:1244` — `_size_refusal_from_dict`

- `factory/workgraph/worktree.py:1577` — `diff`
- `factory/cli/nouns/build.py:1620` — `attempts_command`

## US1 design

Resolve the measured Git base once and pass that immutable revision into the actual diff read; do not measure with a symbolic label and resolve it afterward. The existing diff reader defaults an omitted base to HEAD. Carry the real revision through DiffSizeRefusal, size/refusal serialization, exported verification evidence and the actual build-attempt human diagnostics. A missing historical field decodes explicitly unknown, never guessed from today's checkout. Cover actual distinct same-tree commits, symbolic/default base, ref movement between resolution and diff, old payload/store records and unknown provenance. Keep strict complete-review bytes and the ordinary98304 threshold unchanged; limit1 is solely the private diagnostic fixture. A short CLI rendering must not lose provenance just because abridgement reporting is a separate diagnostic. Reuse the existing Git/diff interfaces by passing the resolved SHA; a new worktree-module write requires refinement.

**Writes**:
- `factory/verify/diffcheck.py`
- `factory/verify/diffbounds.py`
- `factory/verify/models.py`
- `factory/verify/store.py`
- `factory/cli/nouns/build.py`
- `tests/test_249_maintenance_boundary.py`
- `tests/test_temporal_payload_shape.py`
- `tests/test_237_complete_review_input.py` (only the named diffcheck composite-reader compatibility boundary below)
- `specs/249-size-refusal-base/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_249_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Required provenance changes meet a historical whole-file pin**: the actual `test_accepted_reader_is_reused_without_candidate_upgrade` freezes `factory/verify/diffcheck.py` to qualified reader `d511a60b8312bd5c3feabef7aa4ed6caff4d19a2`, while this story necessarily changes its size-refusal path. Before a full gate, preserve that exact READER identity, the five other whole-file pins, both existing routing-composite protections and every inherited test ID/assertion. Replace only this module's whole-file comparison with independently qualified protection of its unchanged complete-input reader owners and remaining original definitions/globals. The declared base-resolution/refusal-provenance behavior is the only admitted change. Preserve actual `judge_input`, `check_output`, strict byte/limit/hygiene behavior and command order; never repin to candidate/HEAD, normalize arbitrary edits, skip a test or manufacture an accepted reader upgrade. Retain/add a real mutation refusal proving an altered reader owner is still detected. If those protections cannot be kept, reopen refinement before expensive full verification.
- **New wire provenance is optional for old payloads**: the measured-base field must decode old typed records as explicitly unavailable. Run the actual dynamic Temporal boundary sweep and genuine old/new persistence/export controls before full gates; a required new field without a default is a real compatibility failure.

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
