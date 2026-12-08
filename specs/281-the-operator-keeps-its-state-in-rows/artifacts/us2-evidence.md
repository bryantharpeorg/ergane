# US2 development evidence

## Failing control, before implementation

Command: `uv run pytest -q tests/test_281_us2_a_queued_action_is_claimed_once.py`

Tool output (failure excerpt):

```text
collected 1 item

tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row FAILED [100%]

    def test_claim_records_holder_and_moves_the_queued_row(rig, now):
        grant(rig, now)
>       queue(rig, now)

tests/test_281_us2_a_queued_action_is_claimed_once.py:67:

>       assert result == status
E       assert 2 == 0

tests/test_281_us2_a_queued_action_is_claimed_once.py:50: AssertionError
----------------------------- Captured stderr call -----------------------------
usage: pytest [-h]
              {ask,answer,grant,close-grant,work,close-work,import-packet} ...
pytest: error: argument verb: invalid choice: 'queue' (choose from ask, answer, grant, close-grant, work, close-work, import-packet)
=========================== short test summary info ============================
FAILED tests/test_281_us2_a_queued_action_is_claimed_once.py::test_claim_records_holder_and_moves_the_queued_row
============================== 1 failed in 0.19s ===============================
```

The control records the grant through `main`, then attempts to queue and claim
it through `main`. The first missing verb refuses before a claim can run.
