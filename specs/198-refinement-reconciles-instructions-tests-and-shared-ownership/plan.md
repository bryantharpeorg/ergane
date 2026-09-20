# Implementation Plan: Coherent refinement and testing

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 198-US1 | The builder receives one coherent testing brief |
| US2 | 198-US2 | Validation exposes missing refinement decisions honestly |
| US3 | 198-US3 | Installed clients receive the same refinement contract |

This package has no new-release prerequisite and may start alongside other
independent roots once the existing target/runtime preflight passes.

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Approach and standards

Keep this change at existing prompt, validation and packaged-skill boundaries.
Use Python's standard library and the already-approved PyYAML parser. No new
package, service, model call or workflow command is needed. Test-first code,
independent verification, credential exclusion and salvage remain mandatory.
The inner-loop text is explicitly advisory; it must not override the target's
standards. Reference `ergane.yaml` in new text and honor the existing resolver's
legacy compatibility rather than teaching another default.

Three independently useful slices: US1 fixes what builders are told; US2 checks a
review record at the existing validation boundary; US3 delivers the authoring
procedure to installed operator clients. Do not expand into semantic test analysis
or a general skill/runtime framework.

## Source and architecture: Checked reuse and exact ownership

| Story | Existing sources to reuse | Production/document writes | Test and compact evidence ownership |
| --- | --- | --- | --- |
| US1 | `_INNER_LOOP`, `_OUTER_LOOP`, `build_attempt_prompt` in `factory/workgraph/prompt.py`; current prompt caller tests; `salvage` in `factory/workgraph/worktree.py` | `factory/workgraph/prompt.py`; only directly conflicting existing prompt assertions | `tests/test_198_us1_testing_brief.py`; `specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/artifacts/us1-prompt-boundary.md` |
| US2 | `validate_spec` in `factory/spec/composition.py`; `SpecFinding`/`SpecValidation` in `factory/spec/report.py`; `parse_spec`, task slicing and existing graph/contention analysis | new `factory/spec/refinement.py`; `factory/spec/composition.py`; `factory/workgraph/preflight.py`; `docs/cli/spec.md`; directly affected validation golden captures | `tests/test_198_us2_refinement_record.py`; unique `tests/fixtures/refinement_record/` cases; `artifacts/us2-validation.md` under this spec |
| US3 | `DECLARED_SKILLS`, `source_inventory`, `wheel_inventory`, `validate_release`, `install`, `skills_status` in `factory/cli/skills.py`; existing archive/install tests | new `.agents/skills/refine-spec/` tree; its portable `.claude/skills/refine-spec` compatibility entry; `factory/cli/skills.py` declaration; `pyproject.toml` payload mappings; existing local plan/tasks templates only to reconcile directly conflicting advice and point to the canonical contract | `tests/test_198_us3_refinement_delivery.py`; packaged fixtures owned by this skill; `artifacts/us3-payload.md` under this spec |

## US1: assembled development advice

Replace the fixed per-task full-gate/commit advice. Read the plan's check and
checkpoint contract, use focused checks while editing, run full declared handoff
gates when ready, and rerun relevant checks after subsequent changes/failures.
Absent a special checkpoint contract, advise useful incremental checkpoints before
risky/long work; do not invent a timer, commit-count rule or new permission.

Keep `_OUTER_LOOP`'s independent authority and anti-weakening language. Preserve
source texts, requirement filtering, prior evidence, operator answers and standards
resolution. Exercise the final prompt passed by an existing caller with a fake
adapter: matching an isolated constant is not sufficient integration evidence.

## US2: bounded refinement-record contract

An authored plan may contain exactly one `## Refinement Record` section with
exactly one YAML fence. No section means legacy absence. A present but empty,
duplicated, malformed or unsupported section is a refusal. Parse safely; cap the
record at 64 KiB and 256 stories, reporting a named refusal rather than truncating.
These bounds limit the review metadata, not an implementation diff or model input. Refuse YAML tags, anchors/aliases, recursive structures and non-string mapping keys; do not let a small encoded record expand into an unbounded object graph.

Version 1 has only these top-level keys:

- `version`: integer 1.
- `reviewed_revision`: nonempty source revision reference for provenance; it must
  resolve locally in the supplied target repository. A later target revision is
  reported for review, not falsely claimed identical or automatically destructive.
- `stories`: mapping with exactly the spec's story keys.

Each story record has these required keys and no unknown keys:

- `tests`: list of mappings with `path`, `status` (`existing` or `new`),
  `disposition` (`preserve`, `replace`, `add`), `assertion`, and `decision`.
  `decision` is a source citation; replacement requires a nonempty accepted-decision
  citation and an explicit replacement assertion. `new` must pair with `add`;
  `existing` must pair with `preserve` or `replace`. Empty lists require the separate
  `no_test_change_reason` string; otherwise that string is empty.
- `preserved_behavior`: a nonempty list of concrete assertions/invariants. This
  field is reviewed semantically by the refiner, not interpreted by the validator.
- `checks`: mapping with `development` (list of nonempty command strings),
  `handoff` (literal `declared_gates`), `independent` (literal `declared_pipeline`),
  and `release` (list of nonempty requirements/evidence-owner citations). The
  validator never runs or shells these strings. A development subset cannot be
  used as the handoff or independent marker.
- `writes`: list of target-relative concrete file paths, or empty with the
  `no_write_reason` string; otherwise `no_write_reason` is empty.
- `shared_writes`: list of mappings with `path`, `other_spec`, `other_story`,
  `disposition` (`merge_order`, `integration_owner`, `concurrent`), and `reason`.
  `other_spec` is this spec's directory name or another explicit spec directory;
  `reason` is nonempty. No unexplained waiver is accepted.
- `open_questions`: list of nonempty strings; nonempty lists refuse readiness
  of an opted-in record. Preserve their text in a bounded redacted report.

All path references are target-relative, forbid traversal/absolute paths, and
must stay within the target after symlink resolution. Paths marked existing must
resolve to regular files; new paths may be absent. The validator checks references
and structure, not the truth of an assertion or authority of a citation. It must
say this explicitly in its report. Existing symbol/anchor layers remain responsible
for symbol citations; do not implement another symbol resolver.

Compare declared writers with the real derived graph, including inferred edges.
For two writers within this spec, require a merge-order path or a matching explicit
`concurrent_with` declaration plus record justification. `integration_owner` only
resolves the conflict if exactly one story declares the actual shared-file write;
other stories produce their distinct integration inputs. A pass-edge does not
provide predecessor code. Preserve existing contention inference; do not add a
second scheduler or mutate graph declarations from the review record.

For another spec named as a shared writer, resolve its story and check a declared
inter-spec landing prerequisite for `merge_order`; report unavailable corpus
input honestly. An `integration_owner` must identify the single final writer and
its prerequisite inputs. Cross-spec `concurrent` is a reviewable advisory requiring
explicit justification, never proof that the existing runtime fences the writes.
The final release ownership review must resolve that advisory before readiness.

Use one new `refinement_record` layer in `validate_spec`, preserving the existing
refusal/advisory/information/skipped split. If graph derivation failed, still report
record syntax defects but mark graph-dependent comparisons unavailable. Missing
target/corpus inputs are explicit skipped checks, not a success. Existing CLI and
HTML consumers receive the same report. A missing legacy section is one skipped
note with no change to eligibility; update directly affected goldens intentionally.

Recheck the same record at dispatch through the existing shared
`prompt_assembly_preflight` entry point in `factory/workgraph/preflight.py`, used
by both the direct build noun and roadmap activity. Keep pure prompt assembly
separate; the wrapper may perform the record's target-dependent checks. Use a
local import or a dependency-neutral checker boundary to avoid introducing a
`factory.spec`/preflight import cycle. Do not duplicate the parser or verifier.
Return a stable `refinement-record` non-transport preflight refusal. For an opted-in
record, unavailable mandatory references at dispatch refuse rather than launch
unchecked; offline validation continues to distinguish unavailable layers. Absence
remains compatible. Exercise both real preflight callers with effects replaced,
including a plan changed after successful offline validation.

## US3: one packaged authoring procedure

Create the canonical `refine-spec` operator skill and a `references/review-record.md`
format/example document under its directory. Use the existing declared-skill
inventory and ownership-aware install/status/teardown paths; add package mappings
and the portable compatibility entry in the established shape. Do not install
anything into the real operator home during implementation tests.

The workflow reads the whole trio, relevant source/tests, domain vocabulary and
accepted decisions; recalls available lessons and writes applicable ones as plan
traps; then fills the record and runs `ergane spec validate` with explicit target
and specs roots. It must distinguish factual source answers from an unresolved
product choice, expose a concrete question when needed, and never invent a grant
from history or remembered preferences. No new mandatory approval is added for
already authorized refinement. Read an unchanged skill once per version/working
context where supported; refresh when it changes or the client loses that context.

Teach the refiner to name preserved and replacement test assertions, inspect
actual gate/selector/renderer/lifecycle obligations, derive using the actual task
text, and compare candidate epics for shared writes. Separate immutable decision
additions into distinct inputs with one integration writer when needed; retain
existing entries byte-for-byte. Do not change Paper Pelican's application or CI.

Ship compact synthetic fixtures for accepted replacement, unresolved intent,
stale reference, shared decision write and independent files. Drive them through
the real validator/deriver without a model call. These demonstrate the protocol
and checks; they do not claim the client reasoned correctly. Actual agent use and
interruption reduction are qualified by spec199 using an authorized later trial.

## Preserved checks: Traps

1. **Advice is not the verdict.** Focused checks never replace independent gates,
   judge evidence or required merge-group/release checks.
2. **A successful run becomes stale after a relevant edit.** Do not encode “once”
   as permission to skip reruns after changes or failures.
3. **A test-first rule and a generic optional-tests template can conflict.** Target
   standards govern; reconcile the local template wording without weakening them.
4. **Salvage includes untracked work.** Keep current lifecycle behavior; do not use
   a changed commit-frequency recommendation to modify cleanup or persistence.
5. **A complete record is not semantic approval.** The parser cannot determine
   whether an old smoke expectation or a new product assertion is correct.
6. **A timeout can hide earlier failed assertions.** Preserve both facts in the
   review; do not classify all slow gates as infrastructure failure.
7. **Declared skill metadata is not observed execution.** Installation, availability
   and use are distinct; a fixture replay does not prove an agent followed a skill.
8. **Tasks feed contention inference.** Inspect actual derived edges; do not hide
   a common write by removing its path from tasks or casually waive inferred order.
9. **An intra-epic graph says nothing about another epic's writers.** Resolve shared
   packaging/CLI ownership in the final release DAG.
10. **Source-only guidance does not ship.** Prove wheel, sdist-rebuilt wheel and
    installed client paths; retain all references and existing collision protections.
11. **A declaration is untrusted input.** Do not execute review command strings,
    follow escaping paths, leak secret-like content, or use a citation as authority.
12. **A missing layer was not checked.** Preserve missing-target/corpus/legacy states;
    passing exit status alone is insufficient evidence of release readiness.

## Preserved checks: Size, verification and rollout

Estimated code plus compact evidence: US1 12–20 KiB; US2 40–55 KiB; US3 25–45 KiB.
These are refinement estimates, not measured diffs. Reassess before dispatch against
the resolved refusal limit and split if implementation/evidence cannot fit; do not
compress source/tests or truncate required evidence to force the estimate.

Use focused prompt tests for US1, temporary-trio library/CLI tests for US2, and
actual archive/rebuild/temporary-install tests for US3. Capture only the selected
commands, source revision, exact outputs and negative controls in story-owned
artifacts. Run the complete declared handoff gate when the story is ready; the
independent verifier and merge queue retain their own full required checks.
No real provider, Telegram, Temporal, forge, memory or operator-store access is
needed by these fixtures. Deny such effects in the test seams.

Roll out source-owned advice and optional records prospectively. Legacy absence
is not a migration or a readiness grant. Install the packaged guidance through the
normal explicit installer during a later authorized release step. Rollback restores
previous prompt/validation/skill source while preserving review records and history;
records never mutate operational stores. No new Temporal commands require replay
versioning in this spec; historical assembled prompts remain archived unchanged.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the 64 KiB refusal
bound before dispatch; do not shrink required assertions to fit.
