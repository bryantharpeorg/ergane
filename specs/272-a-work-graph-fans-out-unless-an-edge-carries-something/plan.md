# Plan: A work graph fans out unless an edge carries something

## Reviewed source

Reviewed at `f83c43900bcfdf6f92bdfde1927c6215617921af` on `ergane-buildout`
(#931), plus this spec's own pull request, which adds D-086. The draft was
first reviewed at `d04c2239` (#923). Spec 142's four stories then landed
(#926 to #929, #931), with #930, and moved anchors in
`factory/workgraph/workflow.py`, `factory/verify/factory_yaml.py` and
`factory/verify/models.py`. The validator re-resolved every anchor at
`f83c4390`. US5, US2's fan-out and contract hint, US3's spec-level mode and
the authoring sentences were added on 2026-11-24 (spec § Scope). Recheck every
anchor by its symbol at your assignment base (Principle X). The line numbers
are hints.

**Derivation and the graph (US1, US3)**

- `_OPTIONAL_KEYS` (`factory/workgraph/derive.py:82`): the grammar's optional keys
- `factory/workgraph/derive.py:142` — `derive_workgraph` (its contention branch at `factory/workgraph/derive.py:182`)
- `factory/workgraph/derive.py:187` — `_with_contention_edges`
- `factory/workgraph/derive.py:221` — `_node`
- `factory/workgraph/derive.py:287` — `_declarations`
- `factory/workgraph/derive.py:424` — `_declaration` (shape rules, one declaration)
- `factory/workgraph/derive.py:535` — `_cross_validate` (staged cross-rules, the cycle check last)
- `factory/workgraph/derive.py:604` — `_check_edges`, and `factory/workgraph/derive.py:659` — `_check_waiver`
- `factory/workgraph/models.py:179` — `WorkGraphDeclaration`
- `factory/workgraph/models.py:204` — `WorkNode`
- `factory/workgraph/models.py:230` — `InferredEdge`, and `factory/workgraph/models.py:255` — `WorkGraph`
- `factory/workgraph/contention.py:89` — `named_files`, `factory/workgraph/contention.py:121` — `slice_files`
- `factory/workgraph/contention.py:144` — `infer_contention_edges`, and `factory/workgraph/contention.py:240` — `apply_contention_edges`
- `factory/workgraph/prompt.py:817` — `task_slice_bounds`
- `factory/workgraph/delta.py:74` — `derive_delta`
- `factory/activities/roadmap_activities.py:396` — `_derive_from_git` (the roadmap's derivation, on the worker)
- `factory/workgraph/cli.py:352` — `derive_command`, and `factory/workgraph/cli.py:482` — `_print_inferred_edges`
- `factory/workgraph/cli.py:768` — `load_workgraph`, and `factory/cli/nouns/build.py:287` — `load_workgraph` (both build nodes with `WorkNode(**node)`)
- `factory/doctor/scaffold.py:153` — `_build_spec_md_from_slots`, and `factory/doctor/scaffold.py:321` — `_build_spec_md` (each writes `  depends_on: []`)
- `factory/spec/refinement.py:505` — `_check_disposition` (a `merge_order` entry accepts a declared or an inferred merge edge)

**Validation and status (US2, US3)**

- `factory/spec/composition.py:65` — `validate_spec` (derivation at `factory/spec/composition.py:112`, layer 7 at `factory/spec/composition.py:192`)
- `factory/spec/report.py:43` — `SpecValidation`
- `factory/cli/nouns/spec.py:440` — `_render_validation` (the JSON document and the human lines)
- `factory/cli/nouns/build.py:530` — `render_status`, and `factory/cli/nouns/build.py:586` — `_queue_token`

**The manifest (US3)**

- `_V2_TOP_LEVEL_KEYS` (`factory/verify/factory_yaml.py:155`)
- `factory/verify/factory_yaml.py:238` — `parse_factory_config`
- `factory/verify/factory_yaml.py:727` — `_read_landing_branch` (the reader shape to copy)
- `factory/verify/models.py:411` — `FactoryConfig`
- `factory/workgraph/worktree.py:1523` — `resolve_landing_base` (the manifest read and its fallback, the pattern US3 copies)

**The landing and the rerun (US4)**

- `factory/workgraph/workflow.py:761` — `NodeStatus`, and `factory/workgraph/workflow.py:1177` — `epic_status`
- `factory/workgraph/workflow.py:2515` — `_run_node`: the criteria snapshot at `factory/workgraph/workflow.py:2534`, `prepare_worktree` at `factory/workgraph/workflow.py:2544`, and the ladder reads at `factory/workgraph/workflow.py:3080` (`next_action`), `factory/workgraph/workflow.py:3102` (`grant_produces_work`), `factory/workgraph/workflow.py:3116` (`pre_agent_bound_spent`), `factory/workgraph/workflow.py:3132` (`exhausted_bound`) and `factory/workgraph/workflow.py:3172` (`next_action`)
- `factory/workgraph/workflow.py:4888` — `_land` (it builds a fresh `Landing` at `factory/workgraph/workflow.py:4932`)
- `factory/workgraph/workflow.py:5428` — `_run_recovery` (the free path's test at `factory/workgraph/workflow.py:5486`, the sync at `factory/workgraph/workflow.py:5513`, the conflicted free sync falling to a charged cycle at `factory/workgraph/workflow.py:5527`, the free requeue at `factory/workgraph/workflow.py:5563`)
- `factory/workgraph/workflow.py:6023` — `_reenqueue`
- `factory/workgraph/workflow.py:6176` — `_escalate_landing`, and `factory/workgraph/workflow.py:6239` — `_apply_landing_resolution`
- `factory/workgraph/models.py:366` — `NodeRecord`
- `factory/mergequeue/models.py:157` — `Landing` (`free_rebases` at `factory/mergequeue/models.py:200`)
- `factory/mergequeue/models.py:445` — `LandingConfig` (`max_free_rebases = 3`)
- `factory/activities/agent_activities.py:1142` — `archive_and_clear_remote_branch`, with `ArchiveAndClearRemoteBranchInput` (`factory/activities/agent_activities.py:1133`)
- `factory/workgraph/worktree.py:1786` — `archive_and_clear_remote_branch`, `factory/workgraph/worktree.py:1902` — `_archive_node`, `factory/workgraph/worktree.py:1954` — `_clear_remote_branch`, `factory/workgraph/worktree.py:2053` — `_archive_holding`
- `factory/workgraph/worktree.py:443` — `ensure`

**The spec's frontmatter (US3)**

- `_KNOWN_KEYS` (`factory/roadmap/models.py:122`): the frontmatter grammar's closed key set
- `factory/roadmap/models.py:158` — `_cacheable_frontmatter`, `factory/roadmap/models.py:331` — `_split_frontmatter`, `factory/roadmap/models.py:351` — `_parse_frontmatter`
- `factory/roadmap/models.py:419` — `_shape_entry` (each key's refusal), and `factory/roadmap/models.py:534` — `read_roadmap` (one finding refuses the whole corpus)

**The contract hint (US2)**

- `_UNIVERSAL_DOCUMENTS` (`factory/workgraph/contention.py:71`): the spec's three documents, which are never contention
- `factory/workgraph/contention.py:121` — `slice_files`

**The frozen contract (US5)**

- `factory/verify/diffcheck.py:180` — `check_output`, and `factory/verify/diffcheck.py:370` — `dispatched_spec_violations` (137's refusal by path, the shape US5 copies)
- `factory/verify/models.py:564` — `HygieneViolation`
- `factory/activities/verify_activities.py:429` — `CheckOutputInput` (its `dispatched_spec_dir` field), and `factory/activities/verify_activities.py:472` — `check_output`, which calls `diffcheck.check_output` itself and again through `_complete_output_check` (`factory/activities/verify_activities.py:508`)
- `factory/workgraph/workflow.py:3800` — the one `CheckOutputInput` the workflow builds, beside `dispatched_spec_directory`
- `factory/workgraph/prompt.py:565` — `build_attempt_prompt`, called at `factory/workgraph/workflow.py:2719`, `factory/workgraph/workflow.py:5826` and `factory/workgraph/preflight.py:213`
- `_HYGIENE_REFUSED` (`factory/workgraph/prompt.py:463`), and `factory/workgraph/prompt.py:1062` — `_hygiene_listing` (how a retry is shown a hygiene refusal)
- `factory/verify/question.py` — the `## OPERATOR QUESTION` marker, which the base prompt already teaches

**Tests to build on**

- `tests/test_colliding_slices_are_ordered.py` — 069-US2's contention tests, including the CLI derive in `test_the_reason_survives_into_the_compiled_artifact` (`tests/test_colliding_slices_are_ordered.py:269`)
- `tests/test_moved_base_is_not_charged.py` — 069-US1's scripted-world tests: `spend` (`tests/test_moved_base_is_not_charged.py:127`), `moved_base_conflict` (`tests/test_moved_base_is_not_charged.py:163`)
- `tests/test_258_us1_ejection_is_noticed.py` — the both-sides replay pattern
- `tests/test_interpreter.py:890` — `ScriptedWorld` (`script_landing` at `tests/test_interpreter.py:1245`, `script_sync` at `tests/test_interpreter.py:1261`)
- `tests/test_temporal_payload_shape.py:74` — `decode_as`, and `tests/test_temporal_payload_shape.py:79` — `payload_missing`
- `tests/test_133_us9_verb_renders_the_composition.py:148` — the pinned `--json` key order
- `tests/test_133_us1_typed_report_and_golden_captures.py:281` — `test_the_trio_matches_its_three_golden_artifacts` (goldens under `tests/golden/spec_validate/`)
- `ENFORCEMENT_WORDS` (`tests/test_final_sweep.py:470`)

## US1 design

**The grammar.** Add `"consumes"` and `"kind"` to `_OPTIONAL_KEYS`. On
`WorkGraphDeclaration`, add `consumes: dict[str, list[str]] | None = None` and
`kind: str | None = None`. `None` means the key was absent, which is how
derivation tells a legacy spec from one that opted in. On `WorkNode`, add at
the end `consumes: dict[str, list[str]] = field(default_factory=dict)` and
`kind: str | None = None`. Both go after `timeout_override_s`, so no
positional construction moves.

**Shape rules, in `_declaration`** (rule `consumes`, or `kind`):

- `consumes` is a mapping. Each key is a string. Each value is a non-empty
  list of consumed artifacts. Split each artifact at its first `::`. The path
  part must satisfy `named_files(path) == frozenset({path})`, so it is exactly
  one file in the spelling `consumes_unwritten` will later compare. That
  refuses `Dockerfile`, `./x.py`, `docs/` and `/abs/x.py`. It accepts
  `../x.py` and `factory/../x.py`, so also refuse a path where `".."` is in
  `PurePosixPath(path).parts`, and test both spellings. The symbol part,
  when present, must match `[A-Za-z_][A-Za-z0-9_.]*`. Never write a second
  path pattern (trap 6).
- `kind`, when present, is the string `contract`. Anything else is refused
  with rule `kind`, naming the one value.

**Cross rules, in `_cross_validate`.** Run them after the FR-009
both-kinds-overlap check and its `raise_if_any()`, and before the cycle
check. A dangling edge or an unknown story is then reported once, by the
rule that already owns it. The spec is opted in when any declaration's
`consumes` or `kind` is not `None`. When it is not opted in, none of these
rules runs. When it is:

1. A declaration whose `consumes` is `None` is refused with rule `consumes`:
   "<story> declares no consumes, and this spec names what its edges carry on
   other stories; declare `consumes: {}` if it consumes nothing".
2. Each id in `depends_on` is refused with rule `pass_edge`: "<story> waits on
   <id> with a pass-edge, which puts none of <id>'s code in <story>'s base;
   wait on its merge (`depends_on_merged`) and name what <story> consumes
   from it, or remove the edge so the two run in parallel". One rejection
   per story, listing every pass-edge.
3. Each id in `depends_on_merged` with no `consumes` entry is refused with
   rule `edge_unnamed`: "<story> waits on the merge of <id> and names nothing
   it consumes from it; name the artifact in `consumes`, or remove the edge
   so the two run in parallel". One rejection per story.
4. Each `consumes` key that is not one of the declaration's
   `depends_on_merged` ids is refused with rule `consumes`.
5. For each declaration with `kind: contract`: when no other declaration's
   `consumes` names it, refuse with rule `contract` ("a contract story exists
   to be built against, and nothing consumes <story>"). When an artifact
   consumed from it has no `::` symbol, refuse with rule `contract`, on the
   consuming story ("<consumer> consumes the file <path> from contract
   <story>; a contract lands named interfaces, so name the symbol").

**The slice rule, `consumes_unwritten`.** After the graph is built and before
contention runs, `derive_workgraph` checks consumed artifacts when
`tasks_text` is supplied. For each node, and each `(parent, artifact)` in its
`consumes`, take the parent's slice with `task_slice_bounds(parent_node,
tasks_text)`:

- If the artifact's path is not in `named_files` of that slice, refuse.
- If it names a symbol that does not occur in the slice's text, refuse.

Each refusal names the consumer, the parent, the path and the symbol. A
parent whose slice does not assemble is skipped, never reported: the
prompt-assembly layer already refuses it, the same reasoning `slice_files`
states. Collect every refusal and raise one `DerivationError`, the way
`_with_contention_edges` does. With `tasks_text` `None`, the check does not
run.

**Compile.** `_node` passes
`consumes={key.lower(): list(items) for key, items in (declaration.consumes or {}).items()}`
and `kind=declaration.kind`. The keys are lowercased so they match the
edges.

**Scaffolds.** In `_build_spec_md_from_slots` and `_build_spec_md`, add
`lines.append("  consumes: {}")` right after `lines.append("  depends_on: []")`.
In both, after the `## Work Graph` heading and its blank line, and before the
fence, write the authoring sentence and one blank line:
"Leave stories parallel unless one consumes what another lands, and name it in
`consumes`. A file two stories share is no reason to order them (D-086)."
Hold it in one module constant both builders use, so the two cannot drift.
`_work_graph_block` reads the one fenced block in the section, and prose
before it is ignored, as prose after it already is in this spec.

**Documents.** In `docs/architecture.md` § 3.1, after the paragraph on the
fenced YAML block, add one paragraph:
- a spec opts in by declaring `consumes` on any story, and then declares it
  on every story;
- an edge must then be a merge-edge that names what the dependent consumes;
- a pass-edge is refused, because it puts no code in the dependent's base;
- `kind: contract` marks a story whose stubs others build against;
- a contract story's files are frozen for every story that waits on its
  merge, and a change to one is asked under `## OPERATOR QUESTION` (US5
  enforces it);
- this was decided in D-086.

In `CONTEXT.md`, after **Merge-edge**, add three entries in the shape of
their neighbours: a definition and an `_Avoid_:` line, with no decision
number, since no entry there carries one.
- **Consumed artifact**: the file, or file and symbol, a dependent builds on,
  named in `consumes` on its merge-edge. _Avoid_: dependency, artifact on its
  own, which already names `workgraph.json` and the `artifacts:` key.
- **Contract story**: a story that lands interfaces, types and stubs for its
  consumers, and is consumed only by symbol. Its files are frozen for every
  story that builds on it. _Avoid_: skeleton, scaffold, which names
  `ergane spec new`'s output.
- **Rerun**: a node's ladder started again from its first rung, on a fresh
  worktree cut from the landing head, after a collision 069's free rebase
  could not settle. It is not an attempt, a retry or a recovery cycle.
  _Avoid_: restart, redo, run.

Leave every existing entry unchanged.

**Tests** in `tests/test_272_us1_edges_name_what_they_carry.py`. Drive the
real `derive_workgraph`. Use spec texts the module builds itself, with the
`work_graph` and `tasks` helper shape from
`tests/test_colliding_slices_are_ordered.py`. Import those helpers rather
than editing that module.
- **S1:** take every `specs/*/spec.md` in this repository whose
  `## Work Graph` block carries neither `consumes` nor `kind` on any
  declaration. Read the block with `derive.py`'s own `_work_graph_block`
  (`factory/workgraph/derive.py:306`), and skip a spec it refuses. Write no
  second block parser. Derive each, with its `tasks.md` when one exists. Collect
  the rejection rules, and assert that none of them is `consumes`,
  `pass_edge`, `edge_unnamed`, `consumes_unwritten`, `contract` or `kind`.
  For each spec that derives, assert that every node's `consumes` is `{}` and
  its `kind` is `None`. Assert that at least 200 specs were swept, so an empty
  glob cannot pass. A spec that opts in is outside this sweep by
  construction. It is S2 to S8's subject, so the first spec to use the
  grammar cannot turn this test red (trap 27).
- **S2–S8:** one test per scenario, asserting `(rule, story)` pairs exactly,
  and for S3 and S4 asserting the message names both ways out.
- **S9:** write a `workgraph.json` without the two keys, as one compiled
  before this spec would be, and load it through both `load_workgraph`s.
- **S10:** call both scaffold builders, assert the `consumes: {}` lines and
  the authoring sentence on the line after the heading's blank line, and
  derive each result.
- **S11:** read both documents, and assert the three terms, `D-086` in § 3.1,
  and that § 3.1 says a contract story's files are frozen.

**Evidence** in `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us1-evidence.md`:
the new tests failing on your unchanged base, then the passing development
run below, pasted.

**Writes**:
- `factory/workgraph/derive.py`
- `factory/workgraph/models.py`
- `factory/doctor/scaffold.py`
- `docs/architecture.md`
- `CONTEXT.md`
- `tests/test_272_us1_edges_name_what_they_carry.py`
- `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_272_us1_edges_name_what_they_carry.py tests/test_derive.py tests/test_colliding_slices_are_ordered.py tests/test_delta.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_slice_coverage.py tests/test_133_us4_corpus_parity.py tests/test_final_sweep.py`

Expect 30 to 45 KB. If it passes 70 KB, stop and ask rather than trimming.

## US2 design

**A new module, `factory/workgraph/shape.py`.** It is pure and imports only
`dataclasses`, `pathlib`, `typing`, `factory.workgraph.models` and, for the
contract hint, `slice_files` and `_UNIVERSAL_DOCUMENTS` from
`factory.workgraph.contention`.

```python
@dataclass(frozen=True)
class ContractHint:
    file: str
    stories: tuple[str, ...]
    longest_chain: int
    with_contract: int

@dataclass(frozen=True)
class GraphShape:
    stories: int
    width: int
    longest_chain: tuple[str, ...]
    fan_out: float = 0.0
    contract_hints: tuple[ContractHint, ...] = ()
```

- `graph_shape(graph: WorkGraph, *, tasks_text: str | None = None) -> GraphShape`
  names the chain by `story_key`, and computes the hints only when
  `tasks_text` is given.
- `shape_of_nodes(order: Sequence[str], parents: Mapping[str, Sequence[str]]) -> GraphShape`
  is the same computation over plain ids, without hints. `graph_shape` calls
  it, then maps the ids to story keys. `build status` calls it directly.
- `shape_sentence(shape: GraphShape) -> str` returns
  `"N stories, width W, longest chain L (A → B → C), fan-out F"`, with `F`
  printed to at most two places (`2.5`, `1.0`). With a chain of one, it drops
  the arrow and names the one story. For an empty graph it returns
  `"0 stories"`.
- `hint_sentence(hint: ContractHint) -> str` returns
  `"US1, US2, US3, US4 all name factory/x.py and wait on each other in a chain of 4; one contract story for it would make the longest chain 2"`.

The computation, over `parents[v] = depends_on + depends_on_merged`, which
already holds the inferred edges:
1. **Order and reachability.** Take a topological order from the standard
   library's `graphlib.TopologicalSorter`. Its `CycleError` becomes a
   `ValueError` naming the cycle, because a compiled graph is acyclic by
   construction. Build each node's ancestor set over that order. No new
   dependency (constitution III); networkx is not approved.
2. **Width**, by Dilworth's theorem. The largest antichain of the reachability
   order equals the minimum number of chains that cover it, which is
   `n - M`. `M` is a maximum matching in the bipartite graph with an edge
   `u → v` whenever `v` transitively waits on `u`. Use Kuhn's augmenting
   paths, visiting nodes in declaration order. n is bounded by the 256-story
   bound, so this is small. Do not use the widest level of any layering:
   S2's graph exists to fail that shortcut (trap 9).
3. **Longest chain.** `length[v]` is the most nodes on a path that starts at
   `v` and moves to dependents. Compute it over a topological order. Start at
   the earliest-declared node of maximal `length`. At each step, move to the
   earliest-declared dependent `w` with `length[w] == length[current] - 1`.
   This yields the longest chain that comes first in declaration order (S3).
4. **Fan-out** is `round(stories / len(longest_chain), 2)`, and `0.0` for an
   empty graph (S9). It is a reading for later limits, never a limit here.

**The contract hint** (S10, S11), only with `tasks_text`:
1. Read `slice_files(graph, tasks_text=tasks_text)`. Drop any path whose
   last segment is in `_UNIVERSAL_DOCUMENTS`, so the spec's own documents
   never count. Write no second scanner (trap 6).
2. Group the node ids that name each remaining file, in declaration order.
   Skip a file named by fewer than three.
3. For each file, build a second parent map. Among the file's stories,
   remove every edge that is declared. Keep every edge that
   `graph.inferred_edges` lists (an `InferredEdge`'s `node_id` waits on its
   `depends_on_merged`), because a contract does not stop two stories writing
   one file. Add one new id that every one of the file's stories waits on,
   placed first in the order.
4. Compute that map's longest chain with `shape_of_nodes`. When it is two or
   more stories shorter than the graph's own, emit a `ContractHint` with the
   file, the stories by `story_key`, and both lengths. Emit hints in path
   order.

The new id must not collide with a node id. Use one that is not a valid
story key, such as `"<contract>"`. This is the second prompt's auto trigger
("three or more stories share a component, and parallel cuts the chain by
more than one story"), stated as advice.

**Validation.** On `SpecValidation`, add `shape: "GraphShape | None" = None`.
In `validate_spec`, set it from `graph_shape(graph, tasks_text=...)` when the
graph compiled, passing the `tasks.md` text it already read, or `None` when
there is none. In `_render_validation`, add `document["shape"] = {"stories":
..., "width": ..., "longest_chain": [...], "fan_out": ..., "contract_hints":
[{"file": ..., "stories": [...], "longest_chain": ..., "with_contract":
...}]}` after `information` and before `judge_evidence`, only when
`report.shape` is not `None`. `contract_hints` is `[]` when there are none.
In human output, print `f"{spec_path}: shape — {shape_sentence(report.shape)}"`
on stdout, then `f"{spec_path}: contract hint — {hint_sentence(hint)}"` for
each hint. They go after the verdict line, or where the verdict line would be
when a refusal suppressed it, and before the evidence report's lines. In
`shape_sentence`, write `1 story` for one story and `N stories` otherwise.

**Derive.** In `derive_command`, outside `--json`, print
`f"ergane spec derive — shape: {shape_sentence(graph_shape(graph))}"` on
stderr, right after `_print_inferred_edges`.

**Status.** In `render_status`, after the epic's first line, compute the
shape from `document["nodes"]` when every node carries both `depends_on`
and `depends_on_merged`. Those two keys reach the query document only once
US4 adds them to `NodeStatus` (FR-018). This story renders them from
hand-built documents. US4 waits on this story's merge, and proves the line
end to end over a real `NodeStatus`. The order
is the document's node order, the query order. Append
`f"shape  {shape_sentence(...)}"`. The floor `ergane status` renders each
epic through this same function (`factory/cli/status.py:919`), so the line
appears there too. Its tests find their lines by node prefix or by `in`,
so an extra line leaves them passing. Run them. Add `_rerun_token(node)`,
returning `f"  rerun {n}"` when `node.get("reruns", 0) >= 1` and `""`
otherwise, and put it after `_queue_token(node)` in the node line. The
`reruns` key is US4's, and this story reads it with that default (FR-018).

**Goldens and pins.** The validate goldens change by exactly the shape:
- `tests/golden/spec_validate/clean/stdout.txt`
- `tests/golden/spec_validate/clean/json.txt`
- `tests/golden/spec_validate/defective/stdout.txt` and `json.txt`. That
  trio's graph compiles; only its other layers refuse.

Each trio has one story, so each golden gains the line
`shape — 1 story, width 1, longest chain 1 (US1), fan-out 1.0` and a `shape`
key whose `contract_hints` is `[]`. Edit them by hand. The diff must show only
the shape line and the `shape` key. Never re-run a capture script to regenerate them (trap 7).
`tests/test_133_us9_verb_renders_the_composition.py` pins the `--json` key
list twice: over both trios, at
`tests/test_133_us9_verb_renders_the_composition.py:118`, and with the
evidence layer disabled, at
`tests/test_133_us9_verb_renders_the_composition.py:148`. Add `"shape"`
after `"information"` in both, and change nothing else in that module. Run every test that
calls `render_status` (trap 8). Where a document carries both edge keys, an
exact-output assertion gains the shape line. Change only those, and list
each in the evidence.

**Tests** in `tests/test_272_us2_width_is_stated.py`:
- **S1–S3:** `graph_shape` over built `WorkGraph`s. S2's graph is the chain
  `A → B → C → D`, plus `X` waiting on `A`, and `D` also waiting on `Y`.
  - Layered by depth it is `{A, Y}`, `{B, X}`, `{C}`, `{D}`.
  - Layered by height it is `{D, X}`, `{C, Y}`, `{B}`, `{A}`.

  Both widest levels are 2, and the width is 3, from `{B, X, Y}`. Assert 3.
  Then draw every acyclic graph shape from a seeded generator, 300 graphs of
  2 to 7 stories, and compare `width` with a brute-force search over every
  subset. Assert every one agrees.
- **S4–S6:** drive `validate_spec` and `_render_validation`, and
  `derive_command` through `main`, with `capsys`, over trios the test
  writes. `spec derive` calls `graph_shape(graph)` without `tasks_text`, so
  its stderr line carries the fan-out and never a hint.
- **S7–S8:** call `render_status` with hand-built documents.
- **S9:** `fan_out` over the three graphs S1 builds.
- **S10–S11:** build each graph with the `work_graph` and `tasks` helpers
  from `tests/test_colliding_slices_are_ordered.py`, imported rather than
  edited. For S11's inferred-edge case, derive the four stories through
  `derive_workgraph` with `tasks_text`, so 069 orders them, and assert there
  is no hint. Then validate S10's trio and assert the hint line on stdout and
  the `contract_hints` entry in `--json`.

**Evidence** in `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us2-evidence.md`:
the new tests failing first, then the passing run, then the shape line of
`spec validate` over this spec's own directory, as pytest output from
`validate_spec` (trap 2).

**Writes**:
- `factory/workgraph/shape.py`
- `factory/spec/report.py`
- `factory/spec/composition.py`
- `factory/cli/nouns/spec.py`
- `factory/workgraph/cli.py`
- `factory/cli/nouns/build.py`
- `tests/golden/spec_validate/clean/stdout.txt`
- `tests/golden/spec_validate/clean/json.txt`
- `tests/golden/spec_validate/defective/stdout.txt`
- `tests/golden/spec_validate/defective/json.txt`
- `tests/test_133_us9_verb_renders_the_composition.py`
- `tests/test_272_us2_width_is_stated.py`
- `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_272_us2_width_is_stated.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us9_verb_renders_the_composition.py tests/test_prompt_assembly.py tests/test_slice_coverage.py tests/test_ergane_spec.py tests/test_status_shows_the_dials_in_force.py tests/test_258_us2_status_names_the_queue_state.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py tests/test_attempt_reports_persona_and_model.py tests/test_final_sweep.py`

Expect 30 to 48 KB with the fan-out and the hint. If it passes 64 KB, stop
and ask.

## US3 design

**The manifest.** Add `"slice_contention"` to `_V2_TOP_LEVEL_KEYS`. Add
`_read_slice_contention(document, source) -> str`, shaped like
`_read_landing_branch`:
- absent → `"advise"`;
- `"order"` or `"advise"` → that value;
- anything else → `FactoryConfigError("slice_contention", ...)`. The message
  names the value it got and both allowed values, for example "declares
  `slice_contention: 'sometimes'`; when declared it must be `order` or
  `advise`".

Add `slice_contention: str = "advise"` at the end of `FactoryConfig` and pass
it from `parse_factory_config`. `factory/cli/init.py`'s `_KNOWN_KEYS` is the
same tuple object, so `ergane init` carries the key without a prompt.
`tests/test_120_rewrite_carries_forward.py` pins that tuple's order, so its
carried-key list gains the key (below).

**The spec's frontmatter** (S11 to S13, FR-021). In
`factory/roadmap/models.py`, append `"slice_contention"` to `_KNOWN_KEYS`,
which makes the closed grammar four names. In `_shape_entry`, after the
`fixes` check, refuse a declared value other than `order` or `advise` with
rule `unknown_key`: "'slice_contention' must be 'order' or 'advise', got
<value>". In `_cacheable_frontmatter`, return `None` for any other value, so
a bad value is never cached as good. `SpecEntry` gains no field, because
nothing on the roadmap schedules from the mode. The derivation callers read
it from the spec text below.

**Reading the mode.** In `factory/workgraph/contention.py`, add
`ContentionMode` (frozen: `mode: str | None`, `detail: str`) and
`declared_contention(repo: Path | str, *, spec_text: str | None = None, spec_name: str = "spec.md") -> ContentionMode`.
The spec's frontmatter is read first, with `_split_frontmatter` from
`factory.roadmap.models` and `yaml.safe_load`, the import
`factory/spec/anchors.py` already makes:
- When the frontmatter declares `slice_contention` as `order` or `advise`,
  `mode` is that value and `detail` is "declared in <spec_name>'s
  frontmatter". The manifest is not read (S12).
- When the frontmatter does not load as a mapping, or declares any other
  value, `mode` is `None` and `detail` names the spec's frontmatter and what
  it holds. That refuses where an overlap exists, as below.

Otherwise it reads the manifest the way `resolve_landing_base` does:
`resolve_manifest_path`, then `load_factory_config`, catching
`(FactoryConfigError, OSError)`. Unlike that function, it does not fall back
(trap 12).
- When the manifest declares the key, `mode` is its value and `detail` is
  "declared in <name>".
- When it is silent, `mode` is `advise` and `detail` is "not declared in
  <spec_name>'s frontmatter or in <name>; advice is the default".
- When it cannot be read, `mode` is `None` and `detail` is "the manifest at
  <path> could not be read (<error>)".

The one module-level import of `factory.verify.factory_yaml` is the import
`factory/workgraph/worktree.py` already makes. Prove the import order in a
fresh interpreter (trap 11).

**Derivation.** Give `derive_workgraph` the keyword `slice_contention: str =
"order"`, and raise `ValueError` for any other value. With `tasks_text`
supplied:
- under `"order"`, nothing changes: `_with_contention_edges` runs as today;
- under `"advise"`, the graph is returned after US1's slice rule and before
  contention, so it has no inferred edge and no contention refusal.

Add the public `contention_advice(spec_text, graph, tasks_text) ->
tuple[list[InferredEdge], list[ContentionRefusal]]`. It builds the `waived`
map from `_declarations(spec_text)` exactly as `_with_contention_edges` does,
and returns `infer_contention_edges(graph, tasks_text=..., waived=...)`.
Validation and `spec derive` report from it. `derive_delta` gains the same
keyword with the same default, and passes it through.

**The callers.** Each reads
`declared_contention(target_repo, spec_text=spec_text)` once, with the spec
text it is about to derive, and passes `.mode`:
- `derive_command`, both the `--delta` and the fresh path;
- `validate_spec`, before its derivation;
- `_derive_from_git`, from `request.target_repo`, the clone it already reads
  landed facts from.

When `.mode` is `None`, the caller derives under `advise`, passing
`.mode or "advise"`, because `derive_workgraph` refuses any other value. It
then asks `contention_advice`. When that finds nothing, the mode decided nothing and
nothing is said. When it finds an overlap, the caller refuses, naming
`.detail` and each pair: "<A> and <B> both name <files>; whether to order
them is `slice_contention` in the spec's frontmatter or the target's
manifest, and <detail>".
- `derive_command` raises it as the `_OperatorError` its other refusals use.
- `validate_spec` appends it as a `slice_contention` finding at refusal
  severity, one per pair. Under `None`, these refusals replace layer 7's
  advisories: a pair is never reported twice. So 069's
  `test_validate_reports_stories_declared_disjoint_whose_slices_overlap`,
  whose target has no manifest and which unpacks exactly one
  `slice_contention` finding naming both stories and the file, passes
  unedited. `checked` still lists `slice_contention`, which that test also
  asserts.
- `_derive_from_git` raises a `DerivationError` holding one `Rejection` with
  rule `slice_contention` per pair, so the roadmap reports it as a spec that
  does not compile, by the route it already has.

The two promotion scaffolds and `spec new` keep calling `derive_workgraph`
without the keyword. Each compiles a graph with no edges, so the mode cannot
change it.

**What advice says.** Under `advise`, `validate_spec`'s layer 7 calls
`contention_advice`. It appends one `slice_contention` advisory per edge and
per refusal it returns, and still appends `"slice_contention"` to `checked`.
For an edge:

> <A> and <B> both name <files> in their task slices and are not ordered:
> slice contention is advice here (<detail>). They run in parallel. If they
> collide, the second to land is rebased, or rerun on the new head. Declare
> `depends_on_merged` to order them, or `concurrent_with` to silence this.

**The refinement skill.** Under advice there are no inferred edges, so a
`merge_order` disposition needs a declared merge-edge. The refine-spec skill
teaches the opposite today, and its packaged fixture depends on an inferred
edge.
- In `.agents/skills/refine-spec/SKILL.md` § "Derive ownership from the
  actual task text", replace "Inspect the actual derived graph, including
  inferred edges. For a shared write, use the existing merge edge or declare
  the matching ownership" with: "Inspect the actual derived graph. Inferred
  edges exist only where the target declares `slice_contention: order`.
  Under the default, advice, order a shared write with a declared
  `depends_on_merged`, or declare the matching ownership". Follow it with:
  "Do not add an edge for caution. Two stories that only share a file stay
  parallel; order them only when one consumes what the other lands."
- In `.agents/skills/refine-spec/references/review-record.md`, after "A
  `merge_order` entry must match an actual edge.", add: "Under advice, the
  default, that edge is a declared `depends_on_merged`."
- In `.agents/skills/refine-spec/fixtures/shared-decision-write/spec.md`, give
  `US2` `depends_on_merged: [US1]`. Its record's `merge_order` entry then
  matches a declared edge. In that fixture's `plan.md`, change the entry's
  reason from "the derived edge lands US1 before US2" to "the declared
  merge-edge lands US1 before US2".
- Replace `test_packaged_shared_decision_write_uses_derived_merge_order` in
  `tests/test_198_us3_refinement_delivery.py` with
  `test_packaged_shared_decision_write_uses_a_declared_merge_order`. It
  asserts that the derived graph's `us2` waits on the merge of `us1`, that
  `graph.inferred_edges` is empty, and that `validate_spec` has no
  refusals. `_target` writes a v1 manifest with no `runtime`, which
  `parse_factory_config` refuses, so on that target the test would run the
  unreadable path. After `_target`, overwrite the target's `ergane.yaml`
  with `version: 2`, `runtime: bwrap` and the same `test` gate, and commit
  it, so the test runs the advice default it names. Probed at the reviewed
  revision with the edge added: no inferred edge, and no refusal from any
  layer. Keep `_target` and every other test in that module unchanged,
  including the phrases `_skill_text` is checked for.

For a refusal, use the refusal's own problem text, prefixed with "not
ordered, because slice contention is advice here (<detail>): ". Under
`order`, layer 7 is byte-for-byte today's. In `derive_command`, under
`advise` and outside `--json`, print the same edge sentences on stderr, each
prefixed `ergane spec derive — not ordered: `. Under `order`,
`_print_inferred_edges` runs as today. When `tasks.md` is absent, both say
what they say today.

**Documents.** In `docs/architecture.md` § 3.1's inference paragraph,
replace the first sentence's claim ("are ordered before either dispatches")
with:
- the inference orders the pair only when the target's manifest declares
  `slice_contention: order`;
- by default it advises, the pair runs in parallel, and a collision is
  settled after the fact by 069's free rebase or 272's rerun;
- this was decided in D-086.

Leave the rest of the paragraph unchanged.

**Tests** in `tests/test_272_us3_slice_contention_advises.py`. Write
throwaway target repositories under `tmp_path`, each with a v2 `ergane.yaml`
modelled on `tests/test_factory_yaml.py`'s fixtures. Drive the real
`derive_command` through `main`, `validate_spec` and `derive_delta`.
- **S7** calls `_derive_from_git`'s compilation step through a `DeriveInput`
  over a scratch clone with a landed-facts-free history. If that cannot be
  built without a git fixture this suite lacks, assert instead that
  `_derive_from_git` passes `declared_contention(request.target_repo).mode`
  to `derive_delta`, by patching `derive_delta` in
  `factory.activities.roadmap_activities` with a spy. Say which in the
  evidence.
- **S8** writes a manifest that does not parse. It asserts each of the
  three callers refuses over the overlapping pair, naming the manifest path
  and both stories, and that each derives a spec with no overlap with no
  refusal and no line.
- **S9** calls `derive_workgraph` with no keyword over the overlapping pair,
  and asserts the 069 edge.
- **S10** derives the packaged `shared-decision-write` fixture, and asserts
  its `us2` waits on the merge of `us1`. It validates the fixture against a
  target whose manifest declares no `slice_contention`, and asserts no
  refusal. It reads `SKILL.md` and `references/review-record.md`, and
  asserts each names `slice_contention: order` and a declared
  `depends_on_merged`, and that `SKILL.md` carries the caution sentence.
- **S11** derives and validates one overlapping pair four ways: frontmatter
  `order` over a silent manifest, frontmatter `advise` over a manifest
  declaring `order`, and each again through `derive_delta`. Assert the
  edges, the advisories, and that each line names the spec's frontmatter.
- **S12** gives the spec frontmatter `slice_contention: order`, and the
  target a manifest that does not parse. Assert that none of the three
  callers refuses, and that the 069 edge is compiled.
- **S13** reads a corpus whose one spec declares `slice_contention:
  sometimes` through `read_roadmap`, and asserts one `unknown_key` finding
  naming the key, the value and both allowed values. A second corpus with an
  unknown key asserts the four-name grammar in the refusal.

Five existing tests change (trap 13):
- `test_the_reason_survives_into_the_compiled_artifact`
  (`tests/test_colliding_slices_are_ordered.py:269`) derives through the CLI
  and asserts an inferred edge in the artifact. Its target, `epic.parent`,
  has no manifest, so the new code refuses its overlap. Write a v2
  `ergane.yaml` there declaring `slice_contention: order`. Leave its
  assertions and every other test in the module unchanged (FR-012).
- The carried-key list in `tests/test_120_rewrite_carries_forward.py`
  (`tests/test_120_rewrite_carries_forward.py:316`) gains
  `"slice_contention"` at its end.
- The refine-spec fixture's test, above.
- `test_the_closed_grammar_is_exactly_the_keys_named_here`
  (`tests/test_roadmap_grammar.py:156`) pins `_KNOWN_KEYS` as three names.
  It becomes four, with `"slice_contention"` last, and its every-key spec
  gains `slice_contention: advise` and still reads. Change nothing else in
  the module.
- `test_the_moved_bodies_keep_their_refusal_strings`
  (`tests/test_133_us5_layer_relocation.py:427`) pins the unknown-key
  refusal's grammar list. It gains `, 'slice_contention'`, and nothing else
  in the module changes.

`test_a_misspelled_fixes_is_refused_and_the_grammar_names_all_three`
(`tests/test_spec_declares_its_fixes.py:348`) checks each old name is in the
refusal, so it passes unedited. Run it.

**Evidence** in `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us3-evidence.md`:
the new tests failing first, then the passing run.

**Writes**:
- `factory/verify/factory_yaml.py`
- `factory/verify/models.py`
- `factory/roadmap/models.py`
- `factory/workgraph/contention.py`
- `factory/workgraph/derive.py`
- `factory/workgraph/delta.py`
- `factory/workgraph/cli.py`
- `factory/spec/composition.py`
- `factory/activities/roadmap_activities.py`
- `docs/architecture.md`
- `.agents/skills/refine-spec/SKILL.md`
- `.agents/skills/refine-spec/references/review-record.md`
- `.agents/skills/refine-spec/fixtures/shared-decision-write/spec.md`
- `.agents/skills/refine-spec/fixtures/shared-decision-write/plan.md`
- `tests/test_colliding_slices_are_ordered.py`
- `tests/test_120_rewrite_carries_forward.py`
- `tests/test_198_us3_refinement_delivery.py`
- `tests/test_roadmap_grammar.py`
- `tests/test_133_us5_layer_relocation.py`
- `tests/test_272_us3_slice_contention_advises.py`
- `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us3-evidence.md`

**Development**: `uv run pytest -q tests/test_272_us3_slice_contention_advises.py tests/test_colliding_slices_are_ordered.py tests/test_derive.py tests/test_delta.py tests/test_factory_yaml.py tests/test_120_rewrite_carries_forward.py tests/test_133_us3_validate_spec_composition.py tests/test_198_us2_refinement_record.py tests/test_198_us3_refinement_delivery.py tests/test_roadmap_grammar.py tests/test_spec_declares_its_fixes.py tests/test_133_us5_layer_relocation.py tests/test_roadmap_prompt_assembly.py tests/test_final_sweep.py`

Expect 40 to 55 KB with the spec-level mode. If it passes 64 KB, stop and
ask. The split is the spec-level mode (FR-021, S11 to S13), which would wait
on this story's merge.

## US4 design

**State.**
- On `Landing`, add `requeued_free: bool = False`. It is true while the
  landing's last requeue was a free rebase.
- On `NodeRecord`, add:
  - `reruns: int = 0`;
  - `ladder_history_start: int = 0` and `ladder_escalations_start: int = 0`,
    where the current ladder begins in `history` and `escalations`;
  - `carried_free_rebases: int = 0`, which the next `Landing` starts from.
- On `NodeRecord`, also add `depends_on: tuple[str, ...] = ()` and
  `depends_on_merged: tuple[str, ...] = ()`. Fill them where `run` builds
  each record from its resolved node
  (`factory/workgraph/workflow.py:1424`), as the summary writer builds its
  edge tuples (`factory/workgraph/workflow.py:1705`). `epic_status` reads
  only `self._nodes`, and `resolved` is local to `run`, so the record is
  where it can find them. This sets state and issues no command, so it needs
  no replay marker.
- On `NodeStatus`, add `reruns: int = 0`, `depends_on: tuple[str, ...] =
  ()` and `depends_on_merged: tuple[str, ...] = ()`. Fill them in
  `epic_status` from the record. US2's `build status` shape line reads the
  two edge keys (FR-018).

**Who sets `requeued_free`.** In `_run_recovery`, the free requeue's
`replace` (the `free_rebases + 1` at `factory/workgraph/workflow.py:5571`)
also sets `requeued_free=True`. Both charged increments of `recovery_cycles`
(`factory/workgraph/workflow.py:5501` and `factory/workgraph/workflow.py:5539`) set it to `False`.

**The ladder view.** Add a method `_ladder_view(record) -> tuple[list[AttemptRecord], list[str]]`
returning
`(record.history[record.ladder_history_start:], record.escalations[record.ladder_escalations_start:])`.
Each of the five ladder reads in `_run_node` takes its history and
escalations from it. With both starts at 0 it is today's reading, which is
what keeps every unrerun node and every replayed history unchanged.
`record.history` itself is never cleared, because `epic_status`, `spend()`
and the bundle read it whole (trap 15).

**The criteria.** In `_run_node`, when `record.reruns > 0 and record.criteria
is not None`, use `record.criteria` and skip the `snapshot_criteria`
activity. Otherwise run it as today. `record.reruns` is never positive
without the marker, so a replayed history schedules the same activities.

**The landing's start.** In `_land`, construct the `Landing` with
`free_rebases=record.carried_free_rebases`. That is 0 for every node not
rerun.

**The two triggers, in `_run_recovery`.** Add a pure helper:

```python
def _may_rerun(self, record, landing, config, *, granted: bool) -> bool:
    return (
        not granted
        and record.reruns < 1
        and landing.free_rebases < config.max_free_rebases
        and workflow.patched("collision-rerun-v1")
    )
```

The marker is consulted last, so it is recorded only in a history that
reached a trigger with the rerun available.

- **Trigger 2**, the requeued free rebase rejected for its own checks. Right
  after `config = request.landing_config`, and before `free` is computed:
  when `landing.rejection_cause == RejectionCause.NODE_CODE and
  landing.requeued_free and self._may_rerun(..., granted=granted)`, call
  `await self._rerun(...)` and return.
- **Trigger 1**, a conflicted free sync. At `if free and not sync.clean:`,
  before the charge: when `self._may_rerun(..., granted=granted)`, call
  `await self._rerun(...)` and return. Otherwise fall through to today's
  charge.

**`_rerun(resolved, request, sources, judge, record, landing)`**, in this
order:
1. Archive through the workflow's own `_archive_and_clear_remote_branch`
   (`factory/workgraph/workflow.py:5402`). Change it to return the report it
   already records on `housekeeping_report`. Its other callers ignore the
   return value. On an `ActivityError`, set aside nothing more, keep
   `_failure_detail(exc)` (`factory/workgraph/workflow.py:597`) as
   `archive_error`, since the `ActivityError`'s own text is only "Activity
   task failed", and escalate (step 5) naming "the
   archive". The activity's docstring says it never raises, but
   `_archive_node` raises `WorktreeError` on an archive name it would
   overwrite (trap 21). That raise comes after it has committed the tree and
   removed it (`factory/workgraph/worktree.py:1918`). Its own `add -A`,
   commit or `worktree remove` can fail earlier, and then leaves the
   conflicted tree on disk, uncommitted. So after a failed archive, nothing
   may assume either state.
2. Read the report. The rerun may proceed only when a line starts with
   `"deleted "`. Every other remote outcome `_clear_remote_branch` reports
   leaves the old head on the forge, where it would refuse the rerun's push.
   That covers `kept …`, `could not reach …` and an empty remote half on a
   landing that was enqueued. Escalate with the report's lines (trap 20).
   These strings are this repository's own, not a forge's, and the test
   pins them through the real function.
3. Execute `prepare_worktree`, exactly as `_run_node` does. The old tree and
   its sidecar are gone, so `ensure` pins the fetched landing head and makes
   a fresh worktree. On an `ActivityError`, escalate naming "the fresh
   worktree". Then execute `prove_spec_revision` with
   `ProveSpecRevisionInput(criteria=record.criteria, prepared=<the new
   prepared>, target_repo=...)`, as `_run_node` does at
   `factory/workgraph/workflow.py:2562`. A spec edit that landed since
   dispatch fails it non-retryably (`SPEC_REVISION_PROOF_FAILED`). Catch that
   `ActivityError` and escalate naming "the spec revision", so the node is
   not killed by a crash. `_run_node`'s own proof then passes on the same
   tree.
4. Set the record for the rerun:
   - `reruns += 1`;
   - `carried_free_rebases = landing.free_rebases + 1`;
   - `ladder_history_start = len(record.history)`, and
     `ladder_escalations_start = len(record.escalations)`;
   - `landing = None`, `prepared = None`, `base_ref = None`;
   - `state = NodeState.PENDING`.

   Leave these alone (traps 15 and 16):
   - `attempt`, `launch_ordinal` and `ladder_ordinal`;
   - `verified`, `criteria` and `history`;
   - `launch_failures`, `refused_resolutions` and `operator_answer`. Each
     belongs to the node's life rather than its tree.

   Emit one `self._observe("landing", "rerun", node_id=...,
   detail=...)` event. Put the set-aside PR number, the cause, the attempt
   number the rerun starts after, and the evidence in `detail`: the
   conflicted files for trigger 1, or the failing check names for
   trigger 2. SC-004 splits a node's attempts at that number. `_observe` has no keyword for them. The PR
   number and the archive lines then survive `landing = None`, in the event
   and in `housekeeping_report`.

   Then `await self._run_node(resolved, request, sources, judge)`. It runs
   inline, on the dispatch slot this recovery already holds. Its own
   `prepare_worktree` returns the tree step 3 made.
5. **Escalating a discard.** Give `_escalate_landing` two keyword-only
   parameters:
   - `choices`, defaulting to `None`, which means today's
     `offered_choices(retry_grants_work=...)`;
   - `cause`, defaulting to today's literal `"landing_recovery_exhausted"`.

   Every existing call passes neither. Call it with `retry_grants_work=False`,
   `choices=[EscalationChoice.KILL, EscalationChoice.KILL_EPIC]`,
   `cause="landing_rerun_discard_failed"`, and `exhausted_bound=` one sentence
   naming the step and quoting what it returned.

   `_rerun` acts on the answer itself. It never calls
   `_apply_landing_resolution`, and never returns a failed discard to the
   scheduler (trap 29). The forge-unavailable page already has this loop:
   copy its shape (`factory/workgraph/workflow.py:5122`), with the narrowed
   choices.
   - **A refused answer.** When `self._refuse_unoffered(record, answer)` is
     true and `len(record.refused_resolutions) < _REFUSALS_BEFORE_FAILSAFE`,
     page again with the same narrowed choices. At the fail-safe, set
     `record.terminal_reason = _refusal_reason(record)` and then
     `answer = EscalationChoice.KILL.value`. Do not copy
     `_apply_landing_resolution`'s fail-safe, which passes the refused name
     on (`factory/workgraph/workflow.py:6272`). That is harmless on a page
     that offers `PAUSE_EPIC`, but here a refused `PAUSE_EPIC` would reach
     the park branch and crash in its close-out.
   - **`KILL_EPIC`** sets `self._kill_requested = True` first, as
     `_apply_landing_resolution` does.
   - **The ending.** Every answer that reaches here, including `EXPIRED`
     and the fail-safe, ends with `await self._end_landing(graph, node,
     record, answer, archive_error=archive_error)`. Give `_end_landing` a
     keyword-only `archive_error: str | None = None`, which every existing
     call leaves alone. When it is set:
     - it still collects the packet;
     - it skips the `remove_worktree` activity, which would `--force` away a
       tree the archive may not have committed (trap 19);
     - it skips `_archive_and_clear_remote_branch`, which would meet the
       same refusal and crash;
     - it puts one line on `housekeeping_report` naming the branch left at
       its live name, the worktree path left as it is, and the archive's
       error.

     Nothing is removed and the branch is kept, so constitution VI holds.
     After a spec-revision failure, `KILL` also archives the fresh branch
     step 3 made, and the report says so.

   Offer only those two choices. By then the tree is gone, or is in a state
   nothing should build on: a granted cycle would sync nothing, and
   `PAUSE_EPIC`'s `_close_out` salvages a worktree that may no longer exist,
   which raises and kills the node by crash. `KILL`'s path tolerates a
   missing tree: `remove` is idempotent, and `_collect_node_packet` catches
   its own errors. The second archive and the removal are safe only when
   the first archive succeeded, which is what the keyword is for.

   Escalate before step 4, while `record.landing` still holds the PR and the
   history the page renders.

Docstrings: add one paragraph to `_run_recovery`'s, after the 069-US1
paragraph, naming the two triggers, the bound, the marker and D-086. Give
`_rerun` its own docstring, saying that constitution VI holds because the
archive commits before anything is removed.

**Tests** in `tests/test_272_us4_collision_reruns_the_node.py`, on
`ScriptedWorld` and the 069-US1 helpers. Import them, and do not edit
`tests/test_moved_base_is_not_charged.py`. A rerun needs two more answers
from the fakes:
- a second `sync` answer;
- a `prepare_worktree` that returns a new base on its second call.

Subclass `ScriptedWorld` in the new module to give both. Edit
`tests/test_interpreter.py` only if a fake cannot be overridden from a
subclass, and then only additively (trap 23). The fake
`archive_and_clear_remote_branch` answers from a scripted report. One test
drives the real `factory.workgraph.worktree.archive_and_clear_remote_branch`
over a scratch repository with a bare remote. It proves two things: a
mid-merge tree's markers end up committed under the archive ref, and the
report's first line starts with `deleted ` (US4-S5, trap 20).
- **S1, S2:** assert the activity order `archive_and_clear_remote_branch`,
  `prepare_worktree`, then an agent attempt, and that no conflicted-sync
  recovery ran.
- **S3:** assert `spend(status)` before and after, and the new landing's
  `free_rebases` and `recovery_cycles`.
- **S4:** assert the attempts' key aliases are all distinct, and that
  `snapshot_criteria` ran once.
- **S6:** one test per failed step: archive, report, prepare and spec
  revision. Each asserts the offered choices are exactly `KILL` and
  `KILL_EPIC`, and the cause. Each then answers `KILL` and asserts the node
  ends KILLED with no crash recorded in `terminal_reason`. The archive
  test's fake fails on every call, not only the first, and the test asserts
  the archive ran exactly once, `remove_worktree` never ran, and the branch
  and path line is on `housekeeping_report`. One more test answers
  `PAUSE_EPIC`, which was not offered. It asserts a second page with the
  same two choices, no `sync_landing_branch` call, and, after `KILL`, a
  KILLED node. A last one answers `PAUSE_EPIC` `_REFUSALS_BEFORE_FAILSAFE`
  times, and asserts a KILLED node, never PARKED, with `_refusal_reason`'s
  text in `terminal_reason`.
- **S7, S8:** today's routes, asserted by their activity sequence.
- **S9:** replay both sides of the marker with `Replayer` and
  `UnsandboxedWorkflowRunner`, monkeypatching `workflow.patched`, as
  `tests/test_258_us1_ejection_is_noticed.py` does.
- **S10:** assert the `epic_status` fields, including each node's edges as
  compiled, and decode a `NodeStatus` and a `Landing` payload missing the new
  fields with `payload_missing` and `decode_as`. Render a real
  `epic_status` document through US2's `render_status`, and assert the
  `shape` line and a `rerun 1` token. This story lands after US2.
- **The pinned status bytes.**
  `test_an_epic_with_no_terminal_node_renders_todays_bytes`
  (`tests/test_127_us2_both_surfaces_print_the_housekeeping.py:310`) renders
  a real `NodeStatus` through the payload converter, and pins the bytes.
  Once `NodeStatus` carries both edge keys, US2's shape line appears after
  the epic line. Insert that one line into the pinned string, after the
  epic line, exactly as `render_status` now prints it for that one-node
  document. Paste the old and new bytes in the evidence. Change nothing else
  in that module.
- **The fake's PR number** is stable per node
  (`tests/test_interpreter.py:1224`). The subclass gives the rerun's landing
  a second number, so the test can assert a new pull request opened
  (trap 25).

**Evidence** in `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us4-evidence.md`:
the new tests failing first, then the passing run.

**Writes**:
- `factory/workgraph/workflow.py`
- `factory/workgraph/models.py`
- `factory/mergequeue/models.py`
- `tests/test_272_us4_collision_reruns_the_node.py`
- `tests/test_interpreter.py` (additive, only under trap 23)
- `tests/test_127_us2_both_surfaces_print_the_housekeeping.py`
- `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us4-evidence.md`

**Development**: `uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py tests/test_moved_base_is_not_charged.py tests/test_258_us1_ejection_is_noticed.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_landing_poller_failure_is_visible.py tests/test_workgraph_sweep.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_ergane_status.py tests/test_final_sweep.py`

Expect 65 to 85 KB. 069-US1 landed at about 63 KB, and this story reuses its
harness. It adds the spec-revision step, the two escalation keywords, the
answer loop, `_end_landing`'s keyword, six record fields, three status
fields, six S6 tests and a `ScriptedWorld` subclass. That is above the
preferred 65,536 bytes, so expect the size warning; it admits the change.
If it passes 88 KB, stop and ask rather than trimming. The split is S10's
status surface: the record and status edge fields, `reruns` on
`NodeStatus`, the payload decodes and the pinned-bytes change. That is
independent of the rerun. The story split off carries `depends_on_merged:
[US2]`, because the pinned-bytes change needs US2's shape line. Never split off the answer loop, because `_rerun`
without it would send a refused answer back to the scheduler (trap 29). The
diff refusal is 96 KiB (`ergane.yaml`).

## US5 design

**Which files are frozen, and for whom.** A new pure module,
`factory/workgraph/contract.py`, imports only `typing` and
`factory.workgraph.models`. It holds
`frozen_contract_files(graph: WorkGraph, node_id: str) -> dict[str, str]`,
mapping each frozen path to its contract's `story_key`:
1. Find the nodes whose `kind == "contract"`.
2. For each contract, collect the path part (before any `::`) of every
   artifact any node's `consumes` names under that contract's id.
3. A node is frozen against a contract when it waits on the contract,
   directly or through other nodes, over `depends_on` and
   `depends_on_merged`. In an opted-in spec every edge is a merge-edge, so
   that is a wait on the contract's merge. Walk the parents from `node_id`;
   do not import `shape.py`, which US2 writes.
4. The contract node itself, and any node that does not wait on it, get
   nothing. A graph with no contract, or one that has not opted in, gives
   every node `{}`.

When two contracts would freeze one path for one node, keep the
earliest-declared contract. Say so in the docstring.

**The check.** In `factory/verify/diffcheck.py`, beside
`dispatched_spec_violations`, add
`frozen_contract_violations(paths, frozen: Mapping[str, str] | None) -> list[HygieneViolation]`.
It returns one violation per changed path that is a key of `frozen`, with
rule `"frozen contract: <story> lands this file for the stories built on it; if it must change, ask under ## OPERATOR QUESTION"`.
`check_output` gains the keyword `frozen_files: Mapping[str, str] | None = None`,
and for diff scopes extends `violations` with it, right after the
dispatched-spec line. `None` and `{}` change nothing (S3). Copy 137's
refusal shape exactly: a path in, a `HygieneViolation` out, and
`decide_passed` deciding as it already does.

**The activity.** On `CheckOutputInput`, add
`frozen_files: dict[str, str] = field(default_factory=dict)` after
`dispatched_spec_dir`. The `check_output` activity passes
`frozen_files=request.frozen_files` to its `diffcheck.check_output` call, and
`_complete_output_check` passes it to its own. Miss either one and the
complete-input path verifies without the freeze (trap 34).

**The workflow.** Where `_run_node`'s verification builds `CheckOutputInput`
(`factory/workgraph/workflow.py:3800`), pass
`frozen_files=frozen_contract_files(request.graph, node.id)`. That is a pure
read of the workflow's own input, so it is deterministic, and an activity
input field needs no patch marker: 137 added `dispatched_spec_dir` the same
way. Prove both sides with a replay (S7, trap 33).

**The prompt.** `build_attempt_prompt` gains the keyword
`frozen_files: Mapping[str, str] | None = None`. When it is non-empty, add
one part right after the task-slice part, whose heading is `_SLICE_HEADING`
(`factory/workgraph/prompt.py:513`), and before the landing section. Head it
`## Frozen contract files`, held in a `_FROZEN_HEADING` constant beside the
others:

> These files are landed by a contract story that other stories build
> against in parallel. Build against them; do not edit them.
>
> - `<path>` — landed by `<story>`
>
> If one of them must change for your story to work, stop and ask under
> `## OPERATOR QUESTION`, naming the file and the change. An attempt that
> edits one is refused.

Paths are listed in sorted order. With `None` or `{}` the prompt is
byte-for-byte today's (S4). Pass
`frozen_files=frozen_contract_files(request.graph, node.id)` at both
`build_attempt_prompt` calls in `factory/workgraph/workflow.py`. Leave the
call in `factory/workgraph/preflight.py` unchanged: it proves a slice
assembles, and the section cannot make assembly fail.

**What a retry sees.** Nothing new. A refused attempt's hygiene violation
reaches the next prompt through `_HYGIENE_REFUSED` and `_hygiene_listing`,
path and rule (S6).

**Tests** in `tests/test_272_us5_contract_files_are_frozen.py`:
- **S1, S2:** build `WorkGraph`s from `WorkNode`s directly, with `kind` and
  `consumes` set, and assert `frozen_contract_files` for every node.
- **S3:** drive the real `check_output` over scratch git worktrees, one
  changing a frozen file and one changing only other files, and once with
  no frozen files, comparing that result with a call that omits the
  keyword.
- **S4, S6:** call `build_attempt_prompt` with and without frozen files, and
  with a prior attempt carrying a frozen-file violation. Compare the
  no-frozen prompt with one built without the keyword, byte for byte.
- **S5:** subclass the interpreter's `ScriptedWorld` in the new module, as
  US4 does (trap 23). Record the prompt and the `CheckOutputInput` the
  workflow sends for a consumer of a contract and for a node in a graph with
  no contract. Patch `diffcheck.check_output` to record both of the
  activity's calls.
- **S7:** decode a `CheckOutputInput` payload without the field through
  `decode_as`, and replay a history recorded before this story through the
  replay pattern in `tests/test_258_us1_ejection_is_noticed.py`.

**Evidence** in `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us5-evidence.md`:
the new tests failing first, then the passing run.

**Writes**:
- `factory/workgraph/contract.py`
- `factory/verify/diffcheck.py`
- `factory/activities/verify_activities.py`
- `factory/workgraph/prompt.py`
- `factory/workgraph/workflow.py`
- `tests/test_272_us5_contract_files_are_frozen.py`
- `specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us5-evidence.md`

**Development**: `uv run pytest -q tests/test_272_us5_contract_files_are_frozen.py tests/test_diffcheck.py tests/test_prompt_assembly.py tests/test_operator_question.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_258_us1_ejection_is_noticed.py tests/test_workgraph_sweep.py tests/test_final_sweep.py`

Expect 25 to 40 KB. If it passes 64 KB, stop and ask.

## Named traps

1. **ENFORCEMENT_WORDS** (all). `tests/test_final_sweep.py` scans every module
   under `factory/`. Outside docstrings it forbids "budget", "cap", "quota",
   "throttle", "breach", "enforce", "exceed" and "overspend", with their
   inflections. Keep them out of identifiers, rejection messages and
   advisories. Write "free rebases left", never "budget".
2. **You are not given the factory's CLI (D-081)** (all). Do not run `ergane`
   in any form. Drive `main`, `validate_spec` and `derive_workgraph` from
   pytest, and paste pytest output.
3. **Opt-in is never retroactive** (US1). A spec with neither key compiles
   byte-for-byte as before. US1-S1 sweeps every spec that has not opted in
   to prove it. Do not make a rule fire on a legacy spec "because it is
   obviously right".
   Thirteen `ready` specs would stop dispatching.
4. **Stage the new rules after the edge rules** (US1). `_cross_validate`
   reports each defect once. A consumption rule that ran before
   `_check_edges` would report a dangling id twice, under two rules.
5. **Old artifacts, new keys** (US1). Both `load_workgraph`s build nodes with
   `WorkNode(**node)`. A pre-272 artifact loads with the defaults. A 272
   artifact read by an older CLI fails with `TypeError`, which is a release
   fact, not your bug. Temporal's dataclass decoding ignores unknown fields,
   so an older worker given a 272 graph drops the two keys. Nothing on the
   worker reads them.
6. **`named_files` decides what a slice names** (US1). Reuse it for
   `consumes_unwritten`; never write a second path scanner. A second scanner
   would agree with contention until the day one was edited.
7. **Goldens are edited, not regenerated** (US2). A capture script run over a
   changed tree bakes whatever the tree now prints into the golden. Add the
   shape line and key by hand, so the diff shows exactly what changed.
8. **`render_status` has exact-output tests** (US2). Change an assertion only
   where its document carries both edge keys, and say which in the evidence.
   A document without them must render exactly as today (US2-S7).
9. **Dilworth, not levels** (US2). The widest level of any layering, by
   depth or by height, is only a lower bound on width, and both are wrong
   for S2's graph. S2 exists to fail that shortcut, and the brute-force
   sweep catches any other.
10. **The worker parses manifests** (US3). The config gate reads a node's
    manifest with the worker's installed parser. A manifest that declares
    `slice_contention` before the worker runs this landing is refused at
    `CONFIG_ERROR`. That is what killed 020-US1 four times. Do not add the key
    to `ergane.yaml`. Test targets under `tmp_path` may declare it.
11. **Import order** (US3). `factory.verify.factory_yaml` sits on a cycle
    through `factory.verify.gates` and `factory.mergequeue.gh`.
    `factory/workgraph/worktree.py` imports it safely. Prove
    `import factory.workgraph.contention`, `import factory.workgraph.derive`,
    `import factory.workgraph.shape` (US2's, which imports contention) and
    `import factory.spec` each succeed first in a fresh interpreter. The
    frontmatter read adds `factory.roadmap.models`, which imports
    `factory.workgraph.models` and nothing that imports contention. If
    one fails, move the import into `declared_contention`. `derive.py` itself
    stays pure, with no file read (its module docstring, FR-011).
12. **Declared, never ambient** (US3, Principle IX). `advise` is the
    schema's default for an absent key, as `landing_branch`'s `main` is. That
    is a declared default. An unreadable manifest is not a declaration, and
    IX says the code "refuses and names the declaration it wanted. It does
    not fall back". So refuse where the mode would decide something, which is
    an overlap, and stay silent where it decides nothing.
    `resolve_landing_base` falls back to HEAD: do not copy that half of it.
13. **The library default stays 069's** (US3). `derive_workgraph`'s keyword
    defaults to `order`. 069's tests call it directly and run unedited. Only
    the callers that read a manifest change. Five existing tests change, and
    only these:
    - the 069 CLI derive, whose target gains `slice_contention: order`;
    - `test_120`'s carried-key list;
    - the refine-spec fixture's test;
    - `test_roadmap_grammar`'s closed-grammar pin;
    - `test_133_us5`'s pinned unknown-key refusal.

    Any other test that fails is a regression, not a test to edit.
14. **Each landing's bound resets** (US4). `_land` builds a fresh `Landing`,
    which zeroes `free_rebases` and `recovery_cycles`. Without
    `carried_free_rebases` and `NodeRecord.reruns`, a rerun could rebase,
    conflict and rerun forever.
15. **Slice the ladder; never clear the history** (US4). `next_action`,
    `grant_produces_work`, `pre_agent_bound_spent` and `exhausted_bound` read
    the whole history. `next_action` also returns PASSED when `history[-1]`
    is a PASS. Clearing `record.history` would blank `epic_status`'s history
    and 069's `spend()` reading.
16. **Never reset `attempt` or `launch_ordinal`** (US4). The key alias is
    `{epic}:{node}:{attempt}:{persona}:{run_id}:…:launch:{n}`, and the ledger
    upserts on a UNIQUE `key_alias`. A reset would overwrite the set-aside
    run's rows. Packet ids `epic:node:attempt:outcome` would collide too.
17. **Same goalposts** (US4). `_run_node` snapshots criteria on every entry.
    A rerun must reuse the first snapshot, or a spec edited mid-epic would
    reach a running epic. "Spec edits reach only the next epic."
18. **Archive before prepare** (US4). `ensure` hands back the existing
    directory and pin while both exist, so a prepare first would rerun on the
    old tree.
19. **Never remove the worktree first** (US4). A conflicted sync leaves its
    markers uncommitted. `remove_worktree` runs `worktree remove --force`
    without committing. `_archive_node` runs `add -A` and commits first,
    which is what constitution VI needs.
20. **The remote head can survive** (US4). `_clear_remote_branch` deletes the
    head only when an archive holds its tip, and otherwise reports and keeps
    it. A kept head refuses the rerun's push later, as a ref conflict. Read
    the report, and escalate before the rerun spends anything.
21. **"Never raises" is not quite true** (US4). `_archive_node` raises
    `WorktreeError` on an archive name it would overwrite, and the activity
    does not catch it. Catch the `ActivityError`. A deterministic refusal
    raises again on every call, and `_end_landing`'s `KILL` path calls the
    archive a second time (`factory/workgraph/workflow.py:6323`), after a
    removal that would `--force` away a tree the archive may not have
    committed. So end a node whose archive failed with `archive_error` set,
    and give the fake a failure that repeats.
22. **Replay** (US4). Histories recorded before this spec take the debugger
    route at a conflicted free sync. Every new branch sits behind
    `collision-rerun-v1`, consulted last in `_may_rerun`. Prove both sides
    with a replay test.
23. **The harness answers once** (US4). `script_sync` holds one answer per
    node, and the fake `prepare_worktree` returns a fixed base. Subclass
    them in the new module. If you must edit `tests/test_interpreter.py`,
    change no existing behaviour and say why in the pull request.
24. **The identical-tree refusal is not yours** (US4). `_reenqueue` passes
    `current_head=prepared.base_ref` to `compare_trees`, which is the synced
    target head, while `CompareTreesInput`'s docstring says the worktree
    HEAD. That is a separate defect, outside this spec. Do not fix it here,
    and do not rely on it to stop a rerun.
25. **GitHub closes the pull request when its head is deleted** (US4).
    `find_proposal` sees only open pull requests, so the rerun's landing
    opens a new one, with a new number. Assert that, and do not add a
    `close_proposal` activity. 069-US3 kept that verb for terminated epics.
26. **The judge sees only the diff** (all). Every scenario's proof is a
    committed test or a pasted run in the evidence file. A behaviour this
    plan says is unchanged is proved by the unedited suites passing. Say
    which suites ran.
27. **The corpus will opt in** (US1). Every new spec from `ergane spec new`
    is opted in, and drafts are committed to `specs/`. So a sweep that
    asserted no spec ever trips the new rules would turn CI red on the first
    spec to use them. Sweep only the specs that have not opted in.
28. **Opting in reopens landed stories** (US1). `landed.py`'s story
    fingerprint covers the whole declaration except `persona`. Adding
    `consumes` to a declaration changes it, so a partly landed spec that opts
    in reopens its landed stories under `--delta`. Say so in the
    `docs/architecture.md` paragraph: opt in only specs none of whose stories
    have landed.
29. **A refused answer goes back to the scheduler** (US4).
    `_apply_landing_resolution` returns without acting on an unoffered
    answer, and leaves the landing REJECTED for the scheduler to recover
    again (`factory/workgraph/workflow.py:6266`). After a discard there is no
    tree to recover. The next recovery's sync is refused on the missing
    worktree, and its page offers `PAUSE_EPIC`, whose close-out crashes. So
    `_rerun` keeps the question until it has an answer it can apply.
30. **The worker reads every spec's frontmatter** (US3). `read_roadmap`
    refuses the whole corpus on one finding, and the roadmap runs the
    worker's installed grammar. A spec in `specs/` that declares
    `slice_contention` before every worker runs this landing stops the
    roadmap for every spec. Declare it only in corpora under `tmp_path`.
31. **The hint never removes an inferred edge** (US2). An inferred edge says
    two stories write one file, and a contract does not stop that. Remove
    only the declared edges among the file's stories. S11's derived graph
    exists to catch a hint that removes them all.
32. **A slice names what it reads** (US5). Do not refuse at derivation
    because a consumer's slice names a frozen file: the slice may only be
    reading it. The diff is the evidence, so the check reads the diff.
33. **A field, not a marker** (US5). The frozen files ride the activity
    input, as 137's `dispatched_spec_dir` does, and the workflow computes them
    from its own input. No history replays differently, so no patch marker is
    needed. S7's replay proves it. If the replay fails, stop and ask rather
    than adding a marker.
34. **The activity checks twice** (US5). The `check_output` activity calls
    `diffcheck.check_output` itself, and again through
    `_complete_output_check`. Pass `frozen_files` to both.
35. **Without frozen files the prompt is today's bytes** (US5).
    `tests/test_prompt_assembly.py` compares prompts byte for byte. Add the
    section only when there is a frozen file.

## Refinement Record

```yaml
version: 1
reviewed_revision: f83c43900bcfdf6f92bdfde1927c6215617921af
stories:
  US1:
    tests:
    - path: tests/test_272_us1_edges_name_what_they_carry.py
      status: new
      disposition: add
      assertion: Every spec in the corpus that has not opted in derives with no new rule and default consumes and kind, and at least 200 are swept; an opted-in spec compiles named merge-edges, refuses pass-edges, unnamed edges, partial opt-in, malformed consumes, artifacts the parent's slice does not name, unconsumed contracts and path-only contract artifacts by rule and story; pre-272 artifacts load; both scaffolds write consumes {} and the authoring sentence after the Work Graph heading, and derive; architecture.md names the rule, the contract story's frozen files and D-086, and CONTEXT.md defines Consumed artifact, Contract story and Rerun.
      decision: spec.md FR-001 to FR-006; docs/decisions.md D-086
    - path: tests/test_derive.py
      status: existing
      disposition: preserve
      assertion: Every existing shape and cross rule, its staging and its messages are unchanged for specs without the new keys.
      decision: spec.md FR-002
    - path: tests/test_colliding_slices_are_ordered.py
      status: existing
      disposition: preserve
      assertion: 069's inference, waivers and cycle refusal are unchanged by the new grammar.
      decision: spec.md FR-002
    - path: tests/test_delta.py
      status: existing
      disposition: preserve
      assertion: Remainder graphs derive as before.
      decision: spec.md FR-002, FR-005
    - path: tests/test_doctor_scaffold.py
      status: existing
      disposition: preserve
      assertion: The promotion scaffold still writes and compiles its trio.
      decision: spec.md FR-006
    - path: tests/test_ergane_scaffold.py
      status: existing
      disposition: preserve
      assertion: spec new still writes and compiles its trio.
      decision: spec.md FR-006
    - path: tests/test_slice_coverage.py
      status: existing
      disposition: preserve
      assertion: Slice coverage and its silence on a well-formed trio are unchanged.
      decision: spec.md FR-002
    - path: tests/test_133_us4_corpus_parity.py
      status: existing
      disposition: preserve
      assertion: The library and the verb agree over the corpus.
      decision: spec.md FR-002
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A spec with no consumes and no kind key derives exactly as before, with and without tasks.md.
    - A workgraph.json compiled before 272 loads unchanged.
    - 069's contention inference, waiver and cycle refusal are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_272_us1_edges_name_what_they_carry.py tests/test_derive.py tests/test_colliding_slices_are_ordered.py tests/test_delta.py tests/test_doctor_scaffold.py tests/test_ergane_scaffold.py tests/test_slice_coverage.py tests/test_133_us4_corpus_parity.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; derivation runs in the Operator CLI and in the roadmap activity, so an opted-in spec compiles on the CLI as soon as the checkout carries the landing and through the roadmap only on a worker deployed at or past it. An opted-in workgraph.json read by an older CLI fails with TypeError.'
    writes:
    - factory/workgraph/derive.py
    - factory/workgraph/models.py
    - factory/doctor/scaffold.py
    - docs/architecture.md
    - CONTEXT.md
    - tests/test_272_us1_edges_name_what_they_carry.py
    - specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/derive.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US3
      disposition: merge_order
      reason: US3 adds the slice_contention keyword and contention_advice to the same module and is declared depends_on_merged on US1.
    - path: docs/architecture.md
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US3
      disposition: merge_order
      reason: US3 amends the inference paragraph of the section 3.1 this story extends, and is declared depends_on_merged on US1.
    - path: factory/workgraph/models.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US4
      disposition: concurrent
      reason: US1 adds two defaulted fields at the end of WorkNode and US4 adds six at the end of NodeRecord, about 140 lines apart; both declare concurrent_with, and a collision is a clean sync under 069's free rebase.
    open_questions: []
  US2:
    tests:
    - path: tests/test_272_us2_width_is_stated.py
      status: new
      disposition: add
      assertion: graph_shape returns stories, the Dilworth width, the declaration-order-first longest chain and the fan-out ratio, including a graph that both depth and height layerings under-report, and agrees with brute force over seeded DAGs of up to seven stories; with tasks_text it hints a contract for a file four chained stories name and not for three, for unconnected stories, for stories ordered only by inferred edges or for the spec's own documents, and never without tasks_text; validate reports a shape key after information with fan_out and contract_hints, one stdout line and one line per hint only for a compiled graph; derive prints the shape on stderr; build status prints a shape line for documents carrying both edge keys and a rerun token for reruns of one or more, and renders older documents as before.
      decision: spec.md FR-007 to FR-009, FR-019, FR-020; docs/decisions.md D-086
    - path: tests/test_133_us9_verb_renders_the_composition.py
      status: existing
      disposition: replace
      assertion: Both pinned --json key lists, over both trios and with the evidence layer disabled, gain shape after information; nothing else in the module changes.
      decision: spec.md FR-008; docs/decisions.md D-086
    - path: tests/test_133_us1_typed_report_and_golden_captures.py
      status: existing
      disposition: preserve
      assertion: Both trios still match their goldens, which gain exactly the shape line and the shape key, with fan_out and an empty contract_hints.
      decision: spec.md FR-008
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: The checked sequence and every layer's findings are unchanged; shape is not a layer.
      decision: spec.md FR-008
    - path: tests/test_prompt_assembly.py
      status: existing
      disposition: preserve
      assertion: The checked and skipped sequences are unchanged.
      decision: spec.md FR-008
    - path: tests/test_slice_coverage.py
      status: existing
      disposition: preserve
      assertion: The information channel stays empty for a well-formed trio; shape is not information.
      decision: spec.md FR-008
    - path: tests/test_ergane_spec.py
      status: existing
      disposition: preserve
      assertion: spec verbs other than the new lines behave as before.
      decision: spec.md FR-008, FR-009
    - path: tests/test_status_shows_the_dials_in_force.py
      status: existing
      disposition: preserve
      assertion: The dial lines render as before; an exact assertion changes only where its document carries both edge keys.
      decision: spec.md FR-009
    - path: tests/test_258_us2_status_names_the_queue_state.py
      status: existing
      disposition: preserve
      assertion: The queue token renders as before beside the rerun token.
      decision: spec.md FR-009
    - path: tests/test_ergane_status.py
      status: existing
      disposition: preserve
      assertion: The floor status renders every epic through render_status as before; an extra shape line breaks no assertion.
      decision: spec.md FR-009
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - spec validate's verdict, checked, skipped, findings and information are unchanged; shape is a separate key and line.
    - build status renders a document without edge keys or reruns exactly as before.
    - The golden captures change by exactly the shape line and key.
    checks:
      development:
      - uv run pytest -q tests/test_272_us2_width_is_stated.py tests/test_133_us1_typed_report_and_golden_captures.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us9_verb_renders_the_composition.py tests/test_prompt_assembly.py tests/test_slice_coverage.py tests/test_ergane_spec.py tests/test_status_shows_the_dials_in_force.py tests/test_258_us2_status_names_the_queue_state.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_status_names_the_agent_that_is_working.py tests/test_ergane_status.py tests/test_attempt_reports_persona_and_model.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; every surface is Operator CLI code. spec validate and spec derive state the shape as soon as the checkout carries the landing. build status, and the floor ergane status that renders through the same render_status, state it and the rerun token only for an epic on a worker deployed at or past US4, whose epic_status carries the node edges and reruns.'
    writes:
    - factory/workgraph/shape.py
    - factory/spec/report.py
    - factory/spec/composition.py
    - factory/cli/nouns/spec.py
    - factory/workgraph/cli.py
    - factory/cli/nouns/build.py
    - tests/golden/spec_validate/clean/stdout.txt
    - tests/golden/spec_validate/clean/json.txt
    - tests/golden/spec_validate/defective/stdout.txt
    - tests/golden/spec_validate/defective/json.txt
    - tests/test_133_us9_verb_renders_the_composition.py
    - tests/test_272_us2_width_is_stated.py
    - specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/spec/composition.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US3
      disposition: merge_order
      reason: US3 rewrites layer 7 and the derivation call in the same function and is declared depends_on_merged on US2.
    - path: factory/workgraph/cli.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US3
      disposition: merge_order
      reason: US3 changes derive_command's derivation call and stderr lines beside this story's shape line, and is declared depends_on_merged on US2.
    open_questions: []
  US3:
    tests:
    - path: tests/test_272_us3_slice_contention_advises.py
      status: new
      disposition: add
      assertion: The v2 manifest parses order, advise and absence to order, advise and advise and refuses other values and the v1 key; under advise derive adds no edge and names the overlap on stderr, validate reports one advisory per overlap and per would-be cycle naming both stories and the files, and a waiver silences its pair; under order everything is 069's; delta and the roadmap pass the declared mode; an unreadable manifest refuses each of the three callers where an overlap exists, naming the manifest path and the pair, and is silent where none does; the library default still orders; a spec's frontmatter mode wins over the manifest's in both directions, decides when the manifest cannot be read, and is named as the source; the frontmatter grammar refuses any other value and names four keys; the refine-spec fixture validates on its declared merge-edge and the skill text names both and the caution sentence.
      decision: spec.md FR-010 to FR-013, FR-021; docs/decisions.md D-086
    - path: tests/test_colliding_slices_are_ordered.py
      status: existing
      disposition: replace
      assertion: test_the_reason_survives_into_the_compiled_artifact gives its target a manifest declaring slice_contention order and keeps its assertions; every other test in the module is unchanged.
      decision: spec.md FR-012, FR-013; docs/decisions.md D-086
    - path: tests/test_derive.py
      status: existing
      disposition: preserve
      assertion: derive_workgraph's default behaviour is unchanged.
      decision: spec.md FR-013
    - path: tests/test_delta.py
      status: existing
      disposition: preserve
      assertion: derive_delta's default behaviour is unchanged.
      decision: spec.md FR-013
    - path: tests/test_factory_yaml.py
      status: existing
      disposition: preserve
      assertion: Every existing key's parsing and refusal is unchanged.
      decision: spec.md FR-010
    - path: tests/test_120_rewrite_carries_forward.py
      status: existing
      disposition: replace
      assertion: The carried-key list gains slice_contention at its end, and ergane init carries it without a prompt; nothing else in the module changes.
      decision: spec.md FR-010; docs/decisions.md D-086
    - path: tests/test_198_us3_refinement_delivery.py
      status: existing
      disposition: replace
      assertion: test_packaged_shared_decision_write_uses_derived_merge_order becomes test_packaged_shared_decision_write_uses_a_declared_merge_order, asserting us2 waits on the merge of us1 by a declared edge, no inferred edge, and no validate refusal against a target whose valid v2 manifest declares no slice_contention; every other test and skill-text phrase check is unchanged.
      decision: spec.md FR-011, FR-012; docs/decisions.md D-086
    - path: tests/test_roadmap_grammar.py
      status: existing
      disposition: replace
      assertion: test_the_closed_grammar_is_exactly_the_keys_named_here pins _KNOWN_KEYS as state, depends_on_landed, fixes and slice_contention, and its every-key spec declares slice_contention advise and still reads; every other test in the module is unchanged.
      decision: spec.md FR-021; docs/decisions.md D-086
    - path: tests/test_133_us5_layer_relocation.py
      status: existing
      disposition: replace
      assertion: test_the_moved_bodies_keep_their_refusal_strings pins the unknown-key refusal naming the grammar as 'state', 'depends_on_landed', 'fixes', 'slice_contention'; every other byte and test in the module is unchanged.
      decision: spec.md FR-021; docs/decisions.md D-086
    - path: tests/test_spec_declares_its_fixes.py
      status: existing
      disposition: preserve
      assertion: A misspelled fixes is still refused naming each of the older keys, and fixes still parses.
      decision: spec.md FR-021
    - path: tests/test_133_us3_validate_spec_composition.py
      status: existing
      disposition: preserve
      assertion: Layer 7 still reports a slice_contention advisory naming both stories and is still checked.
      decision: spec.md FR-011
    - path: tests/test_198_us2_refinement_record.py
      status: existing
      disposition: preserve
      assertion: merge_order dispositions still accept a declared merge edge.
      decision: spec.md FR-011
    - path: tests/test_roadmap_prompt_assembly.py
      status: existing
      disposition: preserve
      assertion: The roadmap's derivation still compiles and assembles.
      decision: spec.md FR-013
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A target declaring slice_contention order derives and validates exactly as 069 does.
    - derive_workgraph and derive_delta called without the keyword order as 069 does.
    - A spec whose frontmatter does not declare slice_contention reads, shapes and caches exactly as before.
    - concurrent_with keeps its meaning, and the Refinement Record's dispositions keep their rules; under advice a merge_order disposition is satisfied by a declared merge-edge, as it already is.
    checks:
      development:
      - uv run pytest -q tests/test_272_us3_slice_contention_advises.py tests/test_colliding_slices_are_ordered.py tests/test_derive.py tests/test_delta.py tests/test_factory_yaml.py tests/test_120_rewrite_carries_forward.py tests/test_133_us3_validate_spec_composition.py tests/test_198_us2_refinement_record.py tests/test_198_us3_refinement_delivery.py tests/test_roadmap_grammar.py tests/test_spec_declares_its_fixes.py tests/test_133_us5_layer_relocation.py tests/test_roadmap_prompt_assembly.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the CLI advises as soon as the checkout carries the landing, and the roadmap only on a worker deployed at or past it, on Bryan''s word. No manifest may declare slice_contention until every worker that gates its nodes runs the landing, or the config gate refuses the manifest. No spec in specs/ may declare it in frontmatter until every worker runs the landing, or read_roadmap refuses the whole corpus. The plate-solver seat is told before its next derivation. Re-run ergane skills install after the landing, because a personal skill copy shadows the repository''s refine-spec.'
    writes:
    - factory/verify/factory_yaml.py
    - factory/verify/models.py
    - factory/roadmap/models.py
    - factory/workgraph/contention.py
    - factory/workgraph/derive.py
    - factory/workgraph/delta.py
    - factory/workgraph/cli.py
    - factory/spec/composition.py
    - factory/activities/roadmap_activities.py
    - docs/architecture.md
    - .agents/skills/refine-spec/SKILL.md
    - .agents/skills/refine-spec/references/review-record.md
    - .agents/skills/refine-spec/fixtures/shared-decision-write/spec.md
    - .agents/skills/refine-spec/fixtures/shared-decision-write/plan.md
    - tests/test_colliding_slices_are_ordered.py
    - tests/test_120_rewrite_carries_forward.py
    - tests/test_198_us3_refinement_delivery.py
    - tests/test_roadmap_grammar.py
    - tests/test_133_us5_layer_relocation.py
    - tests/test_272_us3_slice_contention_advises.py
    - specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_272_us4_collision_reruns_the_node.py
      status: new
      disposition: add
      assertion: A conflicted free sync and a free-rebased tree rejected NODE_CODE each archive the node, prepare a fresh worktree and rerun its ladder from the first rung with no recovery, an empty ladder view, distinct key aliases, the first criteria snapshot and free rebases carried plus one; the real archive commits mid-merge markers and reports the head deleted; each failed discard step, a spec revision that moved included, escalates with cause landing_rerun_discard_failed offering only KILL and KILL_EPIC, starts no attempt, re-asks the same page on an unoffered answer and ends KILLED at the refusal fail-safe, ends KILLED on KILL with no crash, and after a failed archive neither removes the tree nor archives again; the rerun opens a new pull request; a second trigger, spent free rebases, a RETRY grant and an absent marker route as today; both sides of the marker replay; epic_status carries reruns and each node's compiled edges, a real epic_status document renders US2's shape line and rerun token, and older payloads decode to the defaults.
      decision: spec.md FR-014 to FR-018; docs/decisions.md D-086
    - path: tests/test_127_us2_both_surfaces_print_the_housekeeping.py
      status: existing
      disposition: replace
      assertion: test_an_epic_with_no_terminal_node_renders_todays_bytes gains exactly the shape line render_status prints after the epic line, now that NodeStatus carries both edge keys; every other byte and every other test in the module is unchanged.
      decision: spec.md FR-009, FR-018; docs/decisions.md D-086
    - path: tests/test_ergane_status.py
      status: existing
      disposition: preserve
      assertion: The floor status still renders every epic through render_status, now with the shape line, and its assertions hold.
      decision: spec.md FR-018
    - path: tests/test_moved_base_is_not_charged.py
      status: existing
      disposition: preserve
      assertion: 069-US1's free rebase, its bound, its control and its classification are unchanged for every route the rerun does not take.
      decision: spec.md FR-017
    - path: tests/test_258_us1_ejection_is_noticed.py
      status: existing
      disposition: preserve
      assertion: Queue ejections are still noticed and routed.
      decision: spec.md FR-017
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: The interpreter's scripted world and every test on it behave as before.
      decision: spec.md FR-017
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Recorded payloads still decode.
      decision: spec.md FR-018
    - path: tests/test_landing_poller_failure_is_visible.py
      status: existing
      disposition: preserve
      assertion: The landing poll's failure handling is unchanged.
      decision: spec.md FR-017
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: No dispatch path has unmet dependencies and no credential leaks.
      decision: spec.md FR-015
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A node never rerun reads its whole ladder, opens its landing with zero free rebases and snapshots criteria as today.
    - Every history recorded without collision-rerun-v1 replays to the same commands.
    - The charged recovery, the debugger cycle and escalation are unchanged wherever the rerun does not apply.
    checks:
      development:
      - uv run pytest -q tests/test_272_us4_collision_reruns_the_node.py tests/test_moved_base_is_not_charged.py tests/test_258_us1_ejection_is_noticed.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_landing_poller_failure_is_visible.py tests/test_workgraph_sweep.py tests/test_127_us2_both_surfaces_print_the_housekeeping.py tests/test_ergane_status.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; workflow code, so an epic reruns colliding nodes only once it starts on a worker deployed at or past the landing commit, on Bryan''s word. Never roll a worker back below this landing while an epic whose history carries collision-rerun-v1 is open.'
    writes:
    - factory/workgraph/workflow.py
    - factory/workgraph/models.py
    - factory/mergequeue/models.py
    - tests/test_272_us4_collision_reruns_the_node.py
    - tests/test_interpreter.py
    - tests/test_127_us2_both_surfaces_print_the_housekeeping.py
    - specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/models.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US1
      disposition: concurrent
      reason: US4 adds six defaulted fields at the end of NodeRecord and US1 adds two at the end of WorkNode, about 140 lines apart; both declare concurrent_with, and a collision is a clean sync under 069's free rebase.
    - path: factory/workgraph/workflow.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US5
      disposition: concurrent
      reason: US4 changes _run_recovery, _land, the ladder reads and epic_status, and US5 adds one keyword argument to the CheckOutputInput construction and to each build_attempt_prompt call; both declare concurrent_with, and a collision is settled by 069's free rebase.
    open_questions: []
  US5:
    tests:
    - path: tests/test_272_us5_contract_files_are_frozen.py
      status: new
      disposition: add
      assertion: frozen_contract_files gives every story that waits on a contract's merge, directly or transitively, each path consumed from that contract with its story key, and gives the contract, unrelated stories and graphs without a contract nothing; check_output refuses a diff changing a frozen file with a hygiene violation naming the contract and the operator-question route, passes other diffs, and is unchanged without frozen files; the prompt carries the frozen-file section only when there are frozen files and is otherwise byte-identical; the scripted world sends a consumer's frozen files on its CheckOutputInput and both activity checks receive them; a retry quotes the refusal; an old payload decodes to no frozen files, and an old history replays.
      decision: spec.md FR-022 to FR-024; docs/decisions.md D-086
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: Every existing output check, hygiene rule, dispatched-spec refusal and size check is unchanged when no frozen files are passed.
      decision: spec.md FR-023
    - path: tests/test_prompt_assembly.py
      status: existing
      disposition: preserve
      assertion: Every prompt assembled without frozen files is byte-for-byte as before.
      decision: spec.md FR-024
    - path: tests/test_operator_question.py
      status: existing
      disposition: preserve
      assertion: The operator-question marker is detected and classified as before.
      decision: spec.md FR-023
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: The interpreter's scripted world and every test on it behave as before.
      decision: spec.md FR-023
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Recorded payloads still decode.
      decision: spec.md FR-023
    - path: tests/test_258_us1_ejection_is_noticed.py
      status: existing
      disposition: preserve
      assertion: Its replay pattern, which this story reuses, still replays both sides.
      decision: spec.md FR-023
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: No dispatch path has unmet dependencies and no credential leaks.
      decision: spec.md FR-023
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A node with no frozen files is verified and prompted exactly as before.
    - Every history recorded before this story replays to the same commands.
    - The operator-question route and the hygiene refusal listing are unchanged; the freeze uses both as they are.
    checks:
      development:
      - uv run pytest -q tests/test_272_us5_contract_files_are_frozen.py tests/test_diffcheck.py tests/test_prompt_assembly.py tests/test_operator_question.py tests/test_interpreter.py tests/test_temporal_payload_shape.py tests/test_258_us1_ejection_is_noticed.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; workflow and activity code, so a contract''s files are frozen only for an epic that starts on a worker deployed at or past the landing commit, on Bryan''s word. No graph carries a contract story until a spec opts in under US1.'
    writes:
    - factory/workgraph/contract.py
    - factory/verify/diffcheck.py
    - factory/activities/verify_activities.py
    - factory/workgraph/prompt.py
    - factory/workgraph/workflow.py
    - tests/test_272_us5_contract_files_are_frozen.py
    - specs/272-a-work-graph-fans-out-unless-an-edge-carries-something/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 272-a-work-graph-fans-out-unless-an-edge-carries-something
      other_story: US4
      disposition: concurrent
      reason: US5 adds one keyword argument to the CheckOutputInput construction and to each build_attempt_prompt call, and US4 changes _run_recovery, _land, the ladder reads and epic_status; both declare concurrent_with, and a collision is settled by 069's free rebase.
    open_questions: []
```
