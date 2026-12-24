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

```text
factory/mergequeue/*.py, factory/notify/*.py, factory/usage/*.py,
tests/test_*.py                                  -> routine
factory/{mergequeue,notify,usage}/__init__.py,
factory/{mergequeue,usage}/models.py,
factory/usage/litellm_client.py                  -> validator
specs/**, existing validator paths               -> validator
Dockerfile, container/**, existing image tests   -> container
policy/selector/CI workflow, pyproject, lock,
other configuration or unclassified path         -> complete fallback
```

A basename star is direct-only: `tests/test_new.py` is routine, while
`tests/helpers/test_new.py` and a nested `factory/mergequeue/conftest.py` remain
fallbacks. The selector takes both names of every deletion and rename
(`--no-renames`), unions all affected route classes, and lets exact
validator/image/shared-package matches override the matching routine rule. Thus a
merge-queue, notify, or usage source/test/docs patch is routine-only; a shared
model or package-init patch adds validator; evidence under `specs/` keeps that
same family; an image patch adds container; a governing or unknown path (including
root/nested conftest and helpers) adds all extended families. A merge-group event
uses the same exact native checkout binding as a pull-request event. This is only
a candidate selector, not PR activation: complete regression remains the release
contract.

Complete qualification runs unfiltered `uv run pytest -q` with the explicit
`scripts.ci_evidence.test_lanes` plugin, results and JUnit options shown in the
workflow. Retain terminal text and the real exit status. `verify` reconciles
fresh collection, phase outcomes/durations, JUnit IDs, terminal hash, status,
candidate/tree, policy and workflow attempt. Missing, malformed, stale, failed,
incomplete, foreign, unexpected-skip or xfail evidence yields `HOLD`, and `verify`
prints the first 20 reasons on stderr; its output file holds all of them.

`.github/workflows/regression.yml` supplies manual, scheduled and reusable
regression with `contents: read`. It runs the whole suite on one runner, so its job
limit is 180 minutes. It retains raw inputs, verdict and hashes for 30 days; PASS
grants no release authority. PR/merge checks stay unchanged until 221 activates
routine admission; 222 consumes exact-candidate complete evidence.

## Temporary files

A session started without `--basetemp` makes its own `pytest-ergane-*` folder in
the system temp directory and removes it when it ends, passed or failed. To look
at what a failing test left behind, run it with `ERGANE_KEEP_PYTEST_TMP=1`, which
prints the folder it kept, or name your own folder with `--basetemp`, which is
never removed. A session that a signal stops leaves its folder behind. That
includes the SIGTERM that `timeout 600 pytest ...` sends when the time runs out,
as well as SIGKILL. Ctrl-C is not affected: pytest ends normally and cleans up.

## Tests that hang

`tests/conftest.py` fails a test by name when its setup, call or teardown is
still running after 300 seconds for an async test, or 1,500 for a synchronous
one, and the session goes on. A Temporal worker whose test server has died never
raises, so without this one test held its whole partition until the worker limit.
Synchronous tests get longer because one takes about ten minutes. Before that,
`faulthandler_timeout` in `pyproject.toml` prints every thread's stack after 900
seconds. Both come before a hosted worker is stopped at 2,400, unless the hang
starts late in its partition. The `live_*` tiers wait on real services and get
no limit from the suite. Set
`ERGANE_TEST_PHASE_LIMIT_S=0` to turn the limits off while debugging.

## Planning-only required route

An operator-approved exception lets the unchanged `test` job run
`scripts/ci_evidence/planning_only.py` on PR, native merge-group and protected
push events. The closed allowlist is one feature's `spec.md`, `plan.md`, or
`tasks.md`; `docs/operator-release-2026-09-19/release-packages.json`,
`release-dag.json`, and a direct Markdown planning document in that same release
directory. Renames/deletions, executable or type changes, mode changes,
symlinks, unknown paths, code, tests, helpers, standards, manifest, lock or
configuration file selects—the literal, unfiltered `uv run pytest -q` fallback.

The router binds the event's explicit base/source/tested identities to the checked
checkout, requiring full Git history so the base remains available, and reads a
complete NUL-delimited Git diff; no diff or no identity permits no exception.
For opened PRs whose event omits or nulls `merge_commit_sha`, the router accepts the
exception only when the workflow supplies the exact checkout commit, that commit and
its base/source are available, actual HEAD and the worktree/tree match, and the tested
merge has exactly the declared base then source parents. A present merge SHA and every
native merge-group/push identity must agree with the supplied checkout. Missing,
stale, malformed, contradictory, dirty, untracked, wrong-parent or source-substituted
proof retains the unchanged literal `uv run pytest -q` fallback and its reason.
Before routing, the required workflow executes its bounded 229 integrity phase.
Planning content uses the supported validator, task-aware derivation, content
fingerprints, corpus/release reconciliation, cross-epic dependency and graph-edge
comparison, and schedule projections. A required control missing content, hash,
count, dependency, landed-story identity or schedule ordering and failing full
`pytest` runs fails `test`, never circularly passes through a green fallback.
Landed identity is a base fact, not a statement about the candidate. The guard
reads the supported landing reader with `fetch=False` against the event's exact
validated base commit, checks the reader's own reference resolver (including
local branches and tags named `origin/<SHA>`) and refuses conflicting aliases,
shallow history, unreadable commits, failed lookups and malformed or unreachable
returned identities before treating an empty landing set as valid. A failed
base-spec read is absence only when the exact base tree has no such entry;
an existing unreadable blob fails the named check, while a new trio remains
eligible for admission.
Every base story key remains required, but only stories actually landed at that
base keep their criterion, implemented-requirement and Work Graph fingerprints.
Moving branches, candidate-only attribution and candidate frontmatter cannot
erase or add those base facts. Unavailable evidence fails the named planning
check; it never becomes a planning PASS or an authorization to bypass the
literal fallback contract.
Evidence records the event, commits, complete changed paths, selected checks,
child exit status and observed duration without an avoided-time claim. The shadow
workflow remains optional and disabled. The required route's stdout and stderr forward
the fallback child's real output without changing its status, and an always-run pinned
upload preserves the machine-readable route report for successful and failed routes with
seven-day retention. A missing report or upload failure cannot turn a failed test into
success, and this local evidence is not a claim about a hosted failure or qualification.

The partitions run on `ubuntu-24.04`, which has no `bwrap`, so every test that starts a
real sandbox skips there. The `boundary` job runs those modules on `ubuntu-26.04`, whose
packaged `bwrap` can mount the overlay a node's sandbox needs. It loads
`container/ergane-bwrap.apparmor`, starts one sandbox inside another, and fails when a
test skips because the sandbox is missing or unusable. `test` needs it on every route
except planning-only. `scripts/ci_evidence/boundary.py` lists the modules, and
`tests/test_boundary_job.py` refuses a new one that is missing from the list.

To re-run the required workflow, choose "Re-run all jobs". Every artifact is bound to the
attempt that produced it. Once the route has succeeded, "Re-run failed jobs" keeps it and
its collection, which the new attempt cannot use, so that re-run cannot pass. The `test`
job says so in an annotation when it finds no route report for its own attempt.
