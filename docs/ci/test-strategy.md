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

`.github/workflows/regression.yml` supplies manual, scheduled and reusable
regression with `contents: read`. It retains raw inputs, verdict and hashes for
30 days; PASS grants no release authority. PR/merge checks stay unchanged until
221 activates routine admission; 222 consumes exact-candidate complete evidence.

## Planning-only required route

An operator-approved exception lets the unchanged `test` job run
`scripts/ci_evidence/planning_only.py` on PR, native merge-group and protected
push events. The closed allowlist is one feature's `spec.md`, `plan.md`, or
`tasks.md`; `docs/operator-release-2026-09-19/release-packages.json`,
`release-dag.json`, and a direct Markdown planning document in that same release
directory. Renames/deletions, executable or type changes, mode changes,
symlinks, unknown paths, code, tests, helpers, standards, manifest, lock or
configuration file selects—the literal, unfiltered `uv run pytest -q` fallback.

The router receives the checkout step's exact commit as an explicit input. A PR
with absent or null merge metadata may use planning checks only when that input,
the actual clean checkout/tree, the complete base/source/tested commit objects and
the ordered two-parent base/source merge proof all agree. A present merge SHA,
native merge-group head and protected-push head must agree with the same input;
contradictions and uncertain identity retain the unchanged fallback. The router
reads a complete NUL-delimited Git diff; no diff or no identity permits no
exception.
Before routing, the required workflow executes its bounded 229 integrity phase.
Planning content uses the supported validator, task-aware derivation, content
fingerprints, corpus/release reconciliation, cross-epic dependency and graph-edge
comparison, and schedule projections. A required control missing content, hash,
count, dependency, landed-story identity or schedule ordering and failing full
`pytest` runs fails `test`, never circularly passes through a green fallback.
The fallback remains literal `uv run pytest -q`; it forwards the child's normal
stdout/stderr and preserves its exact status. Evidence records the event,
commits, complete changed paths, selected checks, child exit status and observed
duration without raw events, environment values or an avoided-time claim. An
always-run pinned upload preserves that machine-readable report for successful and
failed routes under a run/attempt/job-specific name for seven days, and missing
evidence fails the required job. The shadow workflow remains optional and
disabled; local fixtures do not establish hosted route qualification or a later
pilot threshold.
