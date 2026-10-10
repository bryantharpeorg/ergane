# US2 implementation evidence

This note records the implementation evidence and the exact raw-record locations
for the required handoff order. It grants no activation, dispatch, landing,
hosted comparison, pilot, publication, or sandbox authority.

## Focused verification

```text
$ uv run pytest -q tests/test_239_serial_comparison.py
8 passed in 8.35s
```

The new controls cover independent complete serial/parallel contracts, exact
checkouts, locked toolchain, raw uploads, rendered dependency refusals, unsafe
fanout, live drift, prospective-receipt/source binding, forward/inverse
round-trips, and the closed pending qualification contract.

```text
$ uv run pytest -q tests/test_239_serial_comparison.py \
   tests/test_237_combined_pipeline.py::test_comparison_profiles_preserve_parallel_owner_and_add_serial_owner \
   tests/test_221_activation_patch.py::test_unknown_identity_fallback_runs_one_real_child
10 passed in 8.42s
```

An earlier affected run of `tests/test_239_serial_comparison.py
tests/test_237_combined_pipeline.py tests/test_239_prospective_pilot.py` failed
one nested control because a module-level PyYAML import made the historical
activation fixture unavailable. The import was moved into workflow validation;
the affected fallback control then passed. The failure and correction are
retained here rather than hidden.

## Predetermined handoff records

The complete parallel builder is invoked with:

```text
uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400
```

Its raw records are owned by the gate under `.cache/parallel-<source_sha256>`;
inspect the exact directory printed by that command.

The complete local serial record is predetermined as
`.cache/239/us2-local-serial`. It is produced only after the parallel builder
passes, using the same working source, `uv.lock`, and complete `-q` inventory:

```text
HEAD=$(git rev-parse HEAD)
SOURCE_SHA256=$(uv run python -c 'from pathlib import Path; from scripts.ci_evidence.parallel_gate import source_identity; print(source_identity(Path("."))["sha256"])')
uv run python scripts/ci_evidence/record_serial.py \
  --record-dir .cache/239/us2-local-serial \
  --repo . --checkout-sha "$HEAD" --source-head "$HEAD" \
  --event-sha "$HEAD" --workflow local-full \
  --run-id 239-us2-local-serial --attempt 1 --job-id serial \
  --runner local --dependency-lock uv.lock \
  --run-input "source_sha256=$SOURCE_SHA256" \
  --run-input "git_head=$HEAD" \
  --run-input "base_commit=eb3b8d480ed036d95e1d9a042398094255ba154d" \
  --timeout-seconds 5400 -- -q
```

Inspect `packet.json`, `events.jsonl`, `output.txt`, `error.txt`, and
`identity-start.json` in that directory. The recorder preserves failed,
incomplete, and complete outcomes without rewriting them. No timing or hosted
qualification result is claimed by this note.
