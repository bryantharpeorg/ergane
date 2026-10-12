# Plan: Bound status reads and report transport failures

## Reviewed source

Reviewed accepted source: 94399cb530d11c7486cecb1fe1d661687193e39e (US3 runtime dd40f7923c190681d51f0d8e9ee74273a5aa5f4d is accepted and deployed). Recheck source anchors at the actual assignment base after current US4 delivery. This ordinary maintenance fix does not consume the deferred comparison/admission APIs or require a serial experiment. Counterexample: status_read_bound.

- `factory/workgraph/cli.py:810` — `_query_status`
- `factory/cli/nouns/build.py:1432` — `_query_status`


- `factory/cli/nouns/build.py:445` — `_live_spend`


- `factory/workgraph/cli.py:873` — `_live_spend`

## US1 design

Cover both the current factory.cli.nouns.build status path and retained factory.workgraph.cli path. Bound connect, describe, exact completed-run result, and query at the application boundary. The current registered CLI describes first, binds the described run, and calls result(follow_runs=False); the retained surface queries then describes. Preserve both control flows. Bound the optional live-spend describe and heartbeat converter.decode awaitables too. Declare a finite total application deadline and ensure nested optional reads cannot reset it into an unbounded total. Tests must stall each actual asynchronous read separately, including completed-result acquisition and optional heartbeat decoding. Preserve each surface's existing transport exit and supported query-refusal/degraded JSON and human contracts. Own fake awaitables and assert their cancellation/finally cleanup, including outer cancellation. Tests may use an injected short deadline through a declared local seam; do not wait for a long real outage or claim a measured infinite real-SDK hang. Unknown spend stays unavailable. Keep the bounded helper inside the declared existing modules; any new helper file requires refinement.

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

- **Completed result is a real read**: US3 adds result(follow_runs=False) on the exact described run. A timeout fix that covers only connect/query/describe leaves this new path hanging. Preserve original completion facts and the unavailable-result fallback; never switch back to an unbound latest-run query.
- **Optional decode can stall**: both live-spend helpers await the data converter after describe. Bound the whole optional operation and keep unavailable spend unknown; outer cancellation must propagate after owned cleanup.
- **Local timeout is not an SDK exception**: retain dynamic Temporal guard discovery and its unknown-exception negative control. Translate a real local deadline at its own boundary without misclassifying it as a workflow query refusal.

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
