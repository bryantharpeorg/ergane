# Plan: Distinguish scaffold blanks from documentation mentions

## Reviewed source and reproduction

Reviewed source: 3afee29924c66536a6a03882064b726ad2e0a1c6. Recheck the actual assignment base. The approved scaffold_mention counterexample is prose documenting the inline token the marker constructed from `"ERGANE-" + "TODO" + ":"`. Private fixtures confirmed that both this mention and an actual unchecked mandatory blank are scanned and block derive today.

- `factory/doctor/scaffold.py:284` — `scan_sentinels`.
- `factory/spec/layers.py:86` — read-only `_scan_sentinels_in_trio` consumer.
- `factory/spec/composition.py:243` — read-only informational sentinel reporting.
- `factory/cli/nouns/spec.py:208` — read-only `_derive_command` refusal consumer.

## US1 design

Derive mandatory-blank syntax from actual current generator output. Classify actual blank lines, including the unchecked task form, while distinguishing prose, inline quotations and closed fenced examples. Exercise all three authored documents and generated worked/partial/skeletal/demo output. Documentation context must not swallow a later genuine blank; treat unterminated examples conservatively.

Keep the existing boundary split: validation reports sentinels as information and derives its verdict from refusals; the real derive command refuses actual blanks. This correction changes classification, not validation severity or exit policy. Test the registered derive command and library report independently, with an otherwise valid complete baseline. Do not suppress the sentinel layer, remove generated placeholders, loosen scenario coverage or alter consumer code merely to make an assertion pass.

**Writes**:
- `factory/doctor/scaffold.py`
- `tests/test_241_maintenance_boundary.py`
- `specs/241-scaffold-marker-context/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Other cited files are read-only reuse anchors. Additional writes require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_241_maintenance_boundary.py` plus affected scaffold, spec-validation, derive and demonstration controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **The unfixed scanner reads this plan too**: construct the literal marker in fixtures by concatenating the three strings shown above. A contiguous token in this authored trio blocks dispatch before this story can correct it.

- **Information and refusal are different contracts**: a sentinel does not make the validator fail today. Preserve informational reporting and derive refusal separately; assert actual channels and exits.
- **Quoted text is not every blank**: use literal documentation mentions beside actual generated mandatory blanks. Do not implement this by dropping the whole layer or erasing placeholders.
- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
