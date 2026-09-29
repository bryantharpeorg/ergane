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

Each phase must bind the exact run/attempt/checkout identity and reject prior
attempt, stale, foreign or incomplete evidence.

The corrective workflow places GitHub context expressions only on consuming
steps. Identity and runner values are passed through quoted expanded environment
variables, never as shell tokens. It reads the current attempt's jobs, expected
fixed job names and runner names into a v2 aggregate manifest; successful
aggregation requires every expected worker result and raw packet to match that
independent source. The serial recorder permits 3300 seconds inside the unchanged
60-minute whole-job deadline, leaving explicit cleanup and artifact headroom;
the local 1800-second gate and worker partition deadline are unchanged.

The provider's `head_sha` binds the source revision. The revision checked out,
recorded in worker artifacts, results and raw records, and compared by
aggregation remains the synthetic pull-request merge revision; those two SHA
domains are kept separate and cannot be collapsed.

The aggregate artifact and aggregate job are evidence for the Operator's
qualification decision only. They are not required checks, cannot authorize a
landing, and do not replace the native merge-group checks. No hosted timing
establishes faster actual landing while the serial required gate remains
authoritative. Rollout, retention beyond seven days, or any active aggregate
gate requires a separate authorized change.
