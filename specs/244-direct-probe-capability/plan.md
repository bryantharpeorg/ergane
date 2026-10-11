# Plan: Report parser-accepted direct mode explicitly

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: direct_probe.

- `factory/controlplane/verify.py:422` — `LLMProbe`

- `factory/controlplane/verify.py:422` — `LLMProbe` (actual integration/reuse boundary).
- `factory/controlplane/verify.py:1198` — `verify_controlplane_async` (actual integration/reuse boundary).

## US1 design

The parser accepts direct mode without a gateway, but LLMProbe.gather currently asserts a gateway exists. The public verify driver already catches unexpected probe exceptions; the defect is the missing attributable capability result, not a proven uncaught CLI crash. Return an explicit direct-mode gateway-key-management-unavailable finding through gather/evaluate and the actual public driver. Assert no gateway mint/completion request and no new direct-provider request. Preserve supported gateway verification, missing credentials and issued-key cleanup. Do not implement direct provider key management, alter deployed routing or claim gateway capability succeeded.

**Writes**:
- `factory/controlplane/verify.py`
- `tests/test_244_maintenance_boundary.py`
- `specs/244-direct-probe-capability/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_244_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
