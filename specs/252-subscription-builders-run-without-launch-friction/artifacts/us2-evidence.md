# US2 evidence

Control on unchanged production base `031e93856ba601f255594f568591cc09dcc47da4`
(US1 and US4 present). The end-to-end fixture has no allowance, an organization-owned
private Ergane profile and both worker owner variables. Raw pytest excerpts:

```text
$ uv run pytest -q -s tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py
tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py::test_ordinary_launches_resolve_once_and_hand_back_rotated_credential worker_resolvers=0 launch_owners=[False]
E       AssertionError: assert 0 == 1
temporalio.exceptions.ApplicationError: BUILDER_READINESS_REFUSAL: builder readiness evidence unavailable: owner-admission=credential-bearing reason is unavailable
========================= 1 failed, 1 warning in 0.38s =========================
```

Passing acceptance run (real resolver, admission/release and Codex adapter over
stub CLI; both histories replay in memory, with no history artifact):

```text
$ uv run pytest -q -s tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py
tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py::test_ordinary_launches_resolve_once_and_hand_back_rotated_credential[False] worker_resolvers=1 launch_owners=[True, True]
tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py::test_ordinary_launches_resolve_once_and_hand_back_rotated_credential[True] worker_resolvers=0 launch_owners=[True, True]
======================== 21 passed, 1 warning in 4.16s =========================
```

The tests assert the two committed rotated generations, unchanged bootstrap,
released leases, mixed-allowance reservations, both half declarations, no-owner
and non-Codex paths, retained ordinary/recovery owners, target observations and
both enabled/forced-off patch histories. The forced-off history is made over
the same two-node real-adapter fixture and replays against the changed workflow.

Development checks, with the seven preserved files unedited:

```text
$ uv run pytest -q tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_239_recorded_persona_snapshot.py tests/test_builder_reasoning_effort.py tests/test_180_us1_stop_before_attempt.py tests/test_180_us2_owner_bracket.py tests/test_builder_launch_allowance.py tests/test_190_us3_governance.py tests/test_temporal_payload_shape.py
====================== 369 passed, 15 warnings in 38.71s =======================
```
