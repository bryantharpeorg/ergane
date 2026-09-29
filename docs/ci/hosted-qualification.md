# Hosted shadow qualification handoff

This workflow adds shadow-only qualification without changing landing authority.
The required serial `test` check remains the only required job, with the same
locked setup, `uv run pytest -q`, 60-minute deadline and protected triggers.
The shadow jobs are disabled unless the repository variable
`CI_SHADOW_QUALIFICATION` is exactly `enabled`; absence or any other value runs
no collection, partition or result job.
Set only `CI_SHADOW_QUALIFICATION=enabled`.

The corrective workflow passes GitHub-supplied identity through job
environment names and quoted expansion, never as unquoted shell words or extra
pytest arguments. Partition jobs carry fixed names (`partition-0` through
`partition-3`), and aggregation is assembled from current-attempt Actions job
metadata fetched with the job token. Provider job name, run, attempt, checkout,
conclusion and runner are validated independently of worker result/packet
claims; the v1 same-runner manifest remains a legacy read path.

When the Operator later enables a qualification window, record the complete
workflow run/attempt and then require:

1. the exact required serial `test` check and native merge-group check for the
   same source and speculative merge revision;
2. the instrumented serial-control packet, fresh collection plan and at most
   four partition artifacts all under one run/attempt/checkout identity;
3. collection before the worker phase, `max-parallel: 4` and `fail-fast: false`,
   with no nested parity worker in any partition command;
4. a 3300-second serial child allowance inside each unchanged 60-minute hosted
   job, preserving the unchanged 1800-second local gate and worker limit; and
5. `shadow-result` to require every prior job success, re-read raw phase streams
   and hashes, and prove serial/partition outcome parity with complete disjoint
   inventory. Missing, failed, stale, foreign or duplicate evidence fails.

Each phase must bind the exact run/attempt/checkout identity and reject prior
attempt, stale, foreign or incomplete evidence.

The aggregate artifact and aggregate job are evidence for the Operator's
qualification decision only. They are not required checks, cannot authorize a
landing, and do not replace the native merge-group checks. No hosted timing
establishes faster actual landing while the serial required gate remains
authoritative. Rollout, retention beyond seven days, or any active aggregate
gate requires a separate authorized change.
