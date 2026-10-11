# Plan: Bound status reads and report transport failures

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: status_read_bound.

- `factory/workgraph/cli.py:810` — `_query_status`
- `factory/cli/nouns/build.py:1409` — `_query_status`

- `factory/cli/nouns/build.py:1409` — `_query_status` (actual integration/reuse boundary).
- `factory/cli/nouns/build.py:445` — `_live_spend` (actual integration/reuse boundary).
- `factory/workgraph/cli.py:810` — `_query_status` (actual integration/reuse boundary).

## US1 design

Cover both the current factory.cli.nouns.build status path and retained factory.workgraph.cli path. Bound connect, query and describe explicitly at the application boundary, including the additional describe inside optional live-spend acquisition. Declare finite deadlines and ensure nested optional reads cannot make the total unbounded. Preserve each surface's existing transport exit and supported query-refusal/degraded JSON and human contracts. Own fake awaitables and assert their cancellation/finally cleanup, including outer cancellation. Tests may use an injected short deadline through a declared local seam; do not wait for a long real outage or claim a measured infinite real-SDK hang. Unknown spend stays unavailable. Keep the bounded helper inside the declared existing modules; any new helper file requires refinement.

**Writes**:
- `factory/workgraph/cli.py`
- `factory/cli/nouns/build.py`
- `tests/test_246_maintenance_boundary.py`
- `specs/246-bounded-build-status/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_246_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
