# US2 implementation evidence

This note records the implementation contract and predetermined record locations. It grants no dispatch, landing, hosted comparison, pilot, publication, or sandbox authority, and claims no native, Kimi, timing, or performance result.

The tracked controls cover both complete hosted profiles, exact checkout, lock, raw uploads, rendered dependency refusals, unsafe fanout, live drift, forward/inverse review round-trips, prospective-receipt/source binding, owned serial inventory and cleanup, ordinary 239 admission, and the listed substitution refusals.

Before builder launch, inspect `.cache/inventory-comparison.json`: it must report zero missing or changed inherited IDs and zero deselected IDs. This membership fact is a prerequisite, not a test-result claim.

After the exact output check, run the complete parallel builder:

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Its raw records are under the `.cache/parallel-<source_sha256>` path printed by that successful command.

Only after that PASS, run the owned local wrapper, which exports and hash-binds the complete `-q` inventory before launch and enforces 5400/5760-second bounds:

```text
HEAD=$(git rev-parse HEAD)
uv run python scripts/ci_evidence/record_serial.py \
  --record-dir .cache/239/us2-local-serial --repo . --source-repo . \
  --checkout-sha "$HEAD" --source-head "$HEAD" --event-sha "$HEAD" \
  --workflow local-full --run-id 239-us2-local-serial --attempt 1 \
  --job-id serial --runner local --dependency-lock uv.lock \
  --owned-local-serial --timeout-seconds 5400 \
  --outer-timeout-seconds 5760 -- -q
```

Inspect `inventory.json`, `packet.json`, `events.jsonl`, `observed.json`, and child artifacts there. Measured receipts stay outside tracked source. Any tracked-byte change invalidates both prerequisites; rerun them in order before unchanged native, Kimi, and protected delivery. Hosted qualification remains pending.
