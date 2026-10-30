# US4 credential handback evidence

Base: `4f3492d04256866281e16575dff185ce157db7ff`. Only the new test
was present for this control; production code was unchanged. Output excerpt
from `uv run pytest -q -s tests/test_252_us4_worker_owner_handback.py -k completed`:

```text
tests/test_252_us4_worker_owner_handback.py::test_rotated_credential_returns_after_every_fenced_ending[completed] handback: journal_exists=False generations=[]
FAILED
>       assert (owner / "journal.jsonl").exists(), "no journal.jsonl: owner handback did not run"
E       AssertionError: no journal.jsonl: owner handback did not run
======================= 1 failed, 3 deselected in 0.37s ========================
```

The real stub child completed after rotating its token, but neither a journal
nor a committed generation was created. Full control log retained outside the
patch at `/tmp/us4-base-control.log`.

Passing development run (all four existing regression files unedited):

```text
$ uv run pytest -q tests/test_252_us4_worker_owner_handback.py tests/test_builder_launch_allowance.py tests/test_builder_credential_lifecycle.py tests/test_155_us3_codex_subscription.py tests/test_temporal_payload_shape.py
tests/test_252_us4_worker_owner_handback.py::test_rotated_credential_returns_after_every_fenced_ending[completed] PASSED [  0%]
tests/test_252_us4_worker_owner_handback.py::test_rotated_credential_returns_after_every_fenced_ending[timeout] PASSED [  0%]
tests/test_252_us4_worker_owner_handback.py::test_rotated_credential_returns_after_every_fenced_ending[cancelled] PASSED [  1%]
tests/test_252_us4_worker_owner_handback.py::test_rotated_credential_returns_after_every_fenced_ending[agent_error] PASSED [  1%]
tests/test_252_us4_worker_owner_handback.py::test_owner_intent_is_durable_before_child_spawn PASSED [  1%]
tests/test_252_us4_worker_owner_handback.py::test_redelivery_seeds_from_committed_refresh_and_preserves_bootstrap PASSED [  2%]
tests/test_252_us4_worker_owner_handback.py::test_uncertain_delivery_retains_owner_without_committing[provider-rejection] PASSED [  2%]
tests/test_252_us4_worker_owner_handback.py::test_uncertain_delivery_retains_owner_without_committing[unproved-fence] PASSED [  2%]
tests/test_builder_launch_allowance.py::test_delivery_retries_questions_and_recovery_spend_the_same_cap PASSED [  9%]
tests/test_builder_credential_lifecycle.py::test_actual_child_refresh_is_committed_after_every_fenced_ending[completed] PASSED [ 29%]
============================= 274 passed in 4.85s ==============================
```

Full development output: `/tmp/us4-development.log`. The new file also covers
the six pre-readiness/discovery refusals, ten read-only resolver declarations,
and the no-admission launch. The output check before handoff:

```text
$ ergane check output . --base-ref 4f3492d04256866281e16575dff185ce157db7ff --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 24940
limit_bytes: 98304
```

The first full gate was cancelled after existing boundary tests exposed a
missing-field compatibility regression in the activity guard. A direct rerun
of `test_legacy_attempt_keeps_today_adapter_behavior` reproduced:

```text
factory/activities/agent_activities.py:615: in run_agent_attempt
    or context.codex_owner is not None):
E   AttributeError: 'types.SimpleNamespace' object has no attribute 'codex_owner'
============================== 1 failed in 0.12s ===============================
```

The guard now uses `getattr`, as its existing allowance guard does. Passing
run on that correction, including the original development set and all four
affected boundary files, unedited:

```text
$ uv run pytest -q tests/test_252_us4_worker_owner_handback.py tests/test_builder_launch_allowance.py tests/test_builder_credential_lifecycle.py tests/test_155_us3_codex_subscription.py tests/test_temporal_payload_shape.py tests/test_195_us4_builder_boundary.py tests/test_195_us7_activity_execution.py tests/test_195_us8_executable_identity.py tests/test_195_us9_deployment_identity.py
============================= 305 passed in 6.55s ==============================
```

Full correction output: `/tmp/us4-compatibility.log`.

Complete unchanged declared gate, on code checkpoint `55d428e`:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-2752799b0681445abd8688d4b74929e2
{"status": "PASS", "errors": []}
```

Full handoff output: `/tmp/us4-handoff-final.log`; raw partition records remain
under the ignored `.cache` directory named above. Only this result was appended
after the complete gate; production and test code remain at that checkpoint.
