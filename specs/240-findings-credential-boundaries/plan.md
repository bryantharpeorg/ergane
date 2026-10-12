# Plan: Accept benign task names in findings notes

## Reviewed source and reproduction

Reviewed accepted source: 94399cb530d11c7486cecb1fe1d661687193e39e (US3 runtime dd40f7923c190681d51f0d8e9ee74273a5aa5f4d is accepted and deployed). Recheck source anchors at the actual assignment base after current US4 delivery. This ordinary maintenance fix does not consume the deferred comparison/admission APIs or require a serial experiment. The approved credential_substring counterexample is `task-cleanup-queue-transition`: the current substring regex starts matching at the `sk-` inside `task-`. Private fixtures confirmed the real command refuses it; a standalone synthetic credential still refuses. No real credential is used.

- `factory/cli/nouns/findings.py:5` — live noun registration imports the CLI parser.
- `factory/cli/doctor.py:76` — live `_contains_secret` and neighboring sanitization helpers.
- `factory/cli/doctor.py:480` — live `findings_report_command`.
- `factory/doctor/cli.py:99` — retained `_contains_secret` and sanitization helpers.
- `factory/doctor/cli.py:150` — retained `_report_command`.
- `factory/doctor/store.py:167` — read-only transaction anchor: each `report` commits one finding/event transition.

## US1 design

Correct the live and retained findings credential boundaries with explicit token boundaries. Preserve the existing token body/length grammar and true refusals/redactions. Distinguish a token embedded in prose from the accidental substring inside the benign task identifier. Exercise standalone and punctuation-adjacent synthetic tokens, Unicode prose/boundaries, ordinary text and too-short text through independent expectations.

Use the actual root CLI against explicitly owned fresh stores for the benign summary/notes/refs cases, and directly exercise retained helper compatibility. The command currently commits valid earlier batch members before a later credential refusal. Meet the already-declared atomic batch contract by validating every entry before the first report write at both report boundaries; assert unchanged rows, events and occurrences on refusal. Do not redesign store transactions or broaden this into a repository-wide sanitization rewrite. Historical observation-ID redaction and true credential diagnostics remain meaningful.

**Writes**:
- `factory/cli/doctor.py`
- `factory/doctor/cli.py`
- `tests/test_240_maintenance_boundary.py`
- `specs/240-findings-credential-boundaries/artifacts/us1-evidence.md`

The regression file and compact evidence are new. Other cited files are read-only reuse anchors. Additional writes require refinement. Preserve meaningful old assertions; no new dependency/service, policy/gate/skip relaxation, runtime/sandbox/model or unrelated change.

**Development**: `uv run pytest -q tests/test_240_maintenance_boundary.py` plus affected findings-report, historical-ingest and redaction controls.
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, Kimi and actual protected speculative merge.

## Named traps

- **The live noun has its own helper**: changing only factory/doctor/cli.py leaves the actual findings report command unchanged. Exercise the registered root CLI and retained API separately.
- **A batch refusal is not a rollback**: report commits each transition. Prevalidate the whole batch before reporting; check the owned store's rows/events/occurrences rather than trusting exit1.
- **Synthetic credentials only**: fixtures use obviously synthetic token text; never read deployed credentials or emit token bytes in refusal output.
- **Timeout may mask assertions**: retain both facts (lesson 4c38d1c7-47ec-497b-9ca9-a1d9189154b0).
- **Owned fixtures**: assert before/after identities; never scan or clean ambient state (lesson 3157c0b3-9356-4999-ae27-ff968c118f87).
- **Unknown stays unknown**: focused checks are not full acceptance. Measure actual assembled output before full gates and return; reopen refinement if it does not fit comfortably below98304.
