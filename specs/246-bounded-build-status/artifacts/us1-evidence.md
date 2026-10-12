# US1 local verification evidence

2026-10-12; epic `246-bounded-build-status`, node `us1`, attempt 1, branch
`factory/246-bounded-build-status/us1`. Frozen assignment base:
`eff364e4dada5c9e8f78842472878a087c0d31d7`. Tested implementation checkpoint:
`0484fdc48a3d182db8aef48acbbc2dab7f1cb8a1`. The evidence-only handoff commit
follows this checkpoint; the tested production and regression files stay identical.
All four planned source citations resolved by their named symbols at the base.

Both surfaces share a declared 10-second monotonic application waiting deadline.
The current surface preserves describe-first ordering and exact described-run
`result(follow_runs=False)`; the retained surface preserves query-first ordering.
Optional describe/decode reads share the remaining budget and preserve unavailable
spend. Owned awaitables unwind in the calling task on expiry or outer cancellation.
Local expiry retains transport codes 3/current and 2/retained and names the read;
SDK errors keep their separate transport, refusal and unknown-exception contracts.

The owned `status_read_bound` fixtures separately stall connect, describe, query,
exact completion result and optional spend describe/decode. Tests assert original
completion facts, real refusal/legacy controls, both output formats, registered CLI
dispatch, before/after owned pending identities, cancellation/finally release and
total waiting. Short tests inject 0.04 seconds through the module-local seam with
an independent 0.4-second watchdog. Cumulative controls use 0.20/0.28 seconds.
The missing-containment negative control exercises the watchdog after bypassing
the helper. These fixtures establish application containment, with no measured
infinite real-SDK wait and no pilot or comparison credit.

Development failures are retained in `.cache/246-status/`. Initial scaffolding
also exposed three incorrect expectations about the existing unknown-worker
revision notice; these were corrected and duplicate parameter cases consolidated.
The corrected pre-implementation run then failed only the fourteen stalled-read
cases. The first implementation run exposed a local import shadowing the already
hoisted `EXIT_TRANSPORT`; removing those redundant imports corrected it.
Compact terminal output from those runs:

```text
$ uv run pytest -q tests/test_246_maintenance_boundary.py
======================== 19 failed, 25 passed in 7.09s =========================
$ uv run pytest -q tests/test_246_maintenance_boundary.py
FAILED tests/test_246_maintenance_boundary.py::test_status_read_bound[current-result-json]
======================== 14 failed, 28 passed in 6.12s =========================
$ uv run pytest -q tests/test_246_maintenance_boundary.py tests/test_ergane_build_status_refusal.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py tests/test_239_recorded_persona_snapshot.py -k 'not recorded_retry and not recorded_resolution and not actual and not replay and not launch and not environment'
E       UnboundLocalError: cannot access local variable 'EXIT_TRANSPORT' where it is not associated with a value
========== 63 failed, 89 passed, 20 deselected, 13 warnings in 8.30s ===========
```

Final focused commands and terminal outcomes; the first contains all 99 new
boundary tests and 64 existing controls, including the unchanged dynamic Temporal
guard discovery and its unknown-exception negative control:

```text
$ uv run pytest -q tests/test_246_maintenance_boundary.py tests/test_ergane_build_status_refusal.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py
============================= 163 passed in 4.56s ==============================
$ uv run pytest -q tests/test_239_recorded_persona_snapshot.py -k 'completed_status or unusable_completion or supported_status or noncompleted_status or exact_completion'
====================== 28 passed, 38 deselected in 0.96s =======================
```

The exact frozen-base preflight preceded the complete unchanged declared gate:

```text
$ ergane check output . --base-ref eff364e4dada5c9e8f78842472878a087c0d31d7 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 33057
limit_bytes: 98304
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
parallel gate records: .cache/parallel-299c4befdc504652991b79f9f3886c8d
{"status": "PASS", "errors": []}
```

Gate exit 0. The audited raw union covers all 8,953 collected tests with 8,895
passing and 58 skipping under the existing policy, zero failures and zero
deselection. All 99 new boundary tests passed in this run. All four observed
worker exits are 0; worker 3 is exclusive. The gate reported maximum workers 4,
shared CPU budget `[0, 1, 2, 3]` and `cancelled: false`. Observed worker durations
in seconds, copied from the aggregate: `1282.709691711003`,
`2130.555905161891`, `1264.7742824989837`, `108.76544430386275`.
Executor seconds sum to `4786.8053236757405`; the observed executor span is
`2240.1103686618153` seconds. Complete raw outcomes, ownership, source and timing
records remain under the printed ignored gate directory. Development logs are
`test-first.log`, `test-first-corrected.log`, `focused-implementation.log`,
`focused-controls.log`, `focused-boundary.log`, `focused-final.log` and
`completion-controls.log` under `.cache/246-status/`.

Gate run identity: `372ea479a3df474b8e76c80981b0302a`.
Source SHA-256: `9986674b44dbf9eecb5f7ca696ec0b9711913c7b302468a1dc74c5c1f574c12d`.
Inventory SHA-256: `73957a04ff537cb97ef4440051b8788a654f1c62b26365958c04211c921bda59`.
Tested file SHA-256 values, unchanged after the gate:

```text
2af69f70780f521cb9436502ebcc6f5bc7d437599d7604ee3b77c39021856390  factory/workgraph/cli.py
987c11f8b6c989695d481737932359aa4b7f737c61c19ccfdc6174299b9f122e  factory/cli/nouns/build.py
f5eeb9605d60671d672dc1bb1cb5b0fc08fb74dd427fb9bfe00c7e016b78ccaf  tests/test_246_maintenance_boundary.py
```

Available gate cost is `cost_usd: null`. Producing-attempt account usage, tokens
and dollars are unavailable here and remain unknown. No zero-cost claim is made.
The unchanged outer `declared_pipeline`, independent Kimi judgment, protected
speculative-merge checks, landing and factual attestation remain required and
pending. This record supplies local verification facts only.

The same exact preflight also passed with this evidence file present, before
adding this short transcript. A final repetition follows the evidence commit:

```text
$ ergane check output . --base-ref eff364e4dada5c9e8f78842472878a087c0d31d7 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 39829
limit_bytes: 98304
```
