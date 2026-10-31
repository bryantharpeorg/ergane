# US1 evidence

D-081 / trap 1: the pre-269 prompt's `ergane check output` instruction was
skipped. No factory CLI was run; the factory owns the native measurement.
All source citations resolved by their named symbols at the assignment base.

## Failing control on unchanged production code

Command: `uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py`
Exit status: 2. Only the new test existed; production code was unchanged.

```text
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
tests/test_269_us1_prompt_names_no_factory_cli.py:3: in <module>
    from factory.workgraph.prompt import OutputCeiling
E   ImportError: cannot import name 'OutputCeiling' from 'factory.workgraph.prompt' (/home/tharpeboxadmin/code/ergane/.factory/worktrees/269-a-builder-needs-no-factory-cli/us1/factory/workgraph/prompt.py)
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
=========================== short test summary info ============================
ERROR tests/test_269_us1_prompt_names_no_factory_cli.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
=============================== 1 error in 0.06s ===============================
```

## Passing development check

Command (exit status 0):

```bash
uv run pytest -q tests/test_269_us1_prompt_names_no_factory_cli.py tests/test_prompt.py tests/test_238_complete_review_input.py tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery tests/test_temporal_payload_shape.py tests/test_final_sweep.py
```

Raw output excerpts; full log retained outside the patch in
`.cache/269-us1/development.log`. The four preserved modules were run unedited.
S1's required phrases are asserted in the new module. S5 is covered by the
unedited 238 production prompt cases (six cases on each dispatch path) and the
verbatim legacy-section control. S2 checks the pre-change fixture's SHA-256.
The real interpreter covers both size-refusal attempts and landing recovery;
its native verification sequencing assertions remain unchanged (FR-005).

```text
collecting ... collected 1123 items
tests/test_269_us1_prompt_names_no_factory_cli.py::test_output_ceiling_states_facts_without_a_factory_command PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_neither_input_preserves_the_original_prompt_bytes PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_ceiling_takes_precedence_over_a_legacy_command PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[ordinary-node] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[ordinary-recovery] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[declared-ordinary-node] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[declared-ordinary-recovery] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[granted-node] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[granted-recovery] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[grant-marker-absent-node] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[grant-marker-absent-recovery] PASSED [  0%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[both-markers-node] PASSED [  1%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_production_attempt_uses_its_frozen_ceiling[both-markers-recovery] PASSED [  1%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_legacy_production_prompt_keeps_original_bytes[no-command-node] PASSED [  1%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_legacy_production_prompt_keeps_original_bytes[no-command-recovery] PASSED [  1%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_legacy_production_prompt_keeps_original_bytes[command-node] PASSED [  1%]
tests/test_269_us1_prompt_names_no_factory_cli.py::test_legacy_production_prompt_keeps_original_bytes[command-recovery] PASSED [  1%]
tests/test_prompt.py::test_exact_output_preflight_is_optional_and_precedes_handoff_context PASSED [  2%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[ordinary-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[ordinary-recovery] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[declared-ordinary-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[declared-ordinary-recovery] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[granted-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[granted-recovery] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[finite-grant-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[finite-grant-recovery] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[legacy-grant-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[legacy-grant-recovery] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[legacy-no-command-node] PASSED [  8%]
tests/test_238_complete_review_input.py::test_production_attempt_prompt_bound[legacy-no-command-recovery] PASSED [  8%]
tests/test_interpreter.py::test_output_first_refusal_skips_gates_until_a_later_attempt_passes PASSED [  9%]
tests/test_interpreter.py::test_checks_failed_syncs_reenqueues_and_increments_recovery PASSED [  9%]
======================= 1123 passed, 1 warning in 14.58s =======================
```

## Rendered section

```text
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

## Unchanged declared handoff gate

Run on implementation checkpoint `ce043ad`; exit status 0. Only this evidence
artifact was updated afterward. The manifest, gate command, pipeline, judge
and landing contract were not changed. The full inventory was 9,509 tests:
9,453 passed and 56 skipped under the suite's existing controls.

```bash
UV_CACHE_DIR="$PWD/.cache/uv" uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
```

Raw command output (`.cache/269-us1/handoff.log`):

```text
parallel gate records: .cache/parallel-d637c0e2d62848a485b262beb334885f
{"status": "PASS", "errors": []}
```

Raw per-worker packet summaries and terminal records:

```text
worker-0 summary: {"call_absent": {"skipped-in-setup": 24}, "collected": 3090, "collection_errors": 0, "failed": 0, "passed": 3066, "setup_failed": 0, "skipped": 24, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}
worker-0 terminal: {"reasons": [], "state": "complete"}
worker-1 summary: {"call_absent": {"skipped-in-setup": 17}, "collected": 2600, "collection_errors": 0, "failed": 0, "passed": 2583, "setup_failed": 0, "skipped": 17, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}
worker-1 terminal: {"reasons": [], "state": "complete"}
worker-2 summary: {"call_absent": {}, "collected": 3533, "collection_errors": 0, "failed": 0, "passed": 3530, "setup_failed": 0, "skipped": 3, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}
worker-2 terminal: {"reasons": [], "state": "complete"}
worker-3 summary: {"call_absent": {"skipped-in-setup": 12}, "collected": 286, "collection_errors": 0, "failed": 0, "passed": 274, "setup_failed": 0, "skipped": 12, "teardown_failed": 0, "xfailed": 0, "xpassed": 0}
worker-3 terminal: {"reasons": [], "state": "complete"}
```

## Preservation check

Compared named source symbols and preserved modules with pinned base
`62923db5043cf62a05a69df4cdaceb8b0d87d687`; output:

```text
factory/workgraph/prompt.py — _OUTPUT_PREFLIGHT: unchanged from pinned base
factory/workgraph/workflow.py — _output_preflight_command: unchanged from pinned base
factory/workgraph/workflow.py — _attempt_output_limit: unchanged from pinned base
factory/workgraph/workflow.py — _verify: unchanged from pinned base
tests/test_prompt.py: unedited
tests/test_238_complete_review_input.py: unedited
tests/test_temporal_payload_shape.py: unedited
tests/test_final_sweep.py: unedited
```

The legacy CLI preflight was skipped again before return under D-081;
exact output admission remains the factory's native check. Full logs and gate
records remain under ignored `.cache/`, outside the judged patch.

## Landing rejection investigation (recovery attempt 2)

No production or test source was changed during this recovery. The target had
not moved; this was not a stale-base rejection. The PR run
[41167032772](https://github.com/bryantharpeorg/ergane/actions/runs/41167032772)
passed, but merge-group run
[41168312243](https://github.com/bryantharpeorg/ergane/actions/runs/41168312243)
at `675a30d246c46a5db7b9c7de18ba953b9e755931` failed worker 6. Its artifact
`13029624758` contains the actual rejection below (raw excerpts):

```text
FAILURES ===================================
_____________ test_retry_restarts_the_bound_without_resending_work _____________

env = <temporalio.testing._workflow._EphemeralServerWorkflowEnvironment object at 0x7fb64d966a80>

    async def test_retry_restarts_the_bound_without_resending_work(env):
        # The second window lasts beyond the original bound but below a fresh one.
        # A code path that keeps the old start instant would page a second time.
        script = ObservedWorld(
            {"us1": [passing()]}, client=env.client, press="RETRY",
            poll_answers={"us1": [UNAVAILABLE] * 12 + [merged_snapshot()]},
        )
        status = await bounded(run_epic(
            env, script, graph=one_node(), landing_config=SMALL,
            config=VerificationConfig(escalation_timeout_s=7),
        ))
>       assert_one_page(script, SMALL)

tests/test_256_us1_landing_rides_out_a_forge_outage.py:255:
_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _

script = <tests.test_256_us1_landing_rides_out_a_forge_outage.ObservedWorld object at 0x7fb64d9678c0>
config = LandingConfig(merge_method='squash', poll_interval_s=1, stall_after_s=7200, forge_unavailable_after_s=5, max_recovery_cycles=1, max_free_rebases=3)

    def assert_one_page(script, config):
>       [page] = script.escalation_requests
        ^^^^^^
E       ValueError: too many values to unpack (expected 1)

tests/test_256_us1_landing_rides_out_a_forge_outage.py:108: ValueError
=========================== short test summary info ============================
FAILED tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work - ValueError: too many values to unpack (expected 1)
====== 1 failed, 1937 passed, 11 skipped, 2 warnings in 655.25s (0:10:55) ======
```

The failed test file, its PollingWorld fixture, and production symbols
`_handle_forge_unavailable`, `_page_forge_unavailable` and `_poll_landing`
are byte-identical to pinned base `62923db5043cf62a05a69df4cdaceb8b0d87d687`.
The native `_verify`, `_attempt_output_limit`, `_output_preflight_command`,
legacy `_OUTPUT_PREFLIGHT`, and the four required preserved modules likewise
remain unchanged from that base.

The rejected test passes alone, unedited:

```bash
uv run pytest -q tests/test_256_us1_landing_rides_out_a_forge_outage.py::test_retry_restarts_the_bound_without_resending_work
```

```text
============================== 1 passed in 0.80s ===============================
```

An ignored diagnostic pytest plugin wraps the scripted `poll_landing` activity
with `await asyncio.sleep(1)` and prints the escalation summaries before calling
the original `assert_one_page`. It leaves all production sources and original
test assertions unchanged. The same probe reproduces the multiple-page failure
on a `git archive` of the pinned base and on this branch:

```text
base:
E       ValueError: too many values to unpack (expected 1, got 3)
1 failed in 13.76s
branch:
E       ValueError: too many values to unpack (expected 1, got 3)
1 failed in 13.49s
```

The five-second outage window and fixed twelve failed reads make the one-page
expectation sensitive to read latency. This failure can occur without US1.
Repairing this separate spec-256 test would cross US1's declared write scope;
no assertion, gate, retry setting or production outage behavior was relaxed.

The complete development command above was rerun on this recovery, exit 0:

```text
======================= 1123 passed, 1 warning in 13.42s =======================
```

A new run of the unchanged declared handoff command was started, then stopped
at the blocking scope boundary after the five-minute operator ferry window
elapsed without an answer. It is **incomplete**, not a passing handoff:

```text
parallel gate records: .cache/parallel-08bd23d0aa484815a025136fe6b1c7ed
{"status": "FAIL", "errors": ["supervisor cancelled or cancellation evidence absent"]}
```

The operator question was written only to `$ATTEMPT_ARCHIVE/question`, outside
the worktree, as required. It asks whether to extend scope to repair the
spec-256 timing test or leave it for separate remediation; the latter is the
recommended scope-preserving disposition. Raw hosted evidence, probe code,
full probe logs and fresh development output remain in ignored
`.cache/269-us1/`; the interrupted gate records are at the path printed above.
The stale CLI preflight was skipped again under D-081; no factory CLI was run.
