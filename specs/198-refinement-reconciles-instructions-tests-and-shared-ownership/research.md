> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Refinement research — coherent instructions and ownership

Checked 2026-09-20 against planning baseline
`7cfa628139718fe79b13624b1f157d01c166c994`. Source observations below are not
implemented changes or runtime qualification. Accepted product intent remains in
`spec.md`; implementation decomposition is still being refined.

## Source findings that narrow the work

| Question | Checked source | Consequence for the plan |
| --- | --- | --- |
| Where does repeated full-gate advice come from? | `factory/workgraph/prompt.py`, `_INNER_LOOP`: gate commands after each task and one commit per task. | One small source-owned prompt change can remove that conflict. A new test runner or scheduling service is unnecessary. |
| What will an attempt actually receive? | `build_attempt_prompt` in the same module carries `_INNER_LOOP`, `_OUTER_LOOP`, the story requirements, whole plan and only that story's task slice; `tests/test_prompt.py` and `tests/test_prompt_assembly.py` cover the boundary. | Prove the assembled prompt, not only a template fragment. Keep story scope, source text and prior evidence intact. |
| Does fast local feedback decide approval? | `_OUTER_LOOP` explicitly reruns independent deterministic gates, checks the diff and obtains a judge verdict. | Focused development checks cannot replace the independent pipeline, handoff gates or merge-group checks. |
| Is there already a shared-file checker? | `factory/workgraph/contention.py`: `named_files`, `slice_files`, `infer_contention_edges`, `apply_contention_edges`. | Reuse it. Concrete paths in task slices create merge edges; directories and universal trio filenames are excluded. It does not distinguish every read citation from a write, so inspect inferred edges. |
| Does derivation actually use those edges? | `factory/workgraph/derive.py`: `derive_workgraph` calls `_with_contention_edges` when supplied `tasks_text`; cycles become derivation refusals. | Final release analysis must derive with actual tasks. Deriving from spec text alone overstates concurrency. |
| What does validation already assemble? | `factory/spec/composition.py`: `validate_spec` composes frontmatter, graph, personas, scenarios, prompt assembly, task coverage, contention, anchors, sentinels and evidence reporting. | Extend/reuse the existing report if a new check is justified; do not create a second notion of validation or infer readiness solely from exit status. |
| Is containment between different epics automatic? | The contention functions take one `WorkGraph` and that epic's task text. | This release still needs a cross-spec file-ownership pass and explicit inter-spec landing prerequisites where necessary. The intra-epic checker cannot prove that separate epics may race. |
| Do declared persona skills prove execution? | `factory/config.py`, `Persona`, documents `skills` as reserved/unused; `personas.yaml` confirms the distinction. | Preserve declared/available/executed vocabulary. This spec does not turn metadata into a new skill execution platform. |
| Where are distributed instruction sources? | `.agents/skills/` contains six canonical factory skills; `pyproject.toml` includes them in wheel/sdist layouts. `.specify/templates/` is repository source, but is not among the current sdist include roots. | A local template edit alone does not prove an installed Ergane user receives it. Select and verify an actual delivery path for refinement guidance before readiness. |
| What does the current target call a complete gate? | `ergane.yaml` declares `uv run pytest -q` with a test timeout of 1800 seconds. | Do not introduce a docs-only subset as this target's complete verification. Historical Paper Pelican selectors are retained qualification inputs, not a new Ergane default. |
| Are diff limits one fixed number everywhere? | `factory/verify/diffbounds.py` separates judge attention (`DIFF_INPUT_LIMIT`) from refusal (`DIFF_REFUSAL_THRESHOLD`); `check_output` accepts the resolved refusal limit. | Size code plus evidence using the resolved target policy. Do not copy stale standards prose into a new runtime default. |

## Independently useful story candidates

These are candidates for the complete trio, not final numbered dispatch stories.

1. **Deliver coherent development-check instructions at the actual prompt boundary.**
   Replace conflicting universal advice with focused checks while editing, complete
   declared handoff gates, reruns after relevant change/failure, and unchanged
   independent verification. Use the story's declared checkpoint contract rather
   than conflicting universal per-task/per-story commit instructions. Exercise
   `build_attempt_prompt` with representative plan/task inputs and inspect the
   output that is actually passed to an adapter. Keep this useful on its own.
2. **Make compatibility review part of the delivered refinement contract.**
   Require explicit affected tests, preserved behavior, replacement assertions,
   accepted product decisions, test profiles, source anchors and capability limits.
   Decide the source/package delivery seam before final tasks. A mechanically
   complete record is not proof that a semantic conflict was correctly resolved;
   keep the agent's source review and operator decision boundary explicit.
3. **Make shared ownership and preserved verification reviewable before dispatch.**
   Reuse declared and inferred merge edges; isolate new decision additions or name
   an integration owner. Exercise concurrent additions and conflicting legacy test
   expectations as refinement fixtures. Give cross-epic shared writes an explicit
   disposition in the release chain. Preserve Paper Pelican's existing selector,
   renderer and lifecycle assertions in qualification rather than repairing that
   application's code from this spec.

If one candidate cannot fit its code plus required evidence under the resolved
bound, split it around another independently useful outcome. Do not add a generic
profile framework or another contention engine merely to produce three stories.

## Acceptance cases ready to carry into the trio

- Given a story with focused development checks and complete handoff gates, the
  assembled prompt carries both at the correct boundaries without a conflicting
  full-suite-after-every-task directive. Independent verification remains explicit.
- Given a relevant edit or a failed check after a successful run, the contract
  calls for appropriate reruns; the word “once” cannot excuse stale evidence.
- Given an old test contradicting an approved changed behavior, refinement records
  the old assertion, replacement assertion, preserved invariant and decision source.
  A product conflict with no accepted resolution remains a question.
- Given two stories naming the same decision file, derived merge ordering or an
  explicit reviewed integration arrangement prevents two uncontrolled appends;
  existing landed decisions remain byte-preserved.
- Given unrelated files, the release does not serialize their owners merely because
  they share a directory, gate, template or common read-only reference.
- Given declared-but-unused skill metadata or unavailable capability evidence, the
  resulting brief does not claim that the skill/tool executed successfully.

## Remaining source research

- Inspect the actual install/scaffold path for refinement guidance and the 157/158
  contract to assign one repository-owned delivery point; avoid global skill edits.
- Confirm checkpoint/salvage expectations against the actual worktree lifecycle
  before replacing the per-task advice.
- Decide whether an additional structural compatibility check adds value beyond
  existing anchors/coverage/assembly, and if so define its narrow input and limits.
- Make story write ownership explicit, then derive again with task text and inspect
  every resulting contention edge before reporting parallelism.

No product answer is inferred from these implementation observations. The owning
plan must carry the named traps about stale evidence, timeout masking assertion
failure, installed-source delivery and shared decision history.


## Resolved into the first complete trio — 2026-09-20

The current spec/plan/tasks supersede the candidate decomposition above. Three
stories now own coherent assembled advice, the optional refinement-record checker
at both validation and shared dispatch preflight, and a packaged refine-spec skill.
The skill uses the existing declared payload/installer rather than a new delivery
service. Current salvage stages tracked/untracked work before cleanup; US1 changes
only advice. The new checker reports structural/reference completeness without
claiming semantic approval. Real client-use qualification remains with199.

The source validator reports pass with no refusals, advisories or skipped layers;
see [refinement-validation.json](refinement-validation.json). Derivation with actual
tasks produces US1 and US2 as roots, with US3 waiting for US2's merge, and no
additional inferred edges. The three stories are not implemented or dispatch-ready;
whole-release shared-file ownership and integration review remain outstanding.
