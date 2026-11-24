# 142 US3 — evidence: an answered question leaves a record, not a hole

Produced in the worktree (T030) by a pytest `-s` print, not by the `ergane` CLI:

```text
uv run pytest -q -s tests/test_142_us3_answered_question_record.py::test_an_answered_and_an_expired_question_on_one_node_are_recorded_apart
```

One node asked two questions. Attempt 1 asked, and the operator answered. Attempt 2
asked, and nobody answered, so the question expired. Attempt 3 passed. The object
below is the node's entry in the status document (`nodes.us1`, the shape
`ergane build status --json` carries, `factory/workgraph/workflow.py:1213`). Each
record also carries `ordinary_allowance_after`, the count `_attempts_spent` reads
once that record is in the history.

Reading it:

- Record 1 is the answered question. Its `uncharged_reason` names the pause
  (`answered-question`) and its verdict is `FAIL`. The ordinary allowance stays at 0.
- Record 2 is the expired question. It has no `uncharged_reason`, so it is a charged
  FAIL, and the allowance moves to 1.
- Record 3 is the landing. The allowance moves to 2.
- `launch_ordinal` is 3, one per launch. `ladder_ordinal` is 2. The answered record
  moved neither the allowance nor the ladder count. The expiry and the landing did.

```text
{
  "history": [
    {
      "attempt": 1,
      "credential_source": null,
      "judge_outcome": null,
      "model_alias": "owned-sol",
      "ordinary_allowance_after": 0,
      "persona": "implementer",
      "pre_agent": false,
      "uncharged_reason": "answered-question",
      "verdict": "FAIL"
    },
    {
      "attempt": 2,
      "credential_source": null,
      "judge_outcome": null,
      "model_alias": "owned-sol",
      "ordinary_allowance_after": 1,
      "persona": "implementer",
      "pre_agent": false,
      "uncharged_reason": "",
      "verdict": "FAIL"
    },
    {
      "attempt": 3,
      "credential_source": null,
      "judge_outcome": null,
      "model_alias": "owned-sol",
      "ordinary_allowance_after": 2,
      "persona": "implementer",
      "pre_agent": false,
      "uncharged_reason": "",
      "verdict": "PASS"
    }
  ],
  "ladder_ordinal": 2,
  "launch_ordinal": 3
}
```
