# Test lanes and complete regression

Every new deterministic test defaults to routine. Only the six measured families
in `scripts/ci_evidence/test-lanes.json` carry `extended_regression`, with an owner,
rationale, repeated post-US3 timings and qualification route. Existing `live_*`
markers retain their environment gates.

| Name | Exact contents |
| --- | --- |
| routine role | unmarked deterministic nodes |
| extended role | the policy's measured deterministic families |
| live role | nodes carrying one registered `live_*` marker |
| routine envelope | routine + live (live nodes may report their declared environment skip) |
| validator envelope | routine + live + `extended_regression and validator_corpus` |
| container envelope | routine + live + `extended_regression and container_image` |
| complete envelope | routine + every extended family + live |

`inventory` independently collects complete, routine, extended, validator and
container selections. Exact IDs must partition completely, without duplicates,
foreign nodes, empty families or marker drift. New parameters inherit their
declared family; adjacent unmarked functions remain routine.

```bash
EVIDENCE_DIR=$(mktemp -d)
uv run python scripts/ci_evidence/test_lanes.py inventory \
  --repo "$PWD" --output "${EVIDENCE_DIR}/inventory.json"
```

Keep generated evidence outside the checkout. Qualification refuses tracked
changes and untracked inputs, and rechecks the candidate after collection.
Skip permissions come from active pytest conditions or the policy's named
node/reason/environment contracts; a live marker alone grants no skip permission.

`select` binds the explicit Git root, available base/head, checkout, event and
policy digest. Routine always runs; known validator/image paths add that category.
Missing, malformed, stale, ambiguous, unknown or governing inputs select all
extended work. Outputs are fixed JSON booleans and family IDs.

Complete qualification runs unfiltered `uv run pytest -q` with the explicit
`scripts.ci_evidence.test_lanes` plugin, results and JUnit options shown in the
workflow. Retain terminal text and the real exit status. `verify` reconciles
fresh collection, phase outcomes/durations, JUnit IDs, terminal hash, status,
candidate/tree, policy and workflow attempt. Missing, malformed, stale, failed,
incomplete, foreign, unexpected-skip or xfail evidence yields `HOLD`.

`.github/workflows/regression.yml` provides manual, scheduled, and reusable
complete evidence with `contents: read` only. It retains raw inputs, the verified
packet, and a SHA-256 manifest for 30 days. Its successful packet grants no release
or external-mutation authority. The active PR/merge-group workflow remains
unchanged; downstream 221 owns routine-check activation and 222 owns consumption
of exact-candidate complete evidence.
