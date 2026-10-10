# Plan: Retain terminal non-success of required checks

## Reviewed source

Reviewed source: b2d5368624ed8cd782a2c34bff564e34f760f4de. Recheck the actual assignment base. Counterexample: terminal_required_check.

- `factory/mergequeue/models.py:186` — `PrSnapshot`
- `factory/mergequeue/models.py:432` — `_failing_check_names`
- `factory/mergequeue/classify.py:55` — `classify`
- `factory/mergequeue/rejection.py:53` — `rejection_cause`

## US1 design

Trace the actual required check through parsing, classification and rejection. Preserve factual terminal conclusion and existing conflict/base-movement behavior. If an additive typed field is needed, update explicit payload declarations and legacy round-trip controls rather than weakening guards. No new retry policy or operator escalation answer.

**Writes**:
- `factory/mergequeue/models.py`
- `factory/mergequeue/classify.py`
- `factory/mergequeue/rejection.py`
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
