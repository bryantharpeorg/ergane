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

Unknown measurements are JSON `null`, not zero. Usage status says whether measurements
are complete, partial or unavailable. Provider latency remains `null` until a source
records it. Full prompts, model output and gate output are never copied. Credential-shaped
strings in bounded error/reason fields are replaced with `[REDACTED]`.

Publication is staged and renamed as a directory. An idempotent activity retry replaces
the same run and removes stale node files. Export failure is returned on `EpicStatus` as
`observability_error`; it never changes the epic or node verdict.
