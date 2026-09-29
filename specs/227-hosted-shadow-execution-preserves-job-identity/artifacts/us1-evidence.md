# US1 evidence

- Base revision: `430f23e2bd9d20317c57e9f75e6390d305c4864e`.
- `uv run pytest -q`: PASS (8135 tests collected; all live-tier-gated tests either passed or skipped as declared).
- `.venv/bin/ergane check output . --base-ref 430f23e2bd9d20317c57e9f75e6390d305c4864e --write-scope worktree --diff-size-limit 98304`: PASS (54,484 bytes).
  Final preflight after the bounded in-progress-job exclusion: PASS (56,908 bytes).
- Positive control: rendered workflow serial, collection, planning, four partition and metadata/aggregate commands completed with distinct whitespace/metacharacter runner names, complete disjoint serial parity and attributable provider job identities.
- Negative controls: missing, duplicated, stale-current, wrong-run/attempt/job/runner, unsuccessful and unavailable provider metadata failed; mutually forged worker result plus packet failed against frozen provider metadata; restored hosted 1800-second cutoff failed the policy; actual scaled worker timeout remained terminal failure with incomplete unsealed evidence.
- Deadline bindings: serial child `3300` seconds, hosted jobs `60` minutes, worker child `1800` seconds, and `ergane.yaml` local `test: 1800` unchanged.

| Artifact | SHA-256 |
| --- | --- |
| `.github/workflows/test.yml` | `4d76993cb865e65b87dfdaaa516678e239e4614ad1511de3dc2b1fa9b7747727` |
| `scripts/ci_evidence/aggregate.py` | `4bd404b212547289d4bd5914f428d352bfa9c6b94fef6d9e8540e95a6daebe76` |
| `scripts/ci_evidence/shadow_manifest.py` | `e401754645bf2f9c0522ef6b4a942f9133c976eeb0b21813b90ee5a50ce70a8f` |
| `tests/test_220_shadow_workflow.py` | `e3e494ed4644d0422236e5790df4ed2fd8c4ea94b0ea2f797bb4d6ac1de9b169` |
| `tests/test_227_hosted_shadow_execution.py` | `b3fb96215e4b66e321598345230c76e40189bd35e23993d531c2ddd0c1db4974` |
| `docs/ci/hosted-qualification.md` | `8213b52d4a20e9c87c0d8eeb56d1ae5d8153337b3bf93eaa1357cf8430cc2447` |
