# Validator qualification

`scripts/ci_evidence/compare_validator.py` is the US2 comparison boundary. It
does not cache validator results, freeze a corpus list, change validator
behavior, or share findings stores between sides. A comparison requires two
resolved roots; the driver refuses when they resolve to the same tree.

## Parity

The reference root is a separate checkout at the accepted pre-optimization
revision; its worker imports only that root's modules. The candidate root is the
tree under qualification. The target repository is the workload's input overlay,
not a source of the implementation under test, so pass one fixed target to both
sides. Run:

```sh
uv run python -m scripts.ci_evidence.compare_validator \
  --candidate-root "$PWD" \
  --reference-root /path/to/baseline-checkout \
  --output /path/to/parity.json
```

The driver launches one worker per side with that side's root as `cwd` and
`PYTHONPATH`, and gives each worker its own temporary findings root. Each worker
enumerates direct `specs/<dir>/spec.md` members afresh, drives `validate_spec`
and the CLI entry point, and records `findings`, `refusals`, `advisories`,
`information`, `skipped`, `checked`, judge evidence, CLI stdout, stderr and exit
status. Only the declared candidate, reference, specs, target and findings-store
prefixes are normalized; channel order and all semantic fields remain exact. The
result preserves source hashes, the matched corpus content hash, and the
normalized public-results summary hash beside both worker identities.

Negative controls must mutate one serialized side, not the driver's
intermediate: severity, an invented finding, a removed checked layer, a removed
corpus member, or an unchanged CLI renderer. Each must yield the corresponding
corpus or channel difference. The compact fixture test also deep-copies both
results and asserts they are distinct objects before corruption.

## Profiles

```sh
uv run python -m scripts.ci_evidence.compare_validator \
  --profile \
  --candidate-root "$PWD" \
  --reference-root /path/to/baseline-checkout \
  --repeats 3 \
  --output /path/to/profile.json
```

Profiles run the complete handed corpus through the real library once per
repeat. They preserve fresh enumeration and byte reads, clear the accepted US1
parser-intermediate reuse between candidate runs when that seam exists, and
count `Path.read_text`, `yaml.safe_load`, `_check_frontmatter` and
`read_roadmap`. The export records raw-read and parse-time medians, extrema and
population variance for both sides, together with matched corpus content and
locked-environment hashes. Counts prove the selected redundant parse work is
reduced; a profile is not overall-latency proof and does not claim a later
percentage-based delivery target.

## Complete serial qualification

The focused parity/profile test is fast feedback only. The qualification record
must carry the complete serial command, terminal status, completion flag,
earlier assertion failures, and contention or timeout evidence:

```json
{
  "focused": {"status": "pass"},
  "serial": {
    "status": "pass",
    "complete": true,
    "assertion_failures": [],
    "contention": null
  }
}
```

`evaluate_qualification` holds the optimization when the serial run is missing,
incomplete, failing, or records failures or contention. A timeout or contention
record never replaces the declared 1800-second `uv run pytest -q` gate, and
focused evidence is never released before that gate's complete terminal summary.
