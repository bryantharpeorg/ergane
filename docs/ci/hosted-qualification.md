# Hosted shadow qualification handoff

This workflow adds shadow-only qualification without changing landing authority.
The required serial `test` check remains the only required job, with the same
locked setup, `uv run pytest -q`, 60-minute deadline and protected triggers.
The shadow jobs are disabled unless the repository variable
`CI_SHADOW_QUALIFICATION` is exactly `enabled`; absence or any other value runs
no collection, partition or result job.
Set only `CI_SHADOW_QUALIFICATION=enabled`.

When the Operator later enables a qualification window, record the complete
workflow run/attempt and then require:

1. the exact required serial `test` check and native merge-group check for the
   same source and speculative merge revision;
2. the instrumented serial-control packet, fresh collection plan and at most
   four partition artifacts all under one run/attempt/checkout identity;
3. collection before the worker phase, `max-parallel: 4` and `fail-fast: false`,
   with no nested parity worker in any partition command; and
4. `shadow-result` to require every prior job success, re-read raw phase streams
   and hashes, and prove serial/partition outcome parity with complete disjoint
   inventory. Missing, failed, stale, foreign or duplicate evidence fails.

The aggregate manifest is built only from a separately exported current-attempt
job metadata stream. Manifest v2 carries each partition's expected job and
runner; that expectation is independent of worker results and raw packets. The
aggregator still verifies manifest v1 as supported legacy same-runner evidence.

Each phase must bind the exact run/attempt/checkout identity and reject prior
attempt, stale, foreign or incomplete evidence.

The aggregate artifact and aggregate job are evidence for the Operator's
qualification decision only. They are not required checks, cannot authorize a
landing, and do not replace the native merge-group checks. No hosted timing
establishes faster actual landing while the serial required gate remains
authoritative. Rollout, retention beyond seven days, or any active aggregate
gate requires a separate authorized change.
