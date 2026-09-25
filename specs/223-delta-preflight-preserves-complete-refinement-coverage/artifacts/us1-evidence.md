# US1 evidence

Revision: `466a8e66db0e844e91711988807c448aeae7a3ad`
Branch: `factory/223-delta-preflight-preserves-complete-refinement-coverage/us1`

## Regression-first run

Command:

```bash
uv run pytest -q tests/test_223_delta_refinement_preflight.py
```

Exit: `1`. Result: `6 failed`. First failure:
`TypeError: WorkGraph.__init__() got an unexpected keyword argument
'satisfied_stories'`.

## Focused controls after implementation

Command:

```bash
uv run pytest -q tests/test_223_delta_refinement_preflight.py tests/test_delta.py tests/test_198_us2_refinement_record.py tests/test_195_us4_builder_boundary.py tests/test_workgraph_models.py
```

Exit: `0`. Result: `113 passed in 1.84s`.

## Complete declared handoff gate

Command:

```bash
uv run pytest -q
```

Exit: `0`. Result:
`7474 passed, 58 skipped, 21 warnings in 670.05s (0:11:10)`.

## Diff and serialization boundary

Command:

```bash
git diff --check
git diff --stat
```

Exit: `0`. Tracked stat:
`6 files changed, 85 insertions(+), 3 deletions(-)`.

The regression round-trips `WorkGraph` through JSON, both supported loaders,
and Temporal's `DataConverter`. It validates a derived US2-only graph, proves
its complete US1+US2 record passes, and confirms only `US2` remains runnable.
Real direct-build and roadmap controls start the valid remainder once; malformed
provenance, overlap, and unexplained omission start zero children. Missing and
invented record keys use the same coverage wording at both preflight boundaries.

## Artifact hashes

```text
a0901c077b98e9c4f803940e00e13bc576f725a8a1cd0bd9a7cba1b885323e1d  tests/test_223_delta_refinement_preflight.py
df95bc947507b29f128a6aa5d48100554a45bd5e00fd2e40b64ae95bb70ad073  factory/workgraph/models.py
6dac2e8bd877018e26fb18c67ff7c5879e7d4b59281d03cc29edff6a0ef74f15  factory/workgraph/delta.py
18153cee58740abfd098ce8d7ce7c51331a35ea29be6490f17d4a8b16b84b1d0  factory/workgraph/cli.py
8ff4ce9b36ef9896810380355187a1c6311acdf8252a7b7ef7bf89c07505ea50  factory/cli/nouns/build.py
32d7a4f6aaa7a0dabf292a2464e34dd6f56b84e0974b7f2f8958cb3f886d4cfd  factory/spec/refinement.py
997d154423fdf236685b2aab941e5a1951f01c64ba2684491d990e0f9b1c8da1  factory/workgraph/preflight.py
```
