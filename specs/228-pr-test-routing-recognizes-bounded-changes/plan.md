# Plan: Ordinary PR changes select their required test coverage

## Declared roots and current source

Refinement target: `/home/admin/ergane-ops/0.7/worktrees/227-attestation-228-adoption-282b2d0e`.
Specs root: `/home/admin/ergane-ops/0.7/worktrees/227-attestation-228-adoption-282b2d0e/specs`.
This isolated planning checkout starts at accepted buildout
`282b2d0e7b3b179bfa92eef9cc8e6222e1a54f86`; the factory's eventual target remains
`/home/admin/code/ergane-roadmap-target`. Active `ergane.yaml` declares
`uv run pytest -q`, the 1800-second local limit, the constitution and output-first
verification. Legacy `factory.yaml` contains the same full gate but lacks the
active timeout/output policy; it is not the source of a new gate.

Inspected sources (symbols govern over line hints):

- `scripts/ci_evidence/test_lanes.py:111` — `_validate_policy` validates the fixed route classes and measured families.
- `scripts/ci_evidence/test_lanes.py:440` — `select` binds event/base/head/checkout/policy and unions route classes; unknown paths select every extended family.
- `scripts/ci_evidence/test_lanes.py:436` — `_matches` uses fnmatch, whose star also matches slash; do not admit nested helpers as direct test modules.
- `scripts/ci_evidence/test-lanes.json` — only docs and README have routine-only routing; specs changes deliberately request validator qualification.
- `tests/test_219_test_lanes.py:64` — `_fixture_repo` exercises a real disposable Git history.
- `tests/test_219_test_lanes.py:225` — `test_selector_binds_git_event_policy_and_fails_closed` protects validator/image/unknown behavior.
- `factory/workgraph/models.py` imports `factory.mergequeue.models` and `factory.usage.models`; validator code imports WorkGraph types. These shared models are not ordinary leaf behavior.
- `factory/doctor/probes.py` imports `factory.usage.litellm_client`; preserve conservative coverage for this shared dependency.
- `factory/cli/main.py:54` — `_discover_nouns_with_failures` loads noun modules; shared CLI/import infrastructure remains conservative.
- `docs/ci/test-strategy.md` documents fresh inventory and complete regression. `.github/workflows/regression.yml` already declares weekly Monday 04:23 UTC regression plus manual/reusable execution; declaration is not proof a run occurred.

## Adoption after accepted227

227-US1 is accepted at protected `282b2d0e7b3b179bfa92eef9cc8e6222e1a54f86`.
This planning adoption adds the separately approved228 to the current selection;
it grants no hosted activation or pilot authority. The selector, policy and
inventory inputs are unchanged from the prospective100a04ef review. Frontmatter
requires accepted227 and229 before dispatch; preserve their workflow and policy
bytes. The approved story criteria and tasks remain unchanged.

**Trap — ordinary routing must retain accepted229.** The current strategy
already documents the separately approved D-064 planning-only exception.
Preserve that complete section, the required workflow, planning router and
229/185 policy controls while documenting the bounded ordinary-code table.
228 changes only its five declared paths. Do not replace the strategy file
with the old430f23e2 version or reinterpret D-063 as requiring full runtime
coverage for proven planning content. Conversely,229 does not activate the
ordinary selector or221's pilot; selection-count reductions are not hosted
latency qualification.

The observed PR729 opened-event null merge SHA and its slow head check belong
to the separate planning-route identity boundary. Do not widen228 to alter
`scripts/ci_evidence/planning_only.py`, its required job or its fallback.
Preserve current ambiguous-input refusals and the existing external schema.
Actual native and protected-push timings from metadataPR729 are observations
of that path, not evidence that228's ordinary routes executed on a hosted job.

**Trap — adopt the approved addition into the current release.** The protected
predecessor selection contains14 specs/42 stories including229, and omits228.
The earlier228 approval's14/42 count described its older proposed selection.
Adopt the union after accepted227:15 specs/43 stories, preserving all current
selected identities and229. Rebuild hashes, task/scenario counts, graph edges
and schedule projections from actual sources. Add228 to221's prerequisites
without changing landed story criteria. Keep historical admission evidence as
history; do not transplant the old release files or carry unrelated dirty
`tests/test_218_profile_validator.py` from the approved drafting checkout.

## US1: bounded routing amendment

Reuse the existing four route classes, JSON schema, selection booleans,
candidate identity and downstream inventory interfaces. Keep the six extended
family records, measured provenance, skip contracts and all markers unchanged.
No replacement runner, new role or dependency graph is required.

The first increment is bounded to these inspected areas:

| Changed path | Required addition beyond routine/live | Rationale and protection |
| --- | --- | --- |
| Direct Python modules in `factory/mergequeue/`, `factory/notify/`, `factory/usage/` | None, except shared inputs below | Queue decisions, notification behavior and usage accounting have routine module/CLI coverage. This does not classify unrelated factory packages. |
| `factory/mergequeue/models.py`, `factory/usage/models.py`, `factory/usage/litellm_client.py`, and those three packages' `__init__.py` | Validator family | Shared model imports, doctor dependency and package initialization can affect validator/CLI consumers; stricter overlaps win. |
| Direct root test modules `tests/test_NAME.py` | None, unless an existing stricter route matches | Every unmarked test executes in routine admission, including new files. Markers and assertions remain unchanged. |
| Existing validator implementation/tests and `specs/**`, including evidence artifacts | Existing validator family | Preserve the accepted corpus-input boundary. A realistic story patch can therefore be targeted rather than routine-only. |
| Existing image implementation/tests | Existing image family | Preserve real-image qualification. |
| Existing governing paths; shared pytest configuration/hooks/helpers/fixtures; CI evidence infrastructure | All extended families | Helpers, fixtures and conftest files do not become routine merely by resembling a test path. |
| Everything else, or unknown identity | All extended families | Future packages and unreviewed paths remain conservative; no blanket factory/tests allowlist. |

Use direct path segments for the new routine rules, not a recursive star.
Preserve stricter matches through union. At minimum, `conftest.py`, every nested
`conftest.py`, `pytest.ini`, `setup.cfg`, `tests/fixtures/**`, tests' shared
helpers and unclassified nested tests remain all-extended. Existing explicit
validator/image paths keep their behavior. `scripts/ci_evidence/**` remains
conservative except the existing explicit validator-driver route. Record the
fixed table in the existing strategy document; do not expand it to improve a
benchmark. Routine module/CLI coverage is retained in `tests/test_notify.py`,
`tests/test_usage_aggregate.py`, `tests/test_mergequeue_models.py`,
`tests/test_forge_landing.py` and `tests/test_ergane_cli.py`.

Derive the full affected path set from exact base/head. Disable Git rename
collapse (for example the existing name-only command with `--no-renames`) or
explicitly include both names. Exercise deletion of a sensitive input and a
rename from governing/unknown into routine-looking paths. Never substitute a PR
source head for the native merge-group checkout. Event/policy identity failures
keep today's complete selection.

Keep independent table-driven expectations in
`tests/test_228_pr_test_routing.py`; do not calculate expected classes with the
policy/matcher under test. Invoke the real selector CLI with small Git histories
for both pull-request and merge-group payload shapes. Include queue classifier,
notification and usage aggregation patches with new direct tests and docs; the
same patches plus specs evidence; shared models and package-init exceptions;
validator/image combinations; unknown/governing mixed patches; nested helpers,
conftest lookalikes, deletions/renames and malformed or stale identities.

Use existing inventory/verifier controls for exact roles and complementary
selected/deselected identities. A new direct test must be present and execute
in routine admission. Run existing 219 inventory/refusal tests unchanged.
Exercise selected envelopes with small real pytest collections; booleans alone
are not execution evidence. Add no full-corpus timing loop to ordinary tests.

**Writes**: `scripts/ci_evidence/test-lanes.json`,
`scripts/ci_evidence/test_lanes.py`, `tests/test_228_pr_test_routing.py`,
`docs/ci/test-strategy.md`, and
`specs/228-pr-test-routing-recognizes-bounded-changes/artifacts/us1-evidence.md`.
Policy writes are limited to routing. Selector changes are limited to direct
path recognition and complete changed-path handling. Existing 219 tests should
pass unchanged; no other production/test writes are assumed.

**Sizing**: roughly 8–20 KiB for policy/selector and focused tests, plus a few KiB
of compact evidence. Reuse small fixtures; do not copy the full inventory harness
or raw logs. Revisit decomposition if this becomes a dependency engine or an
independent test-performance repair. The 98,304-byte refusal is an emergency
bound, not a target. Run the attempt's exact `ergane check output` invocation
with its frozen base, scope and ceiling before the complete handoff suite and
again before return. Raw git bytes are not that measurement. Retain every
required test and negative control.

**Development checks**:
`uv run pytest -q tests/test_228_pr_test_routing.py tests/test_219_test_lanes.py tests/test_220_partition_inventory.py`.
Then the unchanged declared full handoff gate and independent pipeline.

## Evidence and release integration

Commit compact exact commands, candidate/policy hashes, independent expected and
actual family sets, focused/full gate outcomes and negative controls. Run the
same fixed patch matrix with predecessor and corrected policy, retaining cases
intentionally still full. Selection reduction is not measured PR latency.
Any existing timing observation names its real revision, policy, environment
and boundary; unavailable timings stay unknown. Do not divide serial time by
four and label it observed hosted time. Full logs remain outside the patch.

This September 29 user request selects routing-only planning for 0.7. Add 228 to
the planning selection and as a prerequisite of 221; keep accepted 219 evidence
unchanged. 227 and 228 have disjoint implementation writes and neither depends on
the other; this grants no dispatch. 221 consumes 219's selector with 228's
landed routing amendment and freezes its new digest before qualification and
the real pilot. Its 900-second, 0.70 and 1.20 thresholds remain unchanged.
222 uses that exact policy and complete regression. Local factory/handoff gates,
serial pushes, schedules, worker refresh and hosted/release activation are out
of scope. No decision-log write is needed for this bounded policy refinement.

## Named traps and capability evidence

- **Routine cannot erase dependencies**: shared queue/usage models feed the validator. Test stricter overlaps, mixed patches and both rename paths; unknown inputs remain complete.
- **Evidence is part of the patch**: preserve specs' validator route and test source-plus-tests-plus-evidence instead of promising routine-only work from a source-only fixture.
- **Same computation is not independent proof** (memory c42042d6-409a-4d08-b244-de4b52a6ee80): freeze expected selections separately, execute actual commands and corrupt identity/coverage independently.
- **Timeout is not performance-only** (memory 4c38d1c7-47ec-497b-9ca9-a1d9189154b0): preserve earlier assertion failures and the terminal timeout separately.
- **Shared-host residue is not fixture output** (memory 3157c0b3-9356-4999-ae27-ff968c118f87): use explicit disposable roots and before/after identities; never clean unrelated host state.
- **A schedule is not a run**: weekly regression already exists; GitHub schedule execution depends on its default branch. This story changes neither cadence nor release evidence.

The refinement skill and actual validator are available and used for planning.
Implementation, client follow-through and real hosted performance are not
executed by this review. Structural PASS cannot claim those capabilities.

## Refinement Record

```yaml
version: 1
reviewed_revision: 282b2d0e7b3b179bfa92eef9cc8e6222e1a54f86
stories:
  US1:
    tests:
    - path: tests/test_228_pr_test_routing.py
      status: new
      disposition: add
      assertion: Real CLI/Git/event controls prove the fixed patch matrix, shared-model precedence, both rename paths, conservative fallback and independently expected exact execution envelopes.
      decision: User-selected routing-only 0.7 scope on 2026-09-29; specs/228-pr-test-routing-recognizes-bounded-changes/spec.md FR-001 through FR-006.
    - path: tests/test_219_test_lanes.py
      status: existing
      disposition: preserve
      assertion: Six measured families, default-routine new tests, complete disjoint inventories, existing validator/image/unknown routes, identity failures and complete-regression evidence retain every control.
      decision: Preserve accepted 219-US4; 228 only adds reviewed path classification and complete changed-path handling.
    - path: tests/test_220_partition_inventory.py
      status: existing
      disposition: preserve
      assertion: Fresh collection, exact inventory identity, complete disjoint assignments, input binding and bounded workers remain unchanged.
      decision: Preserve accepted 220-US1.
    - path: tests/test_185_required_ci_headroom.py
      status: existing
      disposition: preserve
      assertion: Preserve accepted229 policy byte-for-byte; required test retains its planning/full route, triggers, locked setup, 60-minute deadline and missing/masked/short-deadline controls.
      decision: Preserve historical D-063 with approved D-064; no workflow or185 policy edit.
    preserved_behavior:
    - Every routine test executes; six extended families, markers, measured metadata, assertions and skip permissions remain unchanged.
    - Unknown/governing/ambiguous inputs require complete coverage with exact candidate/event/policy binding.
    - Full local handoff/factory gates, serial pushes, hosted protection and complete exact-candidate release regression remain required.
    - Accepted 219 stories, test controls, size safeguards and 221 performance thresholds retain their contracts.
    checks:
      development:
      - uv run pytest -q tests/test_228_pr_test_routing.py tests/test_219_test_lanes.py tests/test_220_partition_inventory.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator proves exact-head/native landing; 221 qualifies the amended policy and actual hosted thresholds; 222 requires complete exact-candidate regression and separate release authority.
    writes:
    - scripts/ci_evidence/test-lanes.json
    - scripts/ci_evidence/test_lanes.py
    - tests/test_228_pr_test_routing.py
    - docs/ci/test-strategy.md
    - specs/228-pr-test-routing-recognizes-bounded-changes/artifacts/us1-evidence.md
    shared_writes:
    - path: scripts/ci_evidence/test-lanes.json
      other_spec: 219-validator-optimization-preserves-fresh-evidence
      other_story: US4
      disposition: merge_order
      reason: Accepted whole-spec 219 precedes 228; retain families and evidence while amending routing.
    - path: scripts/ci_evidence/test_lanes.py
      other_spec: 219-validator-optimization-preserves-fresh-evidence
      other_story: US4
      disposition: merge_order
      reason: Accepted whole-spec 219 precedes 228; preserve identity and inventory contracts.
    - path: docs/ci/test-strategy.md
      other_spec: 219-validator-optimization-preserves-fresh-evidence
      other_story: US4
      disposition: merge_order
      reason: Accepted whole-spec 219 precedes 228; document the amended routing without changing cadence authority.
    - path: docs/ci/test-strategy.md
      other_spec: 229-planning-only-changes-run-planning-checks
      other_story: US1
      disposition: merge_order
      reason: Accepted229 precedes228; preserve its complete planning-only section and policy boundaries while documenting the approved ordinary routing table.
    open_questions: []
```
