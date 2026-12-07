---
state: landed
depends_on_landed: []
---

# An attempt is handed only its own story's record

## Scope and authority

Bryan approved this draft on 2026-11-19 ("Yes, draft it"), answering the
Operator's question of whether to draft the change the plate-solver seat had
asked for that evening, with Bryan's approval of the asking. On 2026-12-06
Bryan granted landing it ready and dispatching it ("Both"). The plate-solver seat
offered two options, and this is the first: each attempt carries its own
story's entry of the Refinement Record instead of every story's entry. The
seat's second option, slicing plan sections by story tags in their headings,
is out of scope. D-084 lands with this spec's pull request and records why
005's whole-plan clarification no longer covers the record. The code change is
this spec's one story.

262 to 267 are earmarked by the 2026-10-16 cleanup plan. 268, 269 and 270 have
landed.

## What happened

**Every attempt carries every story's record.** `build_attempt_prompt` gives an
attempt its own story section and requirements from `spec.md` and its own
phase of `tasks.md`. It gives the attempt all of `plan.md`, as 005's
clarification asked ("full plan.md"). That includes the Refinement Record, whose
`stories` mapping holds one entry per story. An attempt is verified against its
own story only, and nothing in its prompt asks it to read another story's
entry. Each prompt also travels as an activity input and is recorded in the
epic's workflow history.

**The records have grown.** Spec 198 bounded the record at 64 KiB, and D-083
raised the bound to 96 KiB on 2026-11-19 after two plate-solver drafts reached
it. Plate-solver's 035 has a 214 KiB plan and 11 stories, and its epic
finished with 8.1 MiB of workflow history, against Temporal's 10 MiB warning.

**Measured on 2026-11-19**, by cutting every record in Ergane's `specs/` and
plate-solver's `specs/` down to one story at a time. A record was cut to its top-level keys and that story's
entry, as the record's own lines, with nothing re-serialized. That came to 50 plans with a record and 177 story
cuts. Every cut re-parsed to exactly the full record with `stories` reduced to
that one entry. The largest saving was 47.6 KiB of a 199.4 KiB plan (24%), on
plate-solver's 034. Plate-solver's 036 and 037 records were not measured,
because they are over the 64 KiB bound that was live when they were read. The
plate-solver seat put each at about 64 KB.

**Why the cut is safe.** It is a slice and not a summary, in the same way the
task slice is. An attempt's lines are its author's lines, unchanged. Nothing
under `factory/verify` reads the plan, so the judge's inputs do not move. A
history recorded before this spec renders its original prompt, because the
change sits behind a new workflow patch marker.

## User Scenarios & Testing

### User Story 1 - An attempt carries only its own story's record (Priority: P1)

As an Operator, I want each attempt's plan section to carry only its own
story's Refinement Record entry, so a many-story epic does not pay for every
sibling's review metadata on every attempt and in its workflow history.

**Independent Test**: Assemble prompts through the real `build_attempt_prompt`
over a three-story plan, and through the real `EpicWorkflow` node and recovery
paths with the patch marker present and absent. Narrow every record in this
repository's `specs/` for every story. Then rerun the existing prompt,
assembly and record suites, unedited.

**Acceptance Scenarios**:

1. **Given** a plan whose Refinement Record has entries for `US1`, `US2` and `US3`, **When** the `US2` node's prompt is assembled with `story_record_only=True`, **Then** its `## Plan` section holds the plan's lines unchanged outside the record's fence, and inside the fence holds the record's lines with the `US1` and `US3` entries removed. The lines it keeps are byte-identical to the plan's, and the section's preamble is `_PLAN_PREAMBLE_STORY_RECORD` with `US2` in place of `{story_key}`.
2. **Given** that narrowed record, **When** it is parsed with `yaml.safe_load`, **Then** it equals the full record with `stories` reduced to `{"US2": <the full record's US2 entry>}`, and `version` and `reviewed_revision` are present unchanged.
3. **Given** a plan with no `## Refinement Record` section, or one whose record holds only the node's own story, **When** the prompt is assembled with `story_record_only=True`, **Then** it is byte-identical to the prompt assembled with `story_record_only=False`.
4. **Given** a record written with `stories` in flow style, a record with no entry for the node's story, a record whose YAML does not parse, or a Refinement Record section whose fence is never closed, **When** the prompt is assembled with `story_record_only=True`, **Then** `build_attempt_prompt` raises `PromptAssemblyError` whose `document` is `plan.md` and whose message names the node's story. **And** the same plan assembled with `story_record_only=False` raises nothing.
5. **Given** `EpicWorkflow`'s node attempt and recovery attempt, with the `attempt-story-record-only-v1` marker reported present, **When** each reaches its agent boundary, **Then** each passed `story_record_only=True` to `build_attempt_prompt`. **And** with the marker reported absent, each passed `story_record_only=False`. **And** in both cases each consulted `attempt-story-record-only-v1`.
6. **Given** `assembly_findings`, **When** it assembles every node's prompt, **Then** it passes `story_record_only=True`. A plan whose record cannot be narrowed for a node is reported as that node's `plan.md` finding.
7. **Given** every `specs/*/plan.md` in this repository that has a Refinement Record, **When** it is narrowed for each story in its `stories` mapping, **Then** no narrowing raises, and each narrowed record re-parses as scenario 2 describes.
8. **Given** the `factory.workgraph.prompt` module docstring, **When** it is read, **Then** its "Nothing is summarized, paraphrased, or truncated" rule names the one narrowing, the Refinement Record cut to the node's own entry, and names D-084.

## Functional Requirements

- **FR-001**: With `story_record_only=True`, an attempt's `## Plan` section MUST carry `plan.md` byte for byte outside the Refinement Record's fence. Inside the fence it MUST carry the record's own lines, minus every `stories` entry other than the node's own. It MUST NOT re-serialize, reorder, re-indent or summarize any line it keeps.
- **FR-002**: The narrowed record, parsed, MUST equal the full record with `stories` reduced to the node's entry. A record that cannot be narrowed to that is a loud failure. So are a record with no entry for the node's story, a record whose YAML does not parse, and a Refinement Record section `_extract_record` refuses. `build_attempt_prompt` MUST raise `PromptAssemblyError` with `document` set to `plan.md` and the story named. It MUST NOT fall back to the whole record.
- **FR-003**: When narrowing removes at least one entry, the `## Plan` preamble MUST be `_PLAN_PREAMBLE_STORY_RECORD`. It says the record carries only the node's entry and names D-084. When narrowing removes nothing, including a plan with no record, the prompt MUST be byte-identical to one assembled with `story_record_only=False`.
- **FR-004**: `build_attempt_prompt` MUST default `story_record_only` to `False` and, with that default, render exactly the bytes it renders today. `EpicWorkflow`'s node attempt and recovery attempt MUST pass `workflow.patched("attempt-story-record-only-v1")` as `story_record_only`, so a history recorded before this spec renders its original prompt.
- **FR-005**: `assembly_findings` MUST assemble with `story_record_only=True`, so that `ergane spec validate`, the dispatch preflight and the roadmap refuse a record that cannot be narrowed before any key is issued.
- **FR-006**: Everything else in the prompt MUST be unchanged: the story section, the task slice, the standards and output sections, prior evidence, landing evidence and operator answers. `check_refinement_record` keeps its refusals, its 96 KiB bound and its 256-story bound. Nothing under `factory/verify` changes.
- **FR-007**: The `factory.workgraph.prompt` module docstring MUST state the narrowing as the one exception to "Nothing is summarized, paraphrased, or truncated", and name D-084.

## Out of scope

- **Slicing the rest of the plan.** The seat's second option tagged plan
  sections by story. A missing or wrong tag would silently drop context an
  attempt needed, and untagged prose still goes whole. Plan prose stays whole.
- **The judge's inputs.** The judge reads the diff and the criteria (D-037), and
  neither changes.
- **The record's bounds and validation.** D-083's 96 KiB bound and every
  `check_refinement_record` refusal stay as they are.
- **005's landed documents.** 005's `spec.md` and its prompt-assembly contract
  stay as they landed. D-084 records the change.
- **Deploying the change.** An epic dispatched after the landing carries the
  narrowed record only once the worker runs the landing commit. Deploying it
  is an Operator action on Bryan's word.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
```
