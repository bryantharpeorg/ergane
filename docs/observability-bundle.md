# Epic observability bundle

Every terminal epic publishes a local, versioned retrospective beneath the resolved
runtime root:

```text
observability/<target>/<epic>/<run-id>/
├── run.json
├── events.jsonl
├── nodes/
│   └── <node-id>.json
└── summary.md
```

`observability/<target>/<epic>/latest.json` names the latest run without requiring a
dashboard to scrape worker logs or guess from directory timestamps. The schema identity
is `ergane-observability/v1`.

`run.json` carries the run identity, outcome, total and phase durations, worker revision,
target commit, concurrency/ladder/landing settings and a hash of those settings.
`events.jsonl` is the timestamped lifecycle stream: DAG readiness and blockers, dispatch,
agent, gate, judge, idle, escalation, queue and merge transitions. Each node document
joins the workflow snapshot with launch routing, verification, judge, usage, landing and
recovery evidence.

Phase totals are **work-seconds**, not mutually exclusive wall-clock buckets: nested
verification/gate/judge intervals and intervals from parallel nodes intentionally
overlap. `durations_s.covered_union` merges all matched start/end intervals once, and
`durations_s.uncovered` is wall time minus that union. Consumers reconcile wall time as
`covered_union + uncovered`; they must not add the per-phase totals. An unmatched start
remains visible in `events.jsonl` but contributes no invented duration.

Unknown measurements are JSON `null`, not zero. Usage status says whether measurements
are complete, partial or unavailable. Provider latency remains `null` until a source
records it. Full prompts, model output and gate output are never copied. Credential-shaped
strings in bounded error/reason fields are replaced with `[REDACTED]`.

Publication is staged and renamed as a directory. An idempotent activity retry replaces
the same run and removes stale node files. Export failure is returned on `EpicStatus` as
`observability_error`; it never changes the epic or node verdict.

Bundles have no automatic expiry or pruning in schema v1. They are retained until an
operator archives or deletes the specific run directory; `latest.json` is only a
discovery pointer and is not a retention boundary. A future automatic retention policy
must be explicit, preserve pinned/exported runs, and publish a new schema version if it
changes what offline analysis can assume is present.

`summary.md` reports wall time, a DAG critical path weighted by each node's unioned active
intervals, merged-node throughput, retries, known spend plus its completeness, and notable
terminal failure classifications. The event stream and node documents remain authoritative
for analysis.
