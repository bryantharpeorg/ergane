# Plan: Resolve the live owner when the bare roadmap has completed

## Reviewed source

Reviewed source: b2d5368624ed8cd782a2c34bff564e34f760f4de. Recheck the actual assignment base. Counterexample: closed_bare_roadmap.

- `factory/roadmap/discovery.py:364` — `_find_bare_workflow`
- `factory/roadmap/discovery.py:560` — `resolve_roadmap`

## US1 design

Distinguish closed from live bare runs at the existing discovery boundary. Keep schedule cadence/ownership facts and running bare priority. Own all fake clients and histories; do not signal or alter a live schedule.

**Writes**:
- `factory/roadmap/discovery.py`
- `tests/test_245_maintenance_boundary.py`
- `specs/245-live-roadmap-discovery/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_245_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
