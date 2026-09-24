# US1 validator freshness evidence

## Inputs

- Revision: `787ba8503855dca30a5b67c39feca463d0663666`.
- Accepted CI-A input: buildout `b9f0438194d86842f4477c1a6a326b62b24d0e34`,
  206-member corpus digest
  `14ba00d47368c91287240b9a7252bc6e6dd8c724ef47418367273280bb377e3d`, evidence
  SHA-256
  `6393667eecde51b3da01efe0628be014ea4002582cff324f3e652237784beee6`.
- Candidate source SHA-256:
  - `factory/roadmap/models.py`:
    `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d`
  - `factory/spec/layers.py`:
    `6aa7913ad2c71b52b44a0adda32f71e1f863e8fefb6af2a7386738e5c21e2e60`
  - `tests/test_219_validator_freshness.py`:
    `49552d947c183e00c8963404d0c63728ace48638ff8bea52c1c1e10d5229a430`

## Measurement

Command (exit `0`): the measurement driver in this section, run with
`uv run python - <<'PY'`. It used the current 206 dynamically enumerated corpus
members, target repository `Path.cwd()`, and `specs_root: specs`. It wrapped
`Path.read_text` and `yaml.safe_load` as `read_text` and `yaml.safe_load`
counters. The uncached reference cleared
`factory.roadmap.models._clear_frontmatter_cache()` before every
`validate_spec`; candidate runs cleared once before the corpus. Each run
serialized the complete `SpecValidation` report and SHA-256-hashed the ordered
JSON stream. Both wrappers were process-bounded; the command wrote no corpus
fixture.

```python
import hashlib, json, time
from dataclasses import asdict
from pathlib import Path
import yaml
import factory.roadmap.models as models
from factory.spec import validate_spec

specs_root = Path("specs")
target_repo = Path.cwd()
spec_dirs = sorted(path for path in specs_root.iterdir()
                   if path.is_dir() and (path / "spec.md").is_file())
original_read_text = Path.read_text
original_safe_load = yaml.safe_load
counts = {"read_text": 0, "yaml_safe_load": 0}
Path.read_text = lambda path, *a, **kw: (counts.__setitem__("read_text",
    counts["read_text"] + 1), original_read_text(path, *a, **kw))[1]
yaml.safe_load = lambda text: (counts.__setitem__("yaml_safe_load",
    counts["yaml_safe_load"] + 1), original_safe_load(text))[1]

def validate_all(*, fresh_each):
    models._clear_frontmatter_cache(); counts.update(read_text=0, yaml_safe_load=0)
    started = time.perf_counter(); digest = hashlib.sha256()
    for spec_dir in spec_dirs:
        if fresh_each: models._clear_frontmatter_cache()
        report = validate_spec(spec_dir, target_repo=str(target_repo),
                               specs_root=str(specs_root))
        digest.update(json.dumps(asdict(report), sort_keys=True,
                                 separators=(",", ":"), default=repr).encode())
    return digest.hexdigest(), time.perf_counter() - started, dict(counts)
```

Output:

```json
{
  "corpus_members": 206,
  "public_results_sha256": "b2dd19a3b3722e7bcc5e8584eb1763620134427a4cb93f6620733d31d0575a53",
  "baseline_seconds": 54.1,
  "baseline_counts": {"read_text": 48247, "yaml_safe_load": 43633},
  "candidate_runs": [
    {"seconds": 11.417, "counts": {"read_text": 48247, "yaml_safe_load": 1403}, "public_results_sha256": "b2dd19a3b3722e7bcc5e8584eb1763620134427a4cb93f6620733d31d0575a53"},
    {"seconds": 11.389, "counts": {"read_text": 48247, "yaml_safe_load": 1403}, "public_results_sha256": "b2dd19a3b3722e7bcc5e8584eb1763620134427a4cb93f6620733d31d0575a53"},
    {"seconds": 11.387, "counts": {"read_text": 48247, "yaml_safe_load": 1403}, "public_results_sha256": "b2dd19a3b3722e7bcc5e8584eb1763620134427a4cb93f6620733d31d0575a53"}
  ]
}
```

## Reading

The hotspot is the repeated `read_roadmap` / `_check_frontmatter` /
`_parse_frontmatter` / `yaml.safe_load` work. The accepted CI-A profile bound to
the selected seam measured 48,247 raw reads, 43,633 old YAML parses, and
YAML-parse time 149.602–152.910 seconds over three runs. This current-tree
uncached reference reproduced the exact 48,247 read and 43,633 parse counts;
the candidate measured 1,403 new YAML parses on every one of three runs. Raw
reads stayed 48,247. This is the narrower repeatable parse-work improvement.

The result summary is unchanged public results. The four report-channel JSON stream hashes were all
`b2dd19a3b3722e7bcc5e8584eb1763620134427a4cb93f6620733d31d0575a53`: unchanged
public results for all 206 members. The elapsed rows are in-process local
harness observations only; this record does not invent an overall latency
guarantee or claim any later percentage-based delivery target. Full raw gate logs
remain outside this diff.

## Checks

Focused control set: `uv run pytest -q
tests/test_089_validate_checks_fixes.py tests/test_102_unprovable_criteria.py
tests/test_133_us3_validate_spec_composition.py
tests/test_133_us4_corpus_parity.py tests/test_219_validator_freshness.py`
passed 35/35.

Declared handoff: `uv run pytest -q` exited `0` with **7468 passed, 58
skipped, 21 warnings in 668.95s (0:11:08)**. The live tier summary reported
its normal environment-only skips; the Temporal retry warnings were from those
same tests connecting to unavailable local endpoints. Full raw gate logs remain
outside this diff.

Post-rejection review: the merge-group log tail available to this node ended
without a terminal summary, so it was not treated as proof of the failing
assertion. On the exact candidate tree above, a fresh complete `uv run pytest
-q` rerun exited `0` with **7468 passed, 58 skipped, 21 warnings in 672.20s
(0:11:12)**. The same `test_roadmap_prompt_assembly.py` plus
`test_roadmap_scheduler.py` controls that previously exposed an unrelated
ephemeral-port flake passed 48/48. This rerun is failure review, not a
substitute for the independent pipeline.
