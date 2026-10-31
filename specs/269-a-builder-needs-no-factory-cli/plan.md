# Plan: A builder needs no factory CLI

## Reviewed source

Reviewed at `0ba877832adcc5ae974b9a5439b31764f0116b3f` on `ergane-buildout`
(268 landed). Recheck every anchor by symbol at your assignment base. The line
numbers are hints.

- `_OUTPUT_PREFLIGHT` (`factory/workgraph/prompt.py:268`): today's section and its command placeholder, kept for legacy histories
- `_GATE_BOUNDARY` (`factory/workgraph/prompt.py:245`): the fixed section the size section follows
- `_OPERATOR_QUESTION` (`factory/workgraph/prompt.py:283`): the section the size section precedes
- `factory/workgraph/prompt.py:146` — `OperatorAnswer` (the frozen-dataclass idiom for a prompt input)
- `factory/workgraph/prompt.py:527` — `build_attempt_prompt` (keyword `output_check_command`; rendered at `factory/workgraph/prompt.py:606`)
- `factory/workgraph/workflow.py:1009` — `_output_preflight_command` (renders today's command; kept for legacy histories)
- `factory/workgraph/workflow.py:1021` — `_attempt_output_limit` (the ceiling: the granted output bytes under `attempt-granted-output-preflight-v1`, else `diff_refusal_bytes`)
- `factory/workgraph/workflow.py:2510` — `_run_node` (first and ladder attempts; the `output_check_command=` argument at `factory/workgraph/workflow.py:2703`)
- `factory/workgraph/workflow.py:5670` — `_recovery_attempt` (recovery attempts; the `output_check_command=` argument at `factory/workgraph/workflow.py:5769`)
- `factory/workgraph/workflow.py:3693` — `_verify` (the native `check_output` this spec leaves unchanged)
- `factory/workgraph/workflow.py:316` — the `factory.workgraph.prompt` import inside `imports_passed_through`
- `tests/test_prompt.py:410` — `test_exact_output_preflight_is_optional_and_precedes_handoff_context` (the legacy section's own test)
- `tests/test_prompt.py:220` — `build` and `tests/test_prompt.py:233` — `section_of` (the prompt fixtures)
- `tests/test_interpreter.py:4517` — `test_output_first_refusal_skips_gates_until_a_later_attempt_passes` (asserts today's command in the first prompt, at `tests/test_interpreter.py:4539`)
- `tests/test_interpreter.py:4892` — `test_checks_failed_syncs_reenqueues_and_increments_recovery` (asserts today's command in the recovery prompt, at `tests/test_interpreter.py:4962`)
- `tests/test_238_complete_review_input.py:444` — `dispatched_prompt` (fakes `workflow.patched` as membership in a given set)
- `tests/test_238_complete_review_input.py:520` — `test_production_attempt_prompt_bound` (six cases; none names the new marker)
- `docs/architecture.md:455` — verification step 3, "Output-first admission" (the sentence that says the prompt carries the command)

## US1 design

**The prompt input.** Add a frozen dataclass to `factory/workgraph/prompt.py`,
beside `OperatorAnswer`:

```python
@dataclass(frozen=True)
class OutputCeiling:
    """What the factory will measure a returned change against (269-US1)."""

    base_ref: str
    write_scope: str
    limit_bytes: int
```

Add a keyword `output_ceiling: OutputCeiling | None = None` to
`build_attempt_prompt`, after `output_check_command`, and document it in the
docstring next to `output_check_command`. Say that `output_check_command` now
renders only for histories recorded before 269. Where today's code appends
`_OUTPUT_PREFLIGHT`:

```python
    if output_ceiling is not None:
        parts.append(_OUTPUT_CEILING.format(
            base_ref=output_ceiling.base_ref,
            write_scope=output_ceiling.write_scope,
            limit_bytes=output_ceiling.limit_bytes,
            limit_kib=output_ceiling.limit_bytes // 1024,
        ))
    elif output_check_command is not None:
        parts.append(_OUTPUT_PREFLIGHT.format(command=output_check_command))
```

**The section.** Add `_OUTPUT_CEILING` directly after `_OUTPUT_PREFLIGHT`.
Leave `_OUTPUT_PREFLIGHT` byte-identical. Use this text. It satisfies FR-003,
and the tests key on its phrases:

```text
## Output size

After you return, the factory measures your assembled change itself, before it
is judged: the change from base `{base_ref}`, write scope `{write_scope}`,
through its own hygiene check, against a ceiling of {limit_bytes} bytes
({limit_kib} KiB). A change above the ceiling is refused. That measurement is
the only one that counts. You are not given the factory's CLI, and you must not
look for one: not on `PATH`, in a host cache, in a deployment tree, in another
checkout, nor, when this repository is Ergane itself, in this worktree's own
copy.

Size the work to fit comfortably below the ceiling. `git diff {base_ref} | wc -c`
is a fair estimate, not the measurement. Never remove a required test or
negative control to make room: reduce duplicated scaffolding and verbose
committed evidence first, and keep full logs outside the judged patch. If the
work cannot fit comfortably, ask the operator (below) rather than trimming.
```

**The workflow.** At both call sites, `_run_node` and `_recovery_attempt`,
replace the `output_check_command=(…)` argument with two arguments computed
just before the `build_attempt_prompt` call:

```python
        output_ceiling = None
        output_check_command = None
        if workflow.patched("attempt-output-ceiling-v1"):
            output_ceiling = OutputCeiling(
                base_ref=prepared.base_ref,
                write_scope=<the same scope expression the old command used here>,
                limit_bytes=_attempt_output_limit(request),
            )
        elif workflow.patched("attempt-output-preflight-v1"):
            output_check_command = _output_preflight_command(
                base_ref=prepared.base_ref,
                write_scope=<the same scope expression>,
                diff_size_limit=_attempt_output_limit(request),
            )
```

The scope expression differs between the two sites. `_run_node` uses
`self._attempt_scope(resolved, routing)`. `_recovery_attempt` uses
`self._attempt_scope(resolved, self._personas.get(persona))`. Keep each
site's own expression. Import `OutputCeiling` in the existing
`factory.workgraph.prompt` import block.

**Why the order matters.** A new run records the new marker, then the granted
marker inside `_attempt_output_limit`. A history recorded before 269 has no new
marker, so `patched("attempt-output-ceiling-v1")` is False on replay. It then
reaches `patched("attempt-output-preflight-v1")` and the granted marker in
their original order, and renders its original prompt.

**The interpreter tests.** Two assertions in `tests/test_interpreter.py`
expect today's command in a prompt the real workflow renders:
- in `test_output_first_refusal_skips_gates_until_a_later_attempt_passes`, the first attempt;
- in `test_checks_failed_syncs_reenqueues_and_increments_recovery`, the recovery attempt.

The real workflow now takes the new marker. Replace each assertion with the
new section's facts, and change nothing else in either test:
- `## Output size` is present;
- the base and `98304` appear in that section;
- `ergane check output` does not appear.

In the recovery test, the existing "`c0ffee` not in the landing section"
assertion stays as it is.

**Tests** in `tests/test_269_us1_prompt_names_no_factory_cli.py`. Import `build`
and `section_of` from `tests.test_prompt`. Import `cell`, `dispatched_prompt`
and the request construction from `tests.test_238_complete_review_input`.
Neither module is edited.
- **S1 and S2** use `build(output_ceiling=OutputCeiling(...))` and `build()`. Assert:
  - the section's facts and phrases: the base, the write scope, `98304` and `96 KiB`;
  - "measures your assembled change itself", "not given the factory's CLI",
    "host cache", "negative control";
  - its position before `## If you are blocked, ask the operator`;
  - the absence of `## Exact output preflight` and `ergane check output`;
  - that `build()` equals today's bytes: no size heading at all.
- **S4 and S5** use `dispatched_prompt` with patch sets that include
  `attempt-output-ceiling-v1`. Assert:
  - `524288` under the granted marker, `98304` without it;
  - both a node attempt and a recovery attempt;
  - no `ergane check output` in either.

  One case with the new marker absent shows today's command still renders.
  That is the legacy control beside test 238's unedited six.
- **S3** is the edited `test_interpreter.py` assertions.

**Evidence** in `specs/269-a-builder-needs-no-factory-cli/artifacts/us1-evidence.md`:
- the new module failing on your unchanged base (the import of `OutputCeiling` fails, or the section is absent);
- then the passing run of the new module, the two edited interpreter tests,
  `tests/test_prompt.py`, `tests/test_238_complete_review_input.py` and
  `tests/test_final_sweep.py`;
- one rendered `## Output size` section, pasted whole.

**Writes**:
- `factory/workgraph/prompt.py`
- `factory/workgraph/workflow.py`
- `tests/test_interpreter.py`
- `tests/test_269_us1_prompt_names_no_factory_cli.py`
- `docs/architecture.md`
- `specs/269-a-builder-needs-no-factory-cli/artifacts/us1-evidence.md`

In `docs/architecture.md`, step 3 says "The attempt prompt carries an exact
`ergane check output` invocation…". Replace that one sentence. The new
sentence says the attempt prompt states the base, scope and ceiling and that
the factory's native check is the only measurement (D-081). Change nothing
else in that file.

**Development**: `uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt.py tests/test_238_complete_review_input.py tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery tests/test_temporal_payload_shape.py tests/test_final_sweep.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

One mechanism across two production modules, two assertion edits, one test
module and one docs sentence. Expect about 15 to 25 KB with the test and
evidence. If it passes 45 KB, stop and ask rather than trimming.

## Named traps

1. **Don't run `ergane check output` yourself.** This story removes that
   instruction. D-081 (constitution 2.20.0) already says the implementer does
   not run it. If your own prompt still carries an `## Exact output preflight`
   section, because the factory that dispatched you predates this spec, skip
   it, say so in your evidence, and rely on the factory's native check.
2. **Keep the legacy path byte-identical.** `_OUTPUT_PREFLIGHT`,
   `_output_preflight_command` and the `attempt-output-preflight-v1` branch
   stay, so a history recorded before 269 renders its original prompt. Do not
   delete them, reword them, or reorder the two `patched` calls.
3. **One new marker, `attempt-output-ceiling-v1`, checked first.** The new
   marker is checked before the old one at both sites. Checking the old one
   first would record `attempt-output-preflight-v1` on every new run and never
   reach the new branch.
4. **The ceiling is `_attempt_output_limit(request)`**, the same value the old
   command carried. Not `request.diff_refusal_bytes`: that would drop a
   granted complete input's limit (S4).
5. **Keep each call site's own write-scope expression.** Recovery runs the
   sync's persona, not the node's.
6. **Don't edit `tests/test_238_complete_review_input.py` or
   `tests/test_prompt.py`.** Their unedited passing is FR-004's proof. Import
   their helpers.
7. **ENFORCEMENT_WORDS.** Under `factory/`, the sweep forbids "budget", "cap",
   "quota", "throttle", "breach", "enforce", "exceed" and "overspend", with
   their inflections. Say "above the ceiling", not "exceeds".
8. **The judge sees only the diff.** S1's phrases are in the new section's text,
   and S5's legacy bytes are in the unedited tests passing. Name both in the
   evidence.

## Refinement Record

```yaml
version: 1
reviewed_revision: 0ba877832adcc5ae974b9a5439b31764f0116b3f
stories:
  US1:
    tests:
    - path: tests/test_269_us1_prompt_names_no_factory_cli.py
      status: new
      disposition: add
      assertion: A prompt given an output ceiling carries an Output size section with the base, write scope, ceiling in bytes and KiB, the factory-measures and not-given-the-CLI phrases and the never-remove-a-control rule, before the operator-question section, and no ergane check output; under the new marker a granted limit renders as the granted bytes on node and recovery attempts; without the new marker the old command still renders.
      decision: spec.md FR-001 to FR-004
    - path: tests/test_interpreter.py
      status: existing
      disposition: replace
      assertion: The real workflow's first-attempt and recovery prompts carry Output size with that attempt's base and 98304, and no ergane check output; every other assertion in both tests is unchanged.
      decision: spec.md FR-001, FR-002, FR-005
    - path: tests/test_prompt.py
      status: existing
      disposition: preserve
      assertion: The legacy preflight section still renders and precedes the operator-question section; assembly is still deterministic.
      decision: spec.md FR-004
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: The six production prompt cases, all without the new marker, render today's command bytes and limits.
      decision: spec.md FR-004
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: No new boundary record; OutputCeiling is a prompt input, not a payload.
      decision: spec.md FR-005
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - check_output, its inputs, its verify-order placement, its refusal and its feedback are unchanged.
    - A history without attempt-output-ceiling-v1 renders its original prompt bytes.
    - A prompt assembled with neither input is byte-identical to today's.
    checks:
      development:
      - uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt.py tests/test_238_complete_review_input.py tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery tests/test_temporal_payload_shape.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the prompt is assembled inside EpicWorkflow, so it reaches builders only with a worker deploy, and only for epics started on that deploy (082 pins a running epic to its version)'
    writes:
    - factory/workgraph/prompt.py
    - factory/workgraph/workflow.py
    - tests/test_interpreter.py
    - tests/test_269_us1_prompt_names_no_factory_cli.py
    - docs/architecture.md
    - specs/269-a-builder-needs-no-factory-cli/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
