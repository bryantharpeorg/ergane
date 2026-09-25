# US1 evidence

Revision: `0d91eea12b6d4a2d7ceed0b18ae5d567cfe7b283`
Branch: `factory/223-delta-preflight-preserves-complete-refinement-coverage/us1`

## Regression-first run

Command:

```bash
uv run pytest -q tests/test_223_delta_refinement_preflight.py
```

Exit: `1`. Result: `4 failed`.
First failure: `AttributeError: 'WorkGraph' object has no attribute 'satisfied_stories'`.

## Focused controls after implementation

Command:

```bash
uv run pytest -q tests/test_223_delta_refinement_preflight.py tests/test_delta.py tests/test_198_us2_refinement_record.py tests/test_195_us4_builder_boundary.py tests/test_workgraph_models.py
```

Exit: `0`. Result: `111 passed in 1.53s`.

## Complete declared handoff gate

Command:

```bash
uv run pytest -q
```

Exit: `0`. Result:
`7472 passed, 58 skipped, 22 warnings in 685.06s (0:11:25)`.

## Diff and serialization boundary

Command:

```bash
git diff --check
git diff --stat
```

Exit: `0`. Stat:
`5 files changed, 48 insertions(+), 1 deletion(-)` before evidence.

The regression serializes `WorkGraph` through `dataclasses.asdict`, JSON, the
legacy workgraph loader, and the shipped build loader. It asserts the additive
account survives both loads and that only `US2` remains runnable. Validation
exercises overlap and malformed revisions before preflight; refinement controls
exercise missing and invented record coverage identically at direct and roadmap
boundaries; compatibility controls preserve a full graph and refuse an
unexplained remainder.

## Artifact hashes

```text
25e7097a72859c320a5bc2008d3f7925456c2cfc5db8995356655b54c6deb18d  tests/test_223_delta_refinement_preflight.py
d462ae682c1d95eb0b3358119391e47662f6bdd663a8808e88356794d404d5ae  factory/workgraph/models.py
6dac2e8bd877018e26fb18c67ff7c5879e7d4b59281d03cc29edff6a0ef74f15  factory/workgraph/delta.py
18153cee58740abfd098ce8d7ce7c51331a35ea29be6490f17d4a8b16b84b1d0  factory/workgraph/cli.py
8ff4ce9b36ef9896810380355187a1c6311acdf8252a7b7ef7bf89c07505ea50  factory/cli/nouns/build.py
2816467055542ea30cbf961b932fad010acf3906f3b324a3b0a9173192d8fc0d  factory/spec/refinement.py
```
