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
