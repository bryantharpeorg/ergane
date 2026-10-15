# US2 verification evidence

Base: `a62f349f3a72f41e6e36b37c78450353860e7af7` (US1 landed).
Only US2 open/enqueue behavior, its defaulted landing field and its tests change.
Citations were resolved by symbol; the US1 page and poll symbols have moved.
All forge responses below are scripted; these tests contact no live forge.
Full logs remain under ignored `.cache/us2/`; bounded verbatim excerpts follow.

## Failing controls before implementation (T009)

The prior attempt's test draft was reviewed and run fresh on this base.

```text
$ uv run pytest -q -s tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[first] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
requests: open=3 enqueue=0 poll=0 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_open_retries_the_same_branch_pr_then_merges[requeue] us1  MERGED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable  reason: GH_REFUSED: error connecting to api.github.com: connection refused (scripted)
requests: open=5 enqueue=2 poll=5 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[first] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable
requests: open=1 enqueue=1 poll=0 pages=0
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_rejected_enqueue_retries_after_reads_without_spending_recovery[requeue] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 555555555555  landing head unavailable
requests: open=2 enqueue=2 poll=1 pages=1
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_deterministic_push_refusals_keep_their_routes[LANDING_REF_CONFLICT] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: LANDING_REF_CONFLICT: stale origin ref (scripted)
requests: open=1 enqueue=0 poll=0 pages=1
tests/test_256_us2_open_and_enqueue_ride_out_an_outage.py::test_deterministic_push_refusals_keep_their_routes[LANDING_PUSH_REFUSED] us1  KILLED  attempt 1  factory/demo-loans/us1  persona implementer  model implementer-alias  base 999999999999  landing head unavailable  reason: LANDING_PUSH_REFUSED: worktree belongs to another repository (scripted)
requests: open=1 enqueue=0 poll=0 pages=0
========================= 15 failed, 2 passed in 3.28s =========================
```

The first open stops after Temporal's three attempts; the requeue open consumes
recovery instead of exposing an outage window. Rejected enqueues kill or page
immediately. The deterministic push controls already pass.
