# Test lanes and complete regression

Routine admission is the default for every deterministic pytest node. Only the
six measured families declared in `scripts/ci_evidence/test-lanes.json` carry
`extended_regression`; a new test is therefore routine unless the policy names
its exact function family together with an owner, rationale, repeated post-US3
cost, and complete-regression route. Existing `live_*` markers remain a separate
role and keep their existing environment gates.

The roles and execution envelopes are deliberately different:

| Name | Exact contents |
| --- | --- |
| routine role | unmarked deterministic nodes |
| extended role | the policy's measured deterministic families |
| live role | nodes carrying one registered `live_*` marker |
| routine envelope | routine + live (live nodes may report their declared environment skip) |
| validator envelope | routine + live + `extended_regression and validator_corpus` |
| container envelope | routine + live + `extended_regression and container_image` |
| complete envelope | routine + every extended family + live |

`inventory` independently asks pytest for the complete, routine, extended,
validator, and container selections, then compares exact node IDs. It refuses a
zero, duplicate, foreign, blanket-marked, missing-family, category-only, unknown
live-marker, or changed-marker collection. Fresh parameters of the declared 219
member function inherit that family; adjacent functions do not.

```bash
uv run python scripts/ci_evidence/test_lanes.py inventory \
  --repo "$PWD" --output evidence/inventory.json
```

`select` requires an explicit Git top-level, locally available base and head,
the checked-out head/tree, an agreeing event identity, and the event's policy
digest. Routine always runs. Declared validator or image paths add only that
category. An absent, stale, ambiguous, unavailable, unknown, or governing input
sets `run_all_extended` and both category booleans; output is fixed JSON, never a
shell expression.

Complete qualification is always unfiltered `uv run pytest -q`. Loading
`scripts.ci_evidence.test_lanes` records every node's setup/call/teardown outcome,
duration, skip reason, exact candidate, policy, and workflow attempt. Pytest also
writes JUnit, combined terminal text, and its raw status. `verify` independently
re-reads Git and policy, then requires exact agreement among inventory, recorder,
JUnit node properties/outcomes, terminal completion packet, status, revision,
tree, run ID, and attempt. Any missing, stale, failed, incomplete, foreign,
unexpectedly skipped, xfailed, or cross-attempt input yields `HOLD`.

`.github/workflows/regression.yml` provides manual, scheduled, and reusable
complete evidence with `contents: read` only. It retains raw inputs, the verified
packet, and a SHA-256 manifest for 30 days. Its successful packet grants no release
or external-mutation authority. The active PR/merge-group workflow remains
unchanged; downstream 221 owns routine-check activation and 222 owns consumption
of exact-candidate complete evidence.
