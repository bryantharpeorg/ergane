# Protected activation review policy

This document is inert review material. It is not an executable workflow,
ruleset, activation command, or authorization to run the pilot.

## Authority and hash boundary

Preparation requires pinned, equal hashes for `.github/workflows/test.yml`
and `scripts/ci_evidence/test-lanes.json`, an Operator approval, and separate
correctness and plausibility evidence. Drift, a missing field, or absent
evidence refuses. The produced patch is inert: it is never applied to the live
workflow, ruleset, or secret surface. Forward and inverse patches are reviewed
and applied only to disposable copies.

Accepted 219-US4 lane policy remains unchanged. Selection supplies
`routine`, `validator`, `container`, and complete envelopes, including live
nodes, exact policy-bound retained identities, and new routine tests. Missing
or ambiguous event identity, checkout, changed path, or stale policy selects
the complete extended envelope. A post-filtered or foreign inventory is not
accepted.

## Required contexts and protected routes

`test` remains the sole required context. PR and native merge-group runs use
collection, the exactly four worker jobs, and the required aggregate step;
`ergane-buildout` and `main` pushes retain the exact `uv run pytest -q` serial
route. The stages are mutually exclusive. The local manifest gate remains
`uv run pytest -q`. No publication workflow changes.

Aggregate cannot succeed from skipped, cancelled, missing, or failed work.
Every worker must finish; the four concurrent workers complete before the
required aggregate. No workflow-level `concurrency` rule can cancel a current
native merge-group run. The current 229 planning route remains available.
Accepted 185, 219, 220, 229, and 230 evidence and protected workflow controls
are separate and remain authoritative.
