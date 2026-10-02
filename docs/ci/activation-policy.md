# Protected activation review policy

This document is inert review material.  It is not an executable workflow, a
ruleset, or an activation command.

## Hash and authority boundaries

- `.github/workflows/test.yml` and `scripts/ci_evidence/test-lanes.json`
  must match the hash-bound proposal before preparation continues.
- `scripts/ci_evidence/test-lanes.json` is immutable in this patch.  It
  supplies the accepted 219-US4 `routine_only`, validator-corpus,
  container-image, and `all_extended` routing.
- Missing approval, changed hashes, absent correctness or absent
  plausibility evidence refuse preparation.  A PASS or packet is never
  authority to run the pilot or change hosted gating.

## Active PR and native merge-group envelope

Active PR and merge-group work follows: selection, complete fresh
collection, exactly four workers, completion of every worker, then the
`test` aggregate.  Routine admission is unconditional.  New routine tests
are selected by fresh collection, never by a stale node list.  Missing or
ambiguous event identity, revision, changed-path class or stale policy
selects the complete extended envelope.  Selected node identities must
equal that envelope and retained identities must equal its exact complement.

## Preserved protected routes

- 185's locked setup, triggers, 60-minute deadline, and failure/masked-output
  controls remain authoritative for the preserved serial route.
- 229's planning route remains separate; its checkout/source lineage, hashes,
  corpus and full-runtime fallback controls are not weakened.
- 220's strict shadow execution and same-tree parity controls remain separate
  qualification evidence.  The proposed active DAG is mutually exclusive and
  has at most four workers.
- 230's quoted checkout input, failed-child reporting, and always-run
  per-run/attempt/job upload controls carry into the proposed active route.

- `ergane-buildout` and `main` pushes keep the serial `uv run pytest -q`
  route.
- The local manifest gate remains `uv run pytest -q`.
- `pull_request`, `merge_group`, and both push branches remain triggers.
- The required check remains the single `test` context.  A skipped,
  cancelled, missing, or failed collection or worker is never success.
- The four worker partitions finish before `test` aggregation and
  explicitly report skipped, cancelled, and missing dependencies as
  failure.
- No `concurrency` group may cancel a current native merge-group run.
- The current 229 planning route remains available.  Identity failures
  still fall back to full serial verification.
