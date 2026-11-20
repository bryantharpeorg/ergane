# Plan: An attempt is handed only its own story's record

## Reviewed source

Reviewed at `b52d2aa464efb53f7d53230944f3367c5a6511c1` on `ergane-buildout`
(270 landed), plus #918 (D-083), which raises `RECORD_LIMIT_BYTES` to 96 KiB,
and this spec's own pull request, which adds D-084. Re-anchored on 2026-12-06
at `b6db0117e0cf2082227a9a83eb08b39a83df3b9b` (272, 276 US1 and 277 landed). 272 added `frozen_files` to
`build_attempt_prompt` and its frozen-files section after the slice; 276 US1
reworded the attempt rules. Neither touches the plan section or the record. Recheck every anchor by
symbol at your assignment base. The line numbers are hints.

- `factory/workgraph/prompt.py:12` — the module docstring's "Nothing is summarized, paraphrased, or truncated" rule (FR-007 amends it)
- `PLAN_DOCUMENT` (`factory/workgraph/prompt.py:79`): the `document` a plan refusal names
- `factory/workgraph/prompt.py:83` — `PromptAssemblyError` (constructed as `PromptAssemblyError(message, document=...)`)
- `_PLAN_PREAMBLE` (`factory/workgraph/prompt.py:389`): today's plan preamble, which stays byte-identical
- `factory/workgraph/prompt.py:569` — `build_attempt_prompt` (the plan is appended at `factory/workgraph/prompt.py:678`)
- `factory/workgraph/prompt.py:870` — `_task_slice` (the slice the record cut is modelled on)
- `factory/workgraph/workflow.py:125` — the `imports_passed_through` block (it imports the prompt module at `factory/workgraph/workflow.py:320`)
- `factory/workgraph/workflow.py:2523` — `_run_node` (the node attempt's ceiling marker at `factory/workgraph/workflow.py:2716`, its `build_attempt_prompt` call at `factory/workgraph/workflow.py:2731`)
- `factory/workgraph/workflow.py:5870` — `_recovery_attempt` (its ceiling marker at `factory/workgraph/workflow.py:5960`, its call at `factory/workgraph/workflow.py:5976`)
- `factory/workgraph/preflight.py:184` — `assembly_findings` (its `build_attempt_prompt` call at `factory/workgraph/preflight.py:213`)
- `factory/workgraph/preflight.py:300` — `prompt_assembly_preflight` (the dispatch preflight that runs `assembly_findings`)
- `factory/spec/composition.py:67` — `validate_spec` (runs `check_prompt_assembly` at `factory/spec/composition.py:148`)
- `factory/spec/__init__.py:21` — the package's eager `composition` import (trap 1)
- `SECTION_HEADING` (`factory/spec/refinement.py:17`): the record's heading
- `factory/spec/refinement.py:75` — `_extract_record` (the fence scan that moves)
- `factory/spec/refinement.py:124` — `_parse_record` (unchanged; it calls `_extract_record`)
- `factory/spec/refinement.py:390` — `check_refinement_record` (its coverage check at `factory/spec/refinement.py:426` holds `stories` to exactly the declared stories)
- `factory/verify/criteria.py:189` — `mask_fences`, and `HEADER_RE` (`factory/verify/criteria.py:70`)
- `factory/activities/agent_activities.py:1219` — `load_prompt_sources` (unchanged; it reads `plan.md` whole)
- `tests/test_prompt.py:207` — `make_node`, `tests/test_prompt.py:221` — `build` and `tests/test_prompt.py:234` — `section_of`
- `STORY_TWO` (`tests/test_prompt.py:102`): the fixture spec's US2, verified against `FR-003`
- `tests/test_238_complete_review_input.py:33` — `cell` and `tests/test_238_complete_review_input.py:444` — `dispatched_prompt` (the production attempt path up to the agent boundary, with `workflow.patched` replaced by a set)
- `tests/test_269_us1_prompt_names_no_factory_cli.py:118` — `test_the_new_marker_renders_the_ceiling_on_node_and_recovery` (the marker pattern this story follows)
- `ENFORCEMENT_WORDS` (`tests/test_final_sweep.py:470`): words no module under `factory/` may spell outside docstrings

## US1 design

**A new leaf module, `factory/workgraph/story_record.py`.** It owns where the
Refinement Record sits in a plan, and the one narrowing. It imports only the
standard library, `yaml` and `factory.verify.criteria`, never anything under
`factory.spec` (trap 1). Give it a module docstring that says both things and
names D-084.

- Move `SECTION_HEADING` here. `factory/spec/refinement.py` imports it back,
  so `refinement.SECTION_HEADING` still resolves.
- Move `_extract_record`'s fence scan here as
  `record_span(plan_text: str) -> tuple[int, int]`. It returns `start` and
  `end`, indices into `plan_text.splitlines()`. `lines[start:end]` are the lines
  between the record's opening fence and its closing fence. It runs the scan
  `_extract_record` runs today, over the same `splitlines()` lines. It raises
  the same `LookupError` and `ValueError`s with the same messages, in the same
  order. That covers no section, more than one, an unclosed fence, a fence
  count other than one, and a label other than `yaml` or `yml`.
- `_extract_record` becomes a short wrapper. It calls `record_span`, joins
  `plan_text.splitlines()[start:end]` with `"\n"`, strips the result, and raises
  `ValueError("empty refinement record")` when that is empty. Its return value
  and every message stay byte-identical, which the unedited 198 suites prove.
- Add `narrow_to_story(plan_text: str, story_key: str) -> str`:
  1. Call `record_span`. A `LookupError` means the plan has no record: return
     `plan_text` unchanged. A `ValueError` propagates.
  2. Parse the record's text with `yaml.safe_load`, and raise
     `ValueError(f"invalid YAML: {error}")` on a `yaml.YAMLError`. Raise
     `ValueError` when the record is not a mapping, its `stories` is not a
     mapping, or `stories` has no `story_key` entry. That last one is "it has
     no entry for {story_key}".
  3. Cut the record's lines. The `stories` line is the line at column 0 whose
     text is `stories:`, optionally followed by spaces and a `#` comment. Any
     other text after its colon means `stories` is not a block mapping, so
     raise. Its body runs to the next line that is not blank, does not start
     with whitespace and does not start with `#`. The entry indent is the
     indent of the body's first line that is neither blank nor a comment. An
     entry starts at each body line at exactly that indent that is not a
     comment. Its key is the text before the first `:`, stripped of spaces
     and quotes. Keep every line outside the body, every body line before the
     first entry, and every line of `story_key`'s entry. Drop every line of
     every other entry.
  4. Parse the cut. Unless it equals the parsed record with `stories` reduced
     to `{story_key: record["stories"][story_key]}`, raise `ValueError` saying
     the record does not cut cleanly at `story_key`'s entry, and that `stories`
     should be written as a block mapping with one entry per story.
  5. When the cut removed no line, return `plan_text` unchanged. Otherwise
     splice the kept lines into `plan_text.splitlines(keepends=True)` in place
     of `[start:end]`, and return `"".join(...)` of the result. Every byte
     outside the fence, line endings included, is the plan's own (trap 3).

**The prompt.** Import `narrow_to_story` from `factory.workgraph.story_record`.
Add this constant beside `_PLAN_PREAMBLE`, which does not change:

```python
_PLAN_PREAMBLE_STORY_RECORD = (
    "The epic's implementation plan, whole except its Refinement Record, which\n"
    "carries only your story's entry, {story_key}. Every other story's entry is\n"
    "left out by design (D-084):"
)
```

Give `build_attempt_prompt` a keyword `story_record_only: bool = False`, and
document it in the docstring the way `output_ceiling` is documented. When it is
true, call `narrow_to_story(plan_text, node.story_key)` beside the existing
`_requirement_sections` and `_task_slice` calls, before any section is built.
Turn a `ValueError` into
`PromptAssemblyError(f"node '{node.id}': the Refinement Record cannot be narrowed to {node.story_key}: {error}", document=PLAN_DOCUMENT)`.
When the narrowed plan differs from `plan_text`, the `## Plan` section is
`_PLAN_HEADING`, `_PLAN_PREAMBLE_STORY_RECORD.format(story_key=node.story_key)`
and the narrowed plan stripped, joined exactly as today. Otherwise the section
is today's bytes. With the flag false, nothing new runs. Add one sentence to
the module docstring's "Nothing is summarized" bullet. It says the one
exception is the plan's Refinement Record, which is cut to the node's own
entry as that entry's own lines (D-084).

**The workflow.** In `_run_node` and `_recovery_attempt`, pass
`story_record_only=workflow.patched("attempt-story-record-only-v1")` to
`build_attempt_prompt`. Add a two-line comment at each site, in the style of
the 269 comments beside them. It says a history recorded before 271 has no
such marker, so it renders its original plan section. Change nothing else at
either site.

**The offline check.** In `assembly_findings`, pass `story_record_only=True`.
Its docstring already says it assembles the bytes dispatch would. Add that a
new dispatch narrows the record, so the check does too.

**Tests** in `tests/test_271_us1_story_record_only.py`. Import `build`,
`make_node` and `section_of` from `tests.test_prompt`, and `cell` and
`dispatched_prompt` from `tests.test_238_complete_review_input`. Do not edit
those modules. Define `THREE_STORY_PLAN` here: a `# Plan` heading, a prose
section, a `## Refinement Record` section with one `yaml` fence, then a
`## After the record` section. The fence holds `version: 1`, a
`reviewed_revision`, and a `stories` mapping with `US1`, `US2` and `US3`
entries in that order. Each entry has `tests`, `writes` and
`open_questions`. Put a blank line inside `US2`'s entry, and a comment line
inside `US3`'s.
- **S1:** `build(node=make_node(id="us2", story_key="US2", requirement_keys=["US2", "FR-003"]), plan_text=THREE_STORY_PLAN, story_record_only=True)`.
  The `## Plan` section equals `## Plan`, the formatted preamble and the
  expected text, joined by blank lines. The expected text is a literal string
  in the test, `THREE_STORY_PLAN` without the `US1` and `US3` entry lines, and
  stripped. Assert that `US2`'s blank line and the `## After the record` section
  are present.
- **S2:** `yaml.safe_load` of the narrowed fence's text equals the projection,
  and `version` and `reviewed_revision` are unchanged.
- **S3:** two byte-for-byte equalities between `story_record_only=True` and
  `False`, over `tests.test_prompt`'s own `PLAN_TEXT` (no record), and over a
  plan whose record holds only `US1` with a `US1` node. Then
  `build(plan_text=THREE_STORY_PLAN)` with the default contains every entry
  under `_PLAN_PREAMBLE`.
- **S4:** a parametrized table of four plans: `stories` in flow style
  (`stories: {US1: {...}, US2: {...}}`), a record without `US2`, a record that
  is not valid YAML, and a record whose fence is never closed. Each raises
  `PromptAssemblyError` with `document == "plan.md"` and `US2` in its message
  under `story_record_only=True`, and assembles under `False`.
- **S5:** for `recovery` in `(False, True)`, spy on `build_attempt_prompt` in
  `factory.workgraph.workflow` with a `monkeypatch` wrapper. The wrapper records
  the `story_record_only` keyword, then calls through. Run
  `dispatched_prompt(cell, monkeypatch, EpicInput(cell.graph, "", diff_refusal_bytes=98304, builder_requirements={"diff_bound": 98304}), recovery=recovery, patches=...)`
  twice. With `{"attempt-story-record-only-v1"}`, the spy saw `True`. With
  `set()`, it saw `False`. Both times `attempt-story-record-only-v1` is in the
  returned patch calls.
- **S6:** `assembly_findings` over a one-node `WorkGraph` for `US2`, with
  `tests.test_prompt`'s spec and tasks texts and S4's flow-style plan. It
  returns one finding whose `document` is `plan.md` and whose `node_id` is
  `us2`. Over `THREE_STORY_PLAN` it returns none.
- **S7:** every `specs/*/plan.md` in this repository whose `record_span` does
  not raise `LookupError`. For each key in its `stories`, `narrow_to_story`
  does not raise, and the narrowed record re-parses as S2 describes. Assert
  that at least one plan was narrowed for more than one story, so an empty
  corpus cannot pass.
- **S8:** `factory.workgraph.prompt.__doc__`, with its whitespace collapsed,
  contains "Refinement Record" and "D-084" inside the "Nothing is summarized"
  bullet.
- **The import order** (trap 1): in a fresh interpreter,
  `subprocess.run([sys.executable, "-c", "import factory.workgraph.prompt"], check=True)`,
  then the same for `factory.workgraph.story_record` and
  `factory.spec.refinement`. Each exits 0.

**Evidence** in `specs/271-an-attempt-is-handed-only-its-own-record/artifacts/us1-evidence.md`:
- the new module failing on your unchanged base, where `story_record_only` and
  `factory.workgraph.story_record` do not exist yet;
- then the passing run of the development command below, pasted, not described.

**Writes**:
- `factory/workgraph/story_record.py`
- `factory/workgraph/prompt.py`
- `factory/workgraph/workflow.py`
- `factory/workgraph/preflight.py`
- `factory/spec/refinement.py`
- `tests/test_271_us1_story_record_only.py`
- `specs/271-an-attempt-is-handed-only-its-own-record/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_271_us1_story_record_only.py tests/test_prompt.py tests/test_prompt_assembly.py tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_238_complete_review_input.py tests/test_198_us2_refinement_record.py tests/test_198_us3_refinement_delivery.py tests/test_101_prompt_states_the_rule.py tests/test_118_standards_per_attempt.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One new module of about 120 lines, a moved fence scan, one keyword in the
prompt, two call sites, one line in preflight, one test module and the
evidence. Expect about 22 to 34 KB. If it passes 48 KB, stop and ask rather
than trimming.

## Named traps

1. **`factory.workgraph.prompt` must not import from `factory.spec`.**
   `factory/spec/__init__.py` imports `factory.spec.composition` eagerly, which
   imports `factory.workgraph.preflight`, which imports
   `factory.workgraph.prompt`. Measured on 2026-11-19 on a scratch copy of
   `factory/`. One added line, `from factory.spec.refinement import SECTION_HEADING`,
   made `import factory.workgraph.prompt` raise `ImportError: cannot import name 'PLAN_DOCUMENT' from partially initialized module 'factory.workgraph.prompt'`.
   That is why the narrowing lives in `factory/workgraph/story_record.py` and
   `refinement.py` imports from it, not the other way round. A function-level
   import is no way out: `build_attempt_prompt` runs in workflow code, under
   the worker's default sandbox.
2. **No fallback to the whole record.** When a record cannot be narrowed,
   assembly fails loudly (FR-002). The offline check reports it before a key
   is issued (FR-005). Quietly handing over the whole record would hide a plan
   that no longer narrows.
3. **Keep the plan's own bytes.** Splice into `splitlines(keepends=True)`. A
   `"\n".join` of `splitlines()` drops a final newline and rewrites `\r\n`,
   which changes bytes outside the fence and fails S1 and S3.
4. **Never re-serialize the record.** `yaml.safe_dump` of the projection would
   parse equal, but it reorders, requotes and drops comments. Keep the author's
   lines. The parse is only the check.
5. **The legacy path is the default.** `story_record_only` defaults to `False`.
   With it, nothing new runs, and `tests/test_prompt.py`,
   `tests/test_101_prompt_states_the_rule.py`,
   `tests/test_118_standards_per_attempt.py`,
   `tests/test_238_complete_review_input.py` and
   `tests/test_269_us1_prompt_names_no_factory_cli.py` pass unedited. Do not
   edit them. Import their helpers.
6. **`_extract_record`'s messages are pinned.**
   `tests/test_198_us2_refinement_record.py` and
   `tests/test_198_us3_refinement_delivery.py` assert its refusals, and they
   run unedited. Move the scan without rewording one message.
7. **ENFORCEMENT_WORDS.** `tests/test_final_sweep.py` scans every module under
   `factory/`. Outside docstrings it forbids "budget", "cap", "quota",
   "throttle", "breach", "enforce", "exceed" and "overspend", with their
   inflections. Keep them out of new identifiers and string constants,
   including the `ValueError` messages.
8. **You are not given the factory's CLI (D-081).** Do not run `ergane` in any
   form, `spec validate` included. S6 and S7 are the offline check's proof, as
   pytest output.
9. **The judge sees only the diff.** S8's sentence and the preamble are in the
   diff. FR-006's unchanged behavior is the unedited suites passing: paste that
   run into the evidence, and say which modules it covers.

## Refinement Record

```yaml
version: 1
reviewed_revision: b6db0117e0cf2082227a9a83eb08b39a83df3b9b
stories:
  US1:
    tests:
    - path: tests/test_271_us1_story_record_only.py
      status: new
      disposition: add
      assertion: With story_record_only the plan section carries the plan's own bytes outside the record's fence and only the node's entry inside it, under the D-084 preamble; the cut re-parses to the record with stories reduced to that entry; a plan with no record or only the node's entry renders byte-identical to the default; flow-style stories, a missing entry, invalid YAML and an unclosed fence raise PromptAssemblyError naming plan.md and the story; both workflow sites pass the patched marker's answer; assembly_findings narrows; every record in specs/ narrows for every story; the module docstring names D-084; each module imports first in a fresh interpreter.
      decision: spec.md FR-001 to FR-007; docs/decisions.md D-084
    - path: tests/test_prompt.py
      status: existing
      disposition: preserve
      assertion: Golden assembly over the fixture trio, including today's plan section and preamble, is unchanged under the default.
      decision: spec.md FR-004, FR-006
    - path: tests/test_prompt_assembly.py
      status: existing
      disposition: preserve
      assertion: The offline assembly check still names every broken node with its document.
      decision: spec.md FR-005
    - path: tests/test_269_us1_prompt_names_no_factory_cli.py
      status: existing
      disposition: preserve
      assertion: The output ceiling and its legacy preflight render as before at both workflow sites.
      decision: spec.md FR-006; docs/decisions.md D-081
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: The production attempt path's output bounds and its harness are unchanged.
      decision: spec.md FR-006
    - path: tests/test_198_us2_refinement_record.py
      status: existing
      disposition: preserve
      assertion: Every record refusal, including the fence and section messages that move with the scan, and the 96 KiB and 256-story bounds, is unchanged.
      decision: spec.md FR-006; docs/decisions.md D-083
    - path: tests/test_198_us3_refinement_delivery.py
      status: existing
      disposition: preserve
      assertion: Record delivery through the validator is unchanged.
      decision: spec.md FR-006
    - path: tests/test_101_prompt_states_the_rule.py
      status: existing
      disposition: preserve
      assertion: The gate-boundary rule still renders in every prompt.
      decision: spec.md FR-006
    - path: tests/test_118_standards_per_attempt.py
      status: existing
      disposition: preserve
      assertion: Standards resolution and its section render as before.
      decision: spec.md FR-006
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A prompt assembled without story_record_only, and every prompt rendered by a history without the attempt-story-record-only-v1 marker, is byte-identical to today's.
    - The story section, task slice, standards, output, evidence, landing and answer sections are unchanged.
    - check_refinement_record's refusals and bounds are unchanged, and nothing under factory/verify changes.
    checks:
      development:
      - uv run pytest -q tests/test_271_us1_story_record_only.py tests/test_prompt.py tests/test_prompt_assembly.py tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_238_complete_review_input.py tests/test_198_us2_refinement_record.py tests/test_198_us3_refinement_delivery.py tests/test_101_prompt_states_the_rule.py tests/test_118_standards_per_attempt.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; prompts are assembled in the worker''s workflow code, so an epic narrows its records only once it starts on a worker deployed at or past the landing commit, on Bryan''s word. ergane spec validate narrows from the Operator CLI as soon as the checkout carries the landing, so a plan that cannot be narrowed is refused there first.'
    writes:
    - factory/workgraph/story_record.py
    - factory/workgraph/prompt.py
    - factory/workgraph/workflow.py
    - factory/workgraph/preflight.py
    - factory/spec/refinement.py
    - tests/test_271_us1_story_record_only.py
    - specs/271-an-attempt-is-handed-only-its-own-record/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
