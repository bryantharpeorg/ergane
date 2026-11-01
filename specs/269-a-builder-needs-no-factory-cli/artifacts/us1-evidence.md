# 269-US1 evidence: a builder is told the ceiling, not a command

Base: `62923db5043cf62a05a69df4cdaceb8b0d87d687` (269's spec landed; the trio and
D-081 are in force). Branch: `factory/269-a-builder-needs-no-factory-cli/us1`.

**`ergane check output` was never run.** D-081 (constitution 2.20.0) says the
implementer is never given the factory's CLI and never runs it as a stand-in.
This attempt's own prompt predates 269 and therefore still carries the
`## Exact output preflight` section; that instruction was skipped, and the
factory's native check is relied on instead. A raw `git diff` size was not used
as a measurement either.

---

## 1. The failing control (T001), on the unchanged base

`tests/test_269_us1_prompt_names_no_factory_cli.py` written first, before any
production code changed:

```
$ uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/269-a-builder-needs-no-factory-cli/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/269-a-builder-needs-no-factory-cli/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 0 items / 1 error

==================================== ERRORS ====================================
______ ERROR collecting tests/test_269_us1_prompt_names_no_factory_cli.py ______
ImportError while importing test module '/home/tharpeboxadmin/code/ergane/.factory/worktrees/269-a-builder-needs-no-factory-cli/us1/tests/test_269_us1_prompt_names_no_factory_cli.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/usr/lib/python3.14/importlib/__init__.py:88: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_269_us1_prompt_names_no_factory_cli.py:22: in <module>
    from factory.workgraph.prompt import OutputCeiling
E   ImportError: cannot import name 'OutputCeiling' from 'factory.workgraph.prompt' (/home/tharpeboxadmin/code/ergane/.factory/worktrees/269-a-builder-needs-no-factory-cli/us1/factory/workgraph/prompt.py)
=========================== short test summary info ============================
ERROR tests/test_269_us1_prompt_names_no_factory_cli.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.07s ===============================
```

The control fails because `OutputCeiling` does not exist yet — the prompt had no
way to be told a ceiling at all.

---

## 2. The new module, passing (T005)

```
$ uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_ceiling_renders_the_output_size_section_and_no_command PASSED [ 12%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_prompt_with_no_ceiling_and_no_command_is_todays_bytes PASSED [ 25%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_the_new_marker_renders_the_ceiling_on_node_and_recovery[node] PASSED [ 37%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_the_new_marker_renders_the_ceiling_on_node_and_recovery[recovery] PASSED [ 50%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_granted_output_bytes_is_the_ceiling_under_the_new_marker[node] PASSED [ 62%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_granted_output_bytes_is_the_ceiling_under_the_new_marker[recovery] PASSED [ 75%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_history_without_the_new_marker_keeps_todays_command[node] PASSED [ 87%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_history_without_the_new_marker_keeps_todays_command[recovery] PASSED [100%]

============================== 8 passed in 0.15s ===============================
```

What each case proves:

- **S1** — `## Output size` carries the base (`a`×40), the write scope
  (`worktree`), `98304` and `96 KiB`; says the factory "measures your
  assembled change itself" and that "the only one that counts"; says the
  implementer is "not given the factory's CLI" and "must not look for one"
  (naming `PATH`, a host cache, a deployment tree, another checkout and the
  worktree's own copy); keeps D-062's rule, "Never remove a required test or
  negative control to make room"; sits before `## If you are blocked, ask the
  operator`; and the prompt carries neither `## Exact output preflight` nor
  `ergane check output`.
- **S2** — `build()` with neither input renders no size heading at all, and
  equals `build(output_ceiling=None)` byte for byte.
- **S4** — under `attempt-output-ceiling-v1`, on both a node attempt and a
  recovery attempt, the section states the ordinary `98304` when the granted
  marker is absent, and `524288` when it is present. Neither prompt contains
  `ergane check output`.
- **S5** — with only the legacy `attempt-output-preflight-v1` marker, the
  prompt still carries today's `## Exact output preflight` section with
  today's exact command, byte for byte, and no size section.

---

## 3. The two interpreter assertions, replaced (T004, S3)

The real `EpicWorkflow` renders the prompt in both cases. The two
today's-command assertions are replaced; every other assertion in each test is
unchanged.

```
$ uv run pytest -q "tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes" "tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery"
collected 2 items

tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes PASSED [ 50%]
tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery PASSED [100%]
============================== 2 passed in 1.05s ==============================
```

The first attempt's prompt now carries `## Output size` with its base
(`9`×40) and `98304`; the recovery attempt's carries `## Output size` with
its base (`c0ffee`) and `98304`. Neither contains `ergane check output`. The
recovery test's existing "`c0ffee` not in the landing section" assertion is
untouched and still passes — the base is in the size section, not in the
landing evidence.

---

## 4. The preserved modules, unedited (T007)

None of these four was edited. Their passing is FR-004's proof: a history
recorded before 269 keeps its prompt bytes.

```
$ uv run pytest -q tests/test_prompt.py
============================== 29 passed in 0.08s ==============================

$ uv run pytest -q tests/test_238_complete_review_input.py
======================== 56 passed, 1 warning in 1.54s =========================

$ uv run pytest -q tests/test_temporal_payload_shape.py
============================= 170 passed in 0.23s ==============================

$ uv run pytest -q tests/test_final_sweep.py
============================ 849 passed in 11.14s =============================
```

Test 238's six production prompt cases pass unedited — including the two whose
faked `workflow.patched` reports only the old markers, and the one that
reports none.

`tests/test_final_sweep.py` includes `test_the_component_cannot_even_spell_a_cap`,
which reads every module under `factory/` over the parsed source and refuses
an enforcement word outside a docstring. The new section's text is a module
constant, so it is swept: it says "above the ceiling", never "exceeds", and
spells none of the reserved vocabulary.

---

## 5. Byte-identity of the legacy and neither-input renderings (FR-004, S2)

The pre-change `factory/workgraph/prompt.py` was loaded from the base commit
(`62923db`) and its `build_attempt_prompt` called with the same inputs as the
changed one, on the same fixture texts:

```
legacy command rendering identical: True
neither-input rendering identical : True
byte lengths: 7823 7823 7128 7128
```

So a dispatch without the new marker renders exactly today's bytes — today's
`## Exact output preflight` section and command where
`attempt-output-preflight-v1` is present, and no size section where it is
absent. A history recorded before this spec keeps its prompt bytes.

---

---

## 6. The negative controls: what the new module catches

Two mutations were applied to the production code, one at a time, and the new
module was run against each. Both were caught, and the tree was restored with
`git checkout --` after each.

**The section carries the ordinary limit instead of the granted one**
(`limit_bytes=output_ceiling.limit_bytes` → `limit_bytes=98304` in
`factory/workgraph/prompt.py`):

```
FAILED tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_granted_output_bytes_is_the_ceiling_under_the_new_marker[node]
FAILED tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_granted_output_bytes_is_the_ceiling_under_the_new_marker[recovery]
========================= 2 failed, 6 passed in 0.17s ==========================
```

**The recovery site consults the legacy marker first** (the two branches
swapped at `factory/workgraph/workflow.py`'s `_recovery_attempt`):

```
FAILED tests/test_269_us1_prompt_names_no_factory_cli.py::test_the_new_marker_renders_the_ceiling_on_node_and_recovery[recovery]
FAILED tests/test_269_us1_prompt_names_no_factory_cli.py::test_a_history_without_the_new_marker_keeps_todays_command[recovery]
========================= 2 failed, 6 passed in 0.18s ==========================
```

The same swap at the node site (`_run_node`) is caught the same way. So the
marker order, the ceiling's value and the granted limit are each pinned by a
test that fails when the production code regresses.

---

## 7. One rendered `## Output size` section, pasted whole

```
## Output size

After you return, the factory measures your assembled change itself, before it
is judged: the change from base `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`, write scope `worktree`,
through its own hygiene check, against a ceiling of 98304 bytes
(96 KiB). A change above the ceiling is refused. That measurement is
the only one that counts. You are not given the factory's CLI, and you must not
look for one: not on `PATH`, in a host cache, in a deployment tree, in another
checkout, nor, when this repository is Ergane itself, in this worktree's own
copy.

Size the work to fit comfortably below the ceiling. `git diff aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa | wc -c`
is a fair estimate, not the measurement. Never remove a required test or
negative control to make room: reduce duplicated scaffolding and verbose
committed evidence first, and keep full logs outside the judged patch. If the
work cannot fit comfortably, ask the operator (below) rather than trimming.
```

---

## 8. The declared handoff gate

`ergane.yaml` declares one gate, `test`, run through the factory's parallel
gate runner. The command and its result, verbatim:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-b0ee56f2b7594a92bae9140ddb3a7977
{"status": "PASS", "errors": []}
GATE EXIT CODE: 0
```

The gate's own aggregate for that run, read from its records:

```
status: PASS   errors: []
outcomes recorded: 9500
call outcomes:   {'passed': 9444, 'skipped': 3}
setup outcomes:  {'passed': 9447, 'skipped': 53}
source head: f3ae5ee31a9dc5704ce523f76262921893088b46
```

The three skipped calls are the live-tier tests in `tests/test_live_capacity.py`,
which skip when no Temporal server answers; nothing failed. The recorded
`source.head` is this story's final commit, so the gate measured the tree that
was handed back.

### One earlier run refused, and why

A first run of the same command refused with `independent checkout did not
reproduce the exact source`. That was not a defect in the change: the gate
snapshots the source, copies it to an independent checkout and compares
digests, and this evidence file was edited while that run was in flight — the
worker's copy held digest `042064f2…` and the worktree held `2f09cd38…`. The
tree was committed and the gate re-run against a tree that did not change
during the run, which is the run recorded above. The lesson is the one the
factory already states: nothing in the tree moves while a measurement is
running.

The gate's exit code was read directly, not through a pipe: an earlier
invocation piped its output into `tail`, which reports `tail`'s status rather
than the gate's, and a refusal would have looked like a success.
