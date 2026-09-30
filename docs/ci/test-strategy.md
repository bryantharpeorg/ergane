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

## Planning-only CI exception

Spec 229 has one bounded exception to D-063's unconditional serial requirement.
The required `test` job always runs `scripts/ci_evidence/planning_only.py`. That
route admits only *direct* files named

```text
specs/<feature>/spec.md
specs/<feature>/plan.md
specs/<feature>/tasks.md
docs/operator-release-2026-09-19/release-packages.json
docs/operator-release-2026-09-19/release-dag.json
docs/operator-release-2026-09-19/<direct>.md
```

`specs/**` and `docs/**` are not exemptions. Both sides of a rename, executable
or type-mode changes and symlinks are classification inputs. Code, tests,
helpers, standards, configuration, CI surfaces and unknown paths, including a
mixed change set, retain the literal `uv run pytest -q` fallback. An empty,
truncated, unreadable, dirty or ambiguous event path is also full-suite, not an
implicit planning approval.

Planning identity comes from the raw event plus the checked-out commit: PR
source/base/merge are distinct, merge-group base/head are native, and protected
push uses before/after with the exact checkout. `validate_spec`, task-aware
derivation, landed fingerprint comparison, corpus reconciliation and release
selection/DAG/schedule checks run from the candidate. Findings remain typed;
semantic review is still explicitly unavailable. The command emits bounded,
identity-bearing JSON evidence and propagates every required-check failure.
