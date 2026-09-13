# 180 US1 owner-kill lifecycle evidence

## Focused lifecycle tests

Real time-skipping `EpicWorkflow`, a real `CredentialOwnerRoots`, and a private
temporary owner root exercised the public workflow and activity seams. The
holder admitted through the real owner API kept the declaration busy.

```text
uv run pytest tests/test_180_us1_subscription_owner_kill.py tests/test_159_us2_codex_owner.py tests/test_interpreter_us1.py -q
24 passed in 3.24s
```

The BUSY-kill and redelivery cases both ended `KILLED` with attempt `0`, empty
attempt history, empty ladder, no child-workflow initiation, no key issuance, no
agent launch, no candidate directory, and no owner release. The holder's
`active-lease.json` bytes were unchanged after release to the original holder.
The pre-admission case recorded zero BUSY calls and zero release calls; the
immediate post-BUSY redelivery case recorded exactly one BUSY call and zero
release calls, and settled in the same pre-attempt state.

The mixed graph stayed live long enough for the gateway node to reach `PASSED`
while the subscription node waited on the owner. Gateway key requests and
attempts carried only the gateway route; their JSON payloads contained neither
the owner id, owner directory, nor `"candidates"`. The subscription node ended
`KILLED` with no owner release or candidate write.

## Assembled input size

Measured from the story branch point `752cb595ec07120e4f61b2bcede4357e611dc61d`
using `factory.verify.diffbounds.assembled`:

```text
assembled_diff_bytes = 19093
diff_input_limit     = 65536
within_limit         = true
```

## Full declared gate

`ergane.yaml` declares `uv run pytest -q`. The post-implementation full gate
collected 6,756 tests: `6697 passed, 58 skipped`, with one unrelated failure in
`tests/test_110_us1_demo_first_boot.py::test_probe_refusal_prints_stderr_and_a_remedy_and_dispatches_nothing`.
That failure is outside US1 and its CLI call list already passes the preceding
dispatch assertion before failing its no-"ship" guard. It was not changed by
this story.
