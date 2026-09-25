# US1 Evidence: 223 Delta Preflight Preserves Complete Refinement Coverage

## Candidate

- Worktree: `factory/223-delta-preflight-preserves-complete-refinement-coverage/us1`
- Base revision: `91213ff31f055e04372cbd5d7c43786312b3637a`
- Implementation/test diff (including untracked `tests/test_223_delta_refinement_preflight.py`, excluding this evidence artifact): 27,732 bytes, SHA-256 `0294a9978d34f3086b105153141319155ccbf3164615a2908d81fbeb2623458e`
- `git diff --check`: clean
- Final `git status`: six production files, one owned test file, and this bounded evidence artifact; no other untracked files
- Scratch inspection: no scratch helper was added or modified. The tracked `/.cache/us1_evidence.py` is pre-existing base history and is outside this candidate's diff.

## Chain exercised

`derive_delta` populated `satisfied_stories` for the fingerprint-unchanged landed US1 (`abc1234`), with only US2 runnable. `json.dumps(asdict(graph))` preserved the account. Both `factory/workgraph/cli.load_workgraph` and `factory/cli/nouns/build.load_workgraph` preserved it. The real Temporal `DataConverter` payload converter round-tripped the typed `WorkGraph` with `{"US1": "abc1234"}` intact. The complete US1+US2 record then passed both direct and roadmap preflight without adding US1 to the runnable-node list.

The production `RoadmapWorkflow`, with all unrelated transport seams deterministic, started exactly one child for the valid remainder. A four-spec corpus with the unexplained remainder, malformed revision, and runnable/satisfied overlap started zero children. Shipped `build.start_command`/`run_cli` started the valid remainder once and returned non-zero with zero starts for each invalid shape. The matrix also compared `build._run_preflight` and `roadmap_activities.preflight_spec` for complete, missing-runnable US2, missing-satisfied US1, and invented US3 records; both returned the same `record.stories: keys must be exactly the declared stories` finding and start counts were `[1, 0, 0, 0]`.

Existing full graphs load and validate with an empty account. A remainder stripped to an empty account still reports the stable `extra US1` coverage finding rather than guessing that omitted work landed.

## Focused controls

```bash
uv run pytest -q tests/test_223_delta_refinement_preflight.py tests/test_delta.py tests/test_198_us2_refinement_record.py tests/test_195_us4_builder_boundary.py tests/test_workgraph_models.py
```

- Exit: 0
- Output tail: `113 passed in 2.16s`

```bash
uv run pytest -q tests/test_workgraph_sweep.py tests/test_roadmap_prompt_assembly.py tests/test_ergane_build_ship.py tests/test_landing_dials_reach_the_epic.py tests/test_declared_control_plane.py
```

- Exit: 0
- Output tail: `183 passed, 1 warning in 11.52s`

## Declared gate

```bash
uv run pytest -q
```

- Exit: 0
- Output tail: `7474 passed, 58 skipped, 22 warnings in 681.92s (0:11:21)`
- Full gate rerun after all implementation and test changes.

## Artifact hashes

| Path | SHA-256 |
| --- | --- |
| `factory/cli/nouns/build.py` | `496213b6ae1a17f6bf74d226bb4af80ac5ecbc8eab1988e41dfd697b574c6a91` |
| `factory/spec/refinement.py` | `f33c2915294269557b2f7b1c428c14dfe2326720a83f3406b26d07aa8dc142f3` |
| `factory/workgraph/cli.py` | `0564881267c2bddc7fc9a0e51ff68a18f14fbf8d05ed6cee87c596d4815e72ef` |
| `factory/workgraph/delta.py` | `dd7354663e3458f9f51e949857a98393f24605b2d6da98f06b986ef8420c5998` |
| `factory/workgraph/models.py` | `c35f890fa546a8e5c95a70071947b4f0763623b317913b164cef3f3d64bfe769` |
| `factory/workgraph/preflight.py` | `5ab6a9e73d5fa54e279e11d19d41021154af6a033623215f8c8e84756761689b` |
| `tests/test_223_delta_refinement_preflight.py` | `5d2384a59a7c577c633e0507d8cfbc670016ed4d4990b5621d94c6afc291e48c` |

Raw gate output was not committed; the bounded tails above are the evidence.
