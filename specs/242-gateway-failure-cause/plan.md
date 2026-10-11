# Plan: Retain a bounded, sanitized upstream failure cause

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: gateway_diagnostic.

- `factory/controlplane/verify.py:422` — `LLMProbe`

- `factory/controlplane/verify.py:168` — `_llm_client_factory` (actual integration/reuse boundary).
- `factory/usage/litellm_client.py:108` — `LiteLLMClient` (actual integration/reuse boundary).

## US1 design

Exercise LLMProbe.gather and its actual failure finding through httpx.MockTransport, retaining the approved HTTP503/body counterexample. Preserve the status and failed outcome while adding a bounded sanitized upstream explanation. Redact synthetic master/scoped credentials from body, exception text and URL-bearing diagnostics before rendering; preserve independent useful nonsecret text. Cover malformed JSON, HTML/nontext and oversized responses without an unbounded diagnostic. Keep success, timeout, empty/unusable completion and per-alias behavior meaningful. Exercise the issued key's existing revoke/close lifecycle on success and failure. Reuse suitable current redaction behavior; do not introduce a new provider integration or change gateway resolution as part of this fix.

**Writes**:
- `factory/controlplane/verify.py`
- `tests/test_242_maintenance_boundary.py`
- `specs/242-gateway-failure-cause/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_242_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
