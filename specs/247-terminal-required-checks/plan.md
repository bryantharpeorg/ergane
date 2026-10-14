# Plan: Retain terminal non-success of required checks

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: terminal_required_check.

- `factory/mergequeue/models.py:186` — `PrSnapshot`
- `factory/mergequeue/models.py:432` — `_failing_check_names`
- `factory/mergequeue/classify.py:55` — `classify`
- `factory/mergequeue/rejection.py:53` — `rejection_cause`

- `factory/workgraph/workflow.py:4850` — `_poll_landing` (actual integration/reuse boundary).
- `factory/mergequeue/gh.py:241` — `poll_pr` (actual integration/reuse boundary).

## US1 design

Trace the complete parser -> classify -> EpicWorkflow._poll_landing -> rejection/evidence path. Merely putting CANCELLED/TIMED_OUT names in failing_required_checks would route CHECKS_FAILED into automatic recovery and NODE_CODE attribution. Retain exact check names/conclusions in additive defaulted typed evidence and make the workflow's terminal handling explicitly preserve execution failure without automatic code retry, debugger promotion, free rebase or unchanged requeue. Preserve real ordinary FAILURE and conflict/base-movement facts, including mixed observations; never hide an assertion failure behind a timeout. Keep the existing closed QueueOutcome vocabulary meaningful; an execution-cause field can distinguish terminal CHECKS_FAILED without redefining STALLED or claiming MERGED.

Identify actual required contexts through the existing forge observation boundary rather than treating every optional rollup entry as required or hardcoding an arbitrary check. The owned fixture uses the real required test context. Extend the existing GhClient read/parser only if required to carry that observation, retaining attributable missing/provider-error readings and avoiding a new forge abstraction or service. Pending/absent/unneeded checks remain distinct; a skipped mandatory test grants no acceptance. Assert actual workflow activity/recovery calls with owned snapshots so a parser-only test cannot pass the story.

Use the factory's real Temporal converter for old/new PrSnapshot, ObservedOutcome and affected landing records, retaining all original required fields and explicit payload declarations. Preserve the five-member queue guard; any additive rejection cause needs meaningful round-trip and consumer tests. Prove replay/old-snapshot behavior through the actual workflow boundary; introduce deterministic versioning only if command history changes for a previously recordable payload. No live question answer, automatic unchanged requeue, new retry policy, production cancellation or escalation service is authorized.

**Writes**:
- `factory/mergequeue/models.py`
- `factory/mergequeue/classify.py`
- `factory/mergequeue/rejection.py`
- `factory/mergequeue/gh.py` (bounded existing observation read/parser, only if required)
- `factory/workgraph/workflow.py` (landing consumer only)
- `tests/test_mergequeue_models.py` (preserve closed queue vocabulary and meaningful old assertions)
- `tests/test_247_maintenance_boundary.py`
- `tests/test_temporal_payload_shape.py`
- `specs/247-terminal-required-checks/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_247_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
