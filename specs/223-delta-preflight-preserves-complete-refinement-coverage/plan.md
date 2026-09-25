# Plan: A delta preflight preserves complete refinement coverage

## Source and architecture

Rechecked the failure and cited seams on accepted `ergane-buildout` at
`22daedd6f28a46025e05d76d18a65e183e25a76e`. Symbol names govern; line numbers
are checked hints.

- `factory/workgraph/models.py:253` — `WorkGraph` is the additive compiled
  artifact and Temporal input; new fields require backward-compatible defaults.
- `factory/workgraph/models.py:638` — `validate_workgraph` is the pure dispatch
  shape gate and must reject contradictory runnable/satisfied identity.
- `factory/workgraph/delta.py:74` — `derive_delta` already owns the accepted
  baseline and exact landing commits, so it is the only source of subtraction
  provenance.
- `factory/workgraph/cli.py:299` — derive serialization must persist the
  additive field.
- `factory/workgraph/cli.py:715` — the legacy loader must round-trip the
  additive field.
- `factory/cli/nouns/build.py:280` — the shipped `ergane build start` loader
  must preserve the same field.
- `factory/spec/refinement.py:390` — `check_refinement_record` currently treats
  runnable delta nodes as the complete declaration and emits the reproduced
  `extra US1` refusal.
- `factory/workgraph/preflight.py:299` — both direct and roadmap callers use
  `prompt_assembly_preflight`; preserve that single shared boundary.

The full graph and complete refinement record pass twice; the generated
US2-only 219 delta fails twice with the same `extra US1` finding. No workflow or
model call was created. Standard library and existing pytest suffice; no new
dependency or service is approved.

## US1: approach, ownership and checks

Extend the compiled graph additively with a closed satisfied-story account
(story key to exact landing revision, or an equivalently strict representation).
Populate it in `derive_delta` only for unchanged baseline stories actually
subtracted. Preserve it through every JSON loader and Temporal serialization.
Graph validation rejects invalid keys/revisions and overlap with runnable nodes.

Coverage uses runnable story keys plus the satisfied account. This keeps the
version-1 record's exact full-spec coverage contract while prompt assembly still
iterates only runnable nodes. A graph with no satisfied account behaves exactly
as before: a full graph whose nodes cover the record passes, while a legacy or
hand-trimmed remainder leaves an extra record story and refuses. Do not solve
the failure by allowing arbitrary record supersets.

Exercise the actual chain: pure delta derivation, artifact serialization and
both supported loaders, graph validation, direct-build preflight and roadmap
preflight. Include negative controls for absent provenance, malformed revisions,
runnable/satisfied overlap, missing record stories and invented record stories.
Assert no workflow/model seam is reached on refusal and no satisfied story is
present in the runnable node list.

The rejected first candidate, `4fc523ef601e77582b6eb1a576c4cd8c0d21218c`
(PR #665), passed its full gate and judge but failed the actual roadmap
child-start boundary. A delta with `satisfied_stories={US1: not-a-commit}`,
or with US2 present in both runnable and satisfied sets, was rejected by
`validate_workgraph` yet accepted by `roadmap_activities.preflight_spec`.
An isolated Temporal run of the production `RoadmapWorkflow` started a child
for each invalid graph; the valid control also started exactly one child.
This is the recovery counterexample for the existing FR-004, not new scope.

Commit controls that invoke the shipped `build.start_command` with a recording
workflow-start boundary and the production roadmap/preflight activity with a
child-start interceptor and scripted child. Keep unrelated host, alias and
transport seams deterministic; do not stub graph/refinement validation or the
roadmap's decision to start a child. The valid derived/reloaded US2-only graph
must start once with its satisfied account intact, while malformed revision,
runnable/satisfied overlap and unexplained omission must start zero children.
Use the existing roadmap test harness and declare these controls in the one
owned test file. Also exercise actual Temporal `DataConverter` encode/decode;
JSON/dataclass conversion alone is not a transport regression test.

**T003 requires a committed caller matrix**: the next returned candidate,
`919e407a964f90b1fae0cb9fce6c0c9e24708f4b` (PR #668), repaired the runtime
behavior but its missing/invented-record test still called only
`check_refinement_record` and `prompt_assembly_preflight`. That does not finish
T003, even when private Operator checks prove the behavior. The factory-authored
candidate is preserved at `archive/factory/223-delta-preflight-preserves-complete-refinement-coverage/us1/919e407a964f`
as a reference; retain and reverify the working correction while completing the
required tests. In the one owned committed test file, exercise a valid complete
US1+US2 record, missing runnable US2, missing satisfied US1, and an invented
record story against a serialized/reloaded US2-only delta with exact satisfied
US1 provenance. Call both `build._run_preflight` and
`roadmap_activities.preflight_spec` and compare the complete stable coverage
findings. Exercise shipped `build.start_command` with a recording start boundary:
the valid case starts exactly once with only US2 runnable; each corrupted record
returns a nonzero exit, names the same coverage cause and starts nothing. Record
refusal uses the CLI's nonzero return and stderr contract, not the earlier
malformed-graph exception contract. Keep a valid target manifest and deterministic
unrelated transport seams; do not stub graph/refinement checks. Retain the
production-roadmap child controls and every previously passing case. Two shared
helper calls or an external proof artifact do not replace this committed matrix.

**Writes**: `factory/workgraph/models.py`, `factory/workgraph/delta.py`,
`factory/workgraph/cli.py`, `factory/cli/nouns/build.py`,
`factory/spec/refinement.py`, `factory/workgraph/preflight.py`,
`tests/test_223_delta_refinement_preflight.py`,
`specs/223-delta-preflight-preserves-complete-refinement-coverage/artifacts/us1-evidence.md`.

**Excluded**: No 219 implementation change, refinement-record relaxation,
baseline re-inference, operator-authored production patch, service/configuration
change, external completion, later-spec dispatch or release action.

**Sizing**: 20–40 KiB estimated code/tests plus at most 8 KiB bounded evidence,
below the 64 KiB refusal threshold. Pause for a split rather than dropping
negative controls if the real diff approaches the bound.

**Development checks**:
`uv run pytest -q tests/test_223_delta_refinement_preflight.py tests/test_delta.py tests/test_198_us2_refinement_record.py tests/test_195_us4_builder_boundary.py tests/test_workgraph_models.py`;
then the complete declared gate and independent pipeline. Evidence records exact
commands, revision, output/exit and artifact hashes; raw logs stay outside the
judged diff.

## Named traps and independent review

- **Subset is not provenance**: permitting the record to be a superset of graph
  nodes recreates hand-authored remainder graphs. Every omitted declared story
  must have a compiled landed account.
- **Satisfied is never runnable**: a story cannot appear in both sets, enter
  prompt assembly, receive a key or be externally raced to completion.
- **Transient provenance is lost at dispatch**: `DeltaResult.provenance` printed
  by derive is not enough; the supported artifact loaders and Temporal value
  must retain the account.
- **One loader fixed is still broken**: cover both the shipped noun loader and
  legacy workgraph loader, plus the roadmap's in-memory graph path.
- **A validation helper is not the dispatch boundary**: a standalone
  `validate_workgraph` refusal does not protect a caller that never runs it.
  Apply the satisfied-account refusal through the real shared preflight before
  the roadmap can start a child. Calling `check_refinement_record` a direct
  caller and `prompt_assembly_preflight` a roadmap caller does not exercise
  either actual caller; assert start counts in the real caller controls above.
- **Backward compatibility is full-graph compatibility**: additive defaults
  keep existing complete artifacts valid; they do not bless unexplained old
  remainders.
- **Record semantics stay exact**: missing and invented story keys, reference
  failures, contention failures and open questions remain independent refusals.
- **No proof from ambient history**: only delta derivation's accepted landed
  baseline supplies commits; never infer from `HEAD^`, node absence or record
  text.
- **Future observations are post-return**: commit deterministic regressions now;
  exact-head, merge-group, landed-tree, refresh and 219 recovery evidence remain
  Operator work.
- **Scratch work stays outside the candidate**: put temporary measurement and
  reproduction scripts outside every worktree. Inspect both the final diff and
  all untracked files before return; `.cache/us1_evidence.py` or another scratch
  helper is not an additional approved write path.

## Verification and checkpoints

Test first at the real derive-to-start seam. Keep useful checkpoints before
cross-loader or schema changes. A focused pass is not the handoff gate. Rerun
the original two-story failure after the correction, then complete the declared
gate and independent judge. The validator proves record structure, not semantic
review; this refinement and the post-return Operator checks remain distinct.

## Refinement Record

```yaml
version: 1
reviewed_revision: 22daedd6f28a46025e05d76d18a65e183e25a76e
stories:
  US1:
    tests:
    - path: tests/test_223_delta_refinement_preflight.py
      status: new
      disposition: add
      assertion: Derive, serialize, load and preflight a two-story remainder with US1 landed and US2 runnable;
        round-trip the real Temporal converter; invoke shipped start_command and the production roadmap
        with child-start interception; prove the valid remainder starts once, malformed revision,
        runnable/satisfied overlap and unexplained omission start zero children, and US1 cannot dispatch.
      decision: specs/223-delta-preflight-preserves-complete-refinement-coverage/spec.md US1
    - path: tests/test_delta.py
      status: existing
      disposition: preserve
      assertion: Delta derivation subtracts only fingerprint-equal landed stories, preserves satisfied-edge
        evidence, reopens changed stories and refuses broken identity.
      decision: D-034 and existing landed contract; no weakening authorized
    - path: tests/test_198_us2_refinement_record.py
      status: existing
      disposition: preserve
      assertion: Version-1 records retain closed shape, exact story coverage, references, contention,
        questions and identical direct/roadmap preflight refusals.
      decision: Existing 198-US2 landed contract; no behavior relaxation authorized
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Direct and roadmap dispatch share the same refinement preflight and freeze identical
        builder requirements before any attempt.
      decision: Existing landed contract; no caller divergence authorized
    - path: tests/test_workgraph_models.py
      status: existing
      disposition: preserve
      assertion: Workgraph validation rejects invalid identities and dependency shapes while additive
        backward-compatible fields leave existing full graphs valid.
      decision: Existing workgraph contract; no invalid artifact may dispatch
    preserved_behavior:
    - Complete full graphs and legacy artifacts without omitted record stories remain compatible.
    - Refinement record structural, reference, contention and question checks remain unchanged.
    - Satisfied stories never enter prompt assembly, dispatch, external completion or landing.
    - Required gate, judge, exact-head CI and native merge-group CI remain authoritative.
    - No accepted landing, deferred capability, pilot or publication authority changes.
    checks:
      development:
      - uv run pytest -q tests/test_223_delta_refinement_preflight.py tests/test_delta.py tests/test_198_us2_refinement_record.py tests/test_195_us4_builder_boundary.py tests/test_workgraph_models.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - Sole Operator proves exact candidate, native merge-group, landed tree, safe-boundary refresh and fresh 219 delta before recovery dispatch.
    writes:
    - factory/workgraph/models.py
    - factory/workgraph/delta.py
    - factory/workgraph/cli.py
    - factory/cli/nouns/build.py
    - factory/spec/refinement.py
    - factory/workgraph/preflight.py
    - tests/test_223_delta_refinement_preflight.py
    - specs/223-delta-preflight-preserves-complete-refinement-coverage/artifacts/us1-evidence.md
    shared_writes: []
    open_questions: []
```
