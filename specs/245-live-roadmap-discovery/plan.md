# Plan: Resolve the live owner when the bare roadmap has completed

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: closed_bare_roadmap.

- `factory/roadmap/discovery.py:364` — `_find_bare_workflow`
- `factory/roadmap/discovery.py:560` — `resolve_roadmap`

- `factory/roadmap/discovery.py:381` — `_find_owning_schedule` (actual integration/reuse boundary).

## US1 design

Inspect the status returned by the bare workflow's existing describe read before awarding live ownership. RUNNING keeps its current priority; known closed statuses continue down the same schedule/latest-run ladder. Missing or unrecognized status is unavailable information, not proof of a closed run. Retain actual schedule cadence/owner fields. The bare rung already propagates every RPCError except NOT_FOUND; schedule enumeration currently catches all RPCError as unsupported, so exercise those actual rungs too. Limit supported fallback to the meaningful NOT_FOUND/UNIMPLEMENTED cases and preserve namespace/access/transport failures rather than fabricating an empty floor. Use owned fake clients and exact lookup counters; never signal, alter or create a live schedule.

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
