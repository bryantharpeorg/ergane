# Plan: Record the actual base of a size refusal

## Reviewed source

Reviewed source: b2d5368624ed8cd782a2c34bff564e34f760f4de. Recheck the actual assignment base. Counterexample: size_refusal_provenance.

- `factory/verify/diffcheck.py:343` — `diff_size_refusal`
- `factory/verify/diffbounds.py:183` — `size_refusal`
- `factory/verify/models.py:582` — `DiffSizeRefusal`
- `factory/verify/store.py:1230` — `_size_refusal_to_dict`
- `factory/verify/store.py:1244` — `_size_refusal_from_dict`

## US1 design

Bind provenance where the production diff actually resolves its base. Do not record an unresolved label as an immutable revision. Trace saved and displayed evidence. Keep old records explicitly unknown; extend typed boundary declarations without coercing missing facts. The private limit1 reproduction is diagnostic only.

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
