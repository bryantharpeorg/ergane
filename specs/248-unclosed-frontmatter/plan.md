# Plan: Diagnose an unclosed frontmatter fence

## Reviewed source

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. Counterexample: unclosed_frontmatter.

- `factory/spec/layers.py:121` — `_check_frontmatter`

- `factory/spec/composition.py:65` — `validate_spec` (actual integration/reuse boundary).

## US1 design

Diagnose an unmatched leading frontmatter opener at the actual validation layer before the conservative roadmap reader collapses it to absence. Keep the roadmap reader's Draft fallback unchanged; this fix belongs to factory.spec.layers. Use complete owned spec/plan/tasks siblings and required corpus context for actual validator integration. Legitimately absent and properly closed headers remain supported, and delimiter text elsewhere in body/fenced prose is not a leading header. Preserve subsequent layer findings and checked/skipped reporting; the initial layer reproduction never proved whole-trio validation passed.

**Writes**:
- `factory/spec/layers.py`
- `tests/test_248_maintenance_boundary.py`
- `specs/248-unclosed-frontmatter/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Additional paths require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_248_maintenance_boundary.py` plus affected existing controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
