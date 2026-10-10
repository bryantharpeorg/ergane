# Plan: Distinguish scaffold blanks from documentation mentions

## Reviewed source

Reviewed source: b2d5368624ed8cd782a2c34bff564e34f760f4de. Recheck the actual assignment base. Counterexample: scaffold_mention.

- `factory/doctor/scaffold.py:284` — `scan_sentinels`

## US1 design

Define the generated mandatory-blank syntax from current generator output and distinguish documentation context. Keep actual blank refusal. Do not fix this by suppressing the sentinel validation layer or removing generated placeholders.

**Writes**:
- `factory/doctor/scaffold.py`
- `tests/test_241_maintenance_boundary.py`
- `specs/241-scaffold-marker-context/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_241_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
