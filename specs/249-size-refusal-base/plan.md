# Plan: Record the actual base of a size refusal

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: size_refusal_provenance.

- `factory/verify/diffcheck.py:343` — `diff_size_refusal`
- `factory/verify/diffbounds.py:183` — `size_refusal`
- `factory/verify/models.py:582` — `DiffSizeRefusal`
- `factory/verify/store.py:1230` — `_size_refusal_to_dict`
- `factory/verify/store.py:1244` — `_size_refusal_from_dict`

- `factory/workgraph/worktree.py:1577` — `diff` (actual integration/reuse boundary).
- `factory/cli/nouns/build.py:1574` — `attempts_command` (actual integration/reuse boundary).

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
- `specs/249-size-refusal-base/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_249_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
