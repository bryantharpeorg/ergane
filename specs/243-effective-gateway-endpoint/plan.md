# Plan: Use one effective gateway for the complete probe

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: gateway_split.

- `factory/controlplane/verify.py:168` — `_llm_client_factory`
- `factory/controlplane/verify.py:422` — `LLMProbe`

- `factory/usage/litellm_client.py:108` — `LiteLLMClient` (actual integration/reuse boundary).
- `factory/controlplane/resolve.py:137` — `resolve_llm_gateway` (actual integration/reuse boundary).

## US1 design

Resolve the effective gateway endpoint and matching credential context once for the complete LLM probe. The real LiteLLMClient.from_env is environment-first, while the existing fallback completion transport uses the declared URL; fixing only a fake admin client will miss the defect. Carry the resolved context through issue/info/spend/completion/revoke and close, across every alias and success/failure path. Use the real resolver with owned environment/config and MockTransport fixtures to assert actual request destinations, including teardown. Preserve absent-environment declared fallback, configuration failures, model aliases and credential redaction. Do not force config over environment or mutate global process configuration to make two reads agree.

**Writes**:
- `factory/controlplane/verify.py`
- `tests/test_243_maintenance_boundary.py`
- `specs/243-effective-gateway-endpoint/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_243_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
