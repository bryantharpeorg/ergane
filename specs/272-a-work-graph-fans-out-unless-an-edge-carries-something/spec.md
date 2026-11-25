---
state: landed
depends_on_landed: []
---

# A work graph fans out unless an edge carries something

## Scope and authority

Bryan asked for this draft on 2026-11-23: a spec that makes the breakdown of a
spec into a story graph favor parallel fan-out. It builds on 007 (parallel
dispatch), 069 (free rebase and requeue, slice-contention edges, the
`concurrent_with` waiver) and 258 (a merge-queue ejection is noticed). It does
not duplicate them. He asked for four things:

1. A contract story, which lands interfaces, types and stubs so other stories
   can build against them in parallel.
2. Every dependency edge names the artifact the dependent consumes, or the
   stories are left parallel.
3. 069's same-file ordering edges are off by default. A collision is found
   after the fact by 069's free rebase and 258's ejection reading, and only the
   colliding node is thrown away and rerun on the new landing-branch head.
4. Each graph's width and longest chain are reported, so a narrow graph is
   visible before dispatch and during a build.

The Operator proposed a default for each, and Bryan answered "agree with all
of your defaults". The defaults were:
- the rerun happens only when 069's free rebase fails or is rejected again;
  it keeps the old branch under an archive ref and is free within 069's
  bound;
- the inference is off unless a repository turns it on in `ergane.yaml`, and
  it still runs as a warning;
- every edge carries `consumes`, naming an artifact the parent's task slice
  names, and an edge without one is refused;
- a `kind: contract` story's consumers use a merge-edge;
- width and longest chain are reported by `spec validate`, `spec derive` and
  `build status`, as a report only;
- about three stories, the spec following its own rule.

**Where this draft departs from those defaults.** Bryan confirmed all five
on 2026-11-23 ("Confirm all five"), after reading them in this list:
1. **The rule is opt-in per spec, not mandatory.** On 2026-11-23, seventy
   specs had not landed. Forty-six of them declare edges, and thirteen of
   those are `ready`. A mandatory rule would refuse every one. Both scaffolds
   opt new specs in.
2. **A pass-edge is refused, even with a name.** It puts none of the
   predecessor's code in the dependent's base, so any name it carried would
   be false.
3. **A contract story is consumed only by symbol.** A contract lands named
   interfaces, not whole files.
4. **Four stories, and this spec has no contract story of its own.** The
   rerun is too large to share a story with the inference change. A contract
   story here would have to use a grammar the factory building this spec does
   not have yet.
5. **An unreadable manifest refuses where it matters.** When the target's
   manifest cannot be read and two slices overlap, derivation and validation
   refuse, naming the manifest, as constitution IX requires. They do not fall
   back to advice.

D-086 lands with this spec's pull request. It records the change to 069's
FR-007, which made the ordering edges mandatory. 271 and D-084 belong to the
open pull request #920, and D-085 landed with #923.

**Four additions, 2026-11-24.** Bryan brought a second prompt for wider
fan-out and asked which of its parts belong here. The Operator proposed four,
and Bryan answered "Ok yes":
1. **A spec may declare its own mode.** `slice_contention` in a spec's
   frontmatter wins over the target's manifest for that spec (US3).
2. **The shape states a fan-out ratio and a contract hint.** `spec validate`
   names a file that three or more stories name and wait on each other over,
   where a contract story would cut the longest chain by two or more stories
   (US2). The hint is advice. Nothing adds a story.
3. **Whoever writes a Work Graph is told not to add an edge for caution.**
   Both scaffolds (US1) and the refine-spec skill (US3) say so.
4. **A contract story's files are frozen for every story that builds on it**
   (US5). A change to one is asked as an operator question, and an attempt
   that edits one anyway is refused.

US5 makes five stories. This spec still has no contract story of its own.
The prompt's other parts are out of scope, and Out of scope says why: three
strictness levels, a contract story added automatically, a contract the
planner writes, stacking consumers on an unmerged contract, and a lighter gate
for an interface-only contract.

## What happened

**Nothing asks an author why an edge exists.** The grammar accepts any edge
between declared stories. An author who orders two stories "to be safe" turns
a fan-out into a chain, and no output says so. Counted on 2026-11-23 across
the 243 other specs in this tree: authors wrote 396 merge-edges and 20
pass-edges, and none of them says what it carries.

**A pass-edge delivers nothing.** A `depends_on` edge unlocks when the
predecessor is verified. It does not put the predecessor's code in the
dependent's base: the dependent's worktree is cut from the landing branch's
fetched head, and the predecessor has not merged yet (`CONTEXT.md`,
**Pass-edge**). So a dependent that waits on a pass-edge gets nothing from it
except a later start. An edge that carries an artifact has to be a merge-edge.

**The ordering edges 069 infers are a pessimistic lock.** Two stories whose
task slices name one file are ordered before either dispatches. The
inference is deliberately quiet (`factory/workgraph/contention.py`), but a
file named in two slices is not a collision. Two stories can edit different
functions of one file and merge cleanly. Since 069, a collision that does
happen is cheap: a rejection classified `BASE_MOVED` gets a free rebase and
requeue (069-US1), and since 258 a merge-group failure is seen. The ordering
edge pays the cost of a collision up front, every time, to avoid one that may
not happen.

**What 069's free path cannot settle is still charged.** A moved base whose
sync conflicts falls to the charged conflicted-sync recovery, where the
debugger reconciles the node's work with what landed (`_run_recovery`,
`factory/workgraph/workflow.py`). A tree that a free rebase requeued and the
queue then rejects for its own checks takes the charged clean-sync recovery.
Both spend a recovery cycle and an attempt, and both work on a merge of two
trees. A fresh attempt on the new head starts from the code that landed.

**Width is not reported anywhere.** `ergane spec validate` reports what is
wrong with a graph. Nothing reports how wide it is. The observability bundle's
"DAG critical path" is a duration measured after a run
(`factory/observability/bundle.py`). That is a different fact.

**A chain over one file is not named either.** Width says how narrow a graph
is, not why. When three or more stories name one file and wait on each other
in a line, their edges may be carrying that file's interfaces, which one small
contract story could land first. Nothing points that out.

**Nothing keeps a contract fixed.** A story that lands interfaces for others
to build against is only useful while those interfaces hold. A consumer whose
attempt edits them moves the ground under every sibling building in parallel,
and nothing says so. The sibling finds out at its own landing.

## User Scenarios & Testing

### User Story 1 - An edge names what it carries, and a contract story is one (Priority: P1)

As an Operator refining a spec, I want every edge to name the artifact the
dependent consumes, and I want a contract story that lands what its consumers
build against. Then a graph is ordered only where code actually flows, and
everything else fans out.

**Independent Test**: Derive graphs through the real `derive_workgraph` with
and without `tasks_text`: specs that opt in and specs that do not, named and
unnamed edges, pass-edges, contract stories and artifacts the parent's slice
does not name. Read the compiled nodes and the rejections. Scaffold a spec and
derive it.

**Acceptance Scenarios**:

1. **Given** a spec whose Work Graph has no `consumes` and no `kind` key on any declaration, **When** it is derived, with and without `tasks_text`, **Then** the graph is exactly the graph derived before this spec, the `consumes` and `kind` of every node are at their defaults, and no rejection is added. Every such spec in this repository proves it.
2. **Given** an opted-in spec where `US2` declares `depends_on_merged: [US1]` and `consumes: {US1: [factory/x.py::Widget]}`, and `US1` declares `consumes: {}`, **When** it is derived, **Then** it compiles, `us2`'s node carries `consumes == {"us1": ["factory/x.py::Widget"]}`, and `us1`'s carries `{}`.
3. **Given** an opted-in spec where `US2` declares `depends_on_merged: [US1]` and no `consumes` entry for `US1`, **When** it is derived, **Then** derivation is refused with rule `edge_unnamed` on `US2`. The message names `US1` and both ways out: name what `US2` consumes from `US1`, or remove the edge so the two run in parallel.
4. **Given** an opted-in spec where `US2` declares `depends_on: [US1]`, a pass-edge, with or without a `consumes` entry for `US1`, **When** it is derived, **Then** derivation is refused with rule `pass_edge` on `US2`. The message says that a pass-edge puts none of `US1`'s code in `US2`'s base, and names `depends_on_merged` with `consumes`, or no edge.
5. **Given** a spec where `US2` declares `consumes` and `US3` does not, **When** it is derived, **Then** derivation is refused with rule `consumes` on `US3`. A spec names what its edges carry on every declaration or on none.
6. **Given** `consumes` that is not a mapping, maps to an empty list, holds a non-string or empty artifact, names a story that is not one of the declaration's merge-edges, or names an artifact whose path `named_files` does not read as exactly that one file (`Dockerfile`, `./x.py`, `docs/`), **When** it is derived, **Then** each is refused by name with rule `consumes`, and nothing is emitted.
7. **Given** an opted-in spec derived with `tasks_text`, where `US2` consumes `factory/x.py::Widget` from `US1`, **When** `US1`'s task slice does not name `factory/x.py`, or names it but does not contain `Widget`, **Then** derivation is refused with rule `consumes_unwritten` on `US2`, naming `US1`, the path and the symbol. **And** when `US1`'s slice names both, it compiles. **And** derived without `tasks_text`, the same spec compiles.
8. **Given** a declaration carrying `kind: contract`, **When** no other declaration consumes from it, or a story consumes a path from it without a `::` symbol, **Then** derivation is refused with rule `contract`. **And** a `kind` with any other value is refused with rule `kind`. **And** a contract story consumed only by symbol compiles, its node carrying `kind == "contract"`.
9. **Given** a `workgraph.json` written before this spec, **When** it is loaded as a `WorkGraph`, **Then** it loads unchanged, with every node's `consumes` empty and `kind` `None`.
10. **Given** `ergane spec new` and `ergane doctor`'s promotion scaffold, **When** each writes a spec, **Then** every story's declaration in its Work Graph carries `consumes: {}`, the line after the `## Work Graph` heading's blank line is the sentence "Leave stories parallel unless one consumes what another lands, and name it in `consumes`. A file two stories share is no reason to order them (D-086).", and the scaffold derives.
11. **Given** `docs/architecture.md` § 3.1 and `CONTEXT.md`, **When** they are read, **Then** § 3.1 states the opt-in, the merge-edge rule, the contract story, and that a contract story's files are frozen for the stories that build on it, and names D-086. **And** `CONTEXT.md` defines **Consumed artifact**, **Contract story** and **Rerun**, in the shape of its other entries.

---

### User Story 2 - A graph's width and longest chain are stated (Priority: P2)

As an Operator, I want `spec validate`, `spec derive` and `build status` to
state how many stories a graph can run at once and how long its longest chain
is. Then a graph that serializes without reason is visible before I dispatch
it, and so is a chain over one file that a contract story would shorten.
During a build, I also want `build status` to say which nodes US4 reran,
because a node that was landing is suddenly running again.

**Independent Test**: Compute the shape of known graphs through
`graph_shape`. Then run `ergane spec validate`, `spec derive` and
`build status`'s renderer over fixture specs and status documents, and read
the output.

**Acceptance Scenarios**:

1. **Given** graphs of known shape, **When** `graph_shape` reads each, **Then** it returns the story count, the width and the longest chain: five independent stories give width 5 and a chain of one; a five-story chain gives width 1 and the five stories in order; one root with four merge-edge dependents gives width 4 and a chain of two, the root first. Both edge kinds count, and so do inferred edges.
2. **Given** a graph where the largest set of mutually unconnected stories is wider than any level of a layering by depth or by height, **When** `graph_shape` reads it, **Then** the width is that set's size. **And** over every acyclic graph of up to seven stories drawn by a seeded generator, the width equals a brute-force search's.
3. **Given** two longest chains of equal length, **When** `graph_shape` reads the graph, **Then** it returns the chain whose stories come first in declaration order, the same answer on every run.
4. **Given** a spec whose graph compiles, **When** `ergane spec validate --json` runs, **Then** the document carries a `shape` object with `stories`, `width`, `longest_chain` (story keys), `fan_out` and `contract_hints` after `information`. The human output prints one stdout line, `<spec.md path>: shape — N stories, width W, longest chain L (USa → USb), fan-out F`, and one more line per contract hint. Neither is a finding, and the verdict is unchanged.
5. **Given** a spec whose graph does not compile, **When** `ergane spec validate` runs, **Then** there is no `shape` key and no shape line.
6. **Given** `ergane spec derive` without `--json`, **When** the graph compiles, **Then** stderr carries one line, `ergane spec derive — shape: N stories, width W, longest chain L (...)`, beside the inferred-edge lines.
7. **Given** an `epic_status` document whose nodes carry `depends_on` and `depends_on_merged`, which US4 adds to the query, **When** `build status` renders it, **Then** a `shape` line follows the epic's line and states the same three facts over the nodes the document holds. **And** a document whose nodes lack those keys, as every document from a worker without US4 does, renders exactly as before, with no shape line.
8. **Given** an `epic_status` document where a node carries `reruns: 1`, **When** `build status` renders it, **Then** that node's line carries `rerun 1`. **And** a node with `reruns: 0`, or with no `reruns` key, renders exactly as before.
9. **Given** graphs of known shape, **When** `graph_shape` reads each, **Then** `fan_out` is the story count divided by the longest chain's length, rounded to two places: five independent stories give 5.0, a five-story chain gives 1.0, and one root with four merge-edge dependents gives 2.5.
10. **Given** a spec whose `US1` to `US4` each wait on the previous story's merge, and whose four task slices each name `factory/x.py`, **When** `graph_shape` reads it with `tasks_text`, **Then** it returns one contract hint naming `factory/x.py`, the four stories in declaration order, a longest chain of 4 now and 2 with a contract. **And** `spec validate` prints `<spec.md path>: contract hint — US1, US2, US3, US4 all name factory/x.py and wait on each other in a chain of 4; one contract story for it would make the longest chain 2`.
11. **Given** three such stories in a chain, four stories that name one file and declare no edges, four stories ordered only by edges 069 inferred, or slices that share only the spec's own `spec.md`, `plan.md` and `tasks.md`, **When** `graph_shape` reads each with `tasks_text`, **Then** `contract_hints` is empty. **And** read without `tasks_text`, every graph's `contract_hints` is empty.

---

### User Story 3 - Slice contention advises unless a repository asks it to order (Priority: P2)

As an Operator, I want 069's same-file inference to report the overlaps it
finds without adding edges, unless the spec or the target repository's
manifest asks for the edges. Then stories that might collide run in parallel,
and the collision, if it happens, is handled after the fact by 069's free
rebase and US4's rerun. A spec I judge risky can still ask for the edges.

**Independent Test**: Derive and validate a spec whose two independent stories
name one file, against target repositories whose `ergane.yaml` declares
`slice_contention: order`, `slice_contention: advise`, and nothing, and with
the spec's frontmatter declaring each mode and nothing. Read the compiled
edges, the advisories and the stderr lines. Run the manifest parser and the
roadmap's frontmatter grammar over each spelling.

**Acceptance Scenarios**:

1. **Given** a v2 manifest declaring `slice_contention: order`, `slice_contention: advise`, or no `slice_contention`, **When** it is parsed, **Then** `FactoryConfig.slice_contention` is `order`, `advise` and `advise`. **And** any other value is refused with a `FactoryConfigError` naming the key and both values. **And** a v1 manifest declaring the key is refused as an unknown key.
2. **Given** a target whose manifest declares no `slice_contention`, and a spec whose `US1` and `US3` slices name one file, **When** `ergane spec derive` runs, **Then** the compiled graph has no inferred edge, `us3`'s `depends_on_merged` is as declared, and stderr names the overlap as not ordered, with both stories and the file.
3. **Given** the same target and spec, **When** `ergane spec validate` runs, **Then** it reports one `slice_contention` advisory naming `US1`, `US3` and the file, and saying the overlap is not ordered because the manifest asks only for advice.
4. **Given** a spec whose overlap 069 refuses because the ordering edge would close a cycle, **When** it is derived and validated under `advise`, **Then** derivation succeeds and validation reports the overlap as a `slice_contention` advisory naming both stories and the file.
5. **Given** a target whose manifest declares `slice_contention: order`, **When** the same specs are derived and validated, **Then** the edges, refusals and advisories are exactly 069's.
6. **Given** a pair waived by `concurrent_with` under `advise`, **When** the spec is validated, **Then** no advisory names that pair.
7. **Given** `derive_delta` and the roadmap's derivation from a target clone, **When** each compiles a graph, **Then** each passes the target's declared mode, so a remainder graph is ordered exactly as a fresh one is.
8. **Given** a target whose manifest cannot be read, **When** `spec derive`, `spec validate` or the roadmap's derivation runs over the overlapping pair, **Then** it refuses, naming the manifest path it tried and the pair: whether to order them is the manifest's declaration, and it is missing. **And** over a spec with no overlap, the mode decides nothing, and nothing is added to any output.
9. **Given** `derive_workgraph` called directly with `tasks_text` and no mode, **When** it compiles, **Then** it orders as 069 does. The library default is unchanged, and only callers that read a manifest change.
10. **Given** the refine-spec skill's `shared-decision-write` fixture, **When** it is validated against a target that declares no `slice_contention`, **Then** its `merge_order` entry is satisfied by the merge-edge the fixture now declares. **And** the skill's `SKILL.md` and `references/review-record.md` say that inferred edges exist only where the target declares `slice_contention: order`, and that a shared write is otherwise ordered by a declared `depends_on_merged`. **And** `SKILL.md` says not to add an edge for caution: two stories that only share a file stay parallel.
11. **Given** a spec whose frontmatter declares `slice_contention: order` and a target whose manifest declares no `slice_contention`, **When** it is derived and validated, **Then** the edges and advisories are exactly 069's. **And** a spec whose frontmatter declares `slice_contention: advise`, against a target whose manifest declares `order`, is advised. **And** each stderr line and advisory names the spec's frontmatter as where the mode was declared.
12. **Given** a spec whose frontmatter declares `slice_contention` and a target whose manifest cannot be read, **When** `spec derive`, `spec validate` and the roadmap's derivation run over an overlapping pair, **Then** none of them refuses, because the spec's declaration decides.
13. **Given** a spec whose frontmatter declares `slice_contention: sometimes`, **When** the roadmap grammar reads it, **Then** it is refused with rule `unknown_key`, naming the key, the value and both allowed values. **And** a refusal for an unknown key names the grammar as `'state', 'depends_on_landed', 'fixes', 'slice_contention'`.

---

### User Story 4 - A collision the free rebase cannot settle reruns only that node on the new head (Priority: P1)

As an Operator, when a node's landing collides with a sibling that landed
first and 069's free rebase cannot settle it, I want the factory to set that
node's work aside and rerun the node from its ladder's first rung on the
landing branch's current head. The rerun should not charge the node's budgets,
and it should not touch any other node.

**Independent Test**: Drive the interpreter's scripted world through two
cases, each with the free path open and with it spent, and with the patch
marker present and absent: a landing rejected `BASE_MOVED` whose sync
conflicts, and a free-rebased tree rejected again `NODE_CODE`. Read the
activity calls, the node's record, the ladder's reading and `epic_status`.
Replay a recorded history of each case on both sides of the marker.

**Acceptance Scenarios**:

1. **Given** an ENQUEUED landing rejected `BASE_MOVED` with free rebases left, and a sync that conflicts, **When** the node recovers with the `collision-rerun-v1` marker present, **Then** no conflicted-sync recovery runs. `archive_and_clear_remote_branch` runs for the node, then `prepare_worktree` makes a fresh worktree on the landing branch's head at that moment, and the node's ladder runs again from its first rung.
2. **Given** a landing whose last requeue was a free rebase, **When** the requeued tree is rejected `NODE_CODE`, **Then** the node is set aside and rerun as in scenario 1, instead of taking the charged clean-sync recovery. **And** a landing whose last requeue was charged, rejected `NODE_CODE`, takes today's route.
3. **Given** a rerun, **When** the ladder decides its first attempt, **Then** it reads only the rerun's own attempts and escalations, so it sees an empty history. **And** `recovery_cycles` is 0 on the landing the rerun opens. **And** `free_rebases` on that landing is one more than the set-aside landing had.
4. **Given** a rerun, **When** its attempts run, **Then** the attempt number and launch ordinal keep counting up from the set-aside run, so no key alias, ledger row or salvage ref is reused. **And** the rerun is verified against the criteria the node snapshotted at first dispatch, not a fresh snapshot.
5. **Given** a node set aside, **When** the discard runs, **Then** every commit the node's branch held, including the conflicted sync's uncommitted state, is reachable from its archive ref. The remote node head is retired, and no other node's worktree, branch, landing or record changes.
6. **Given** a discard whose report says the remote head was left in place, an archive that is refused, a fresh worktree that cannot be made, or a fresh worktree whose `spec.md` no longer matches the node's first criteria snapshot, **When** the node recovers, **Then** it escalates through the existing escalation child, naming what failed and offering only `KILL` and `KILL_EPIC`, because by then the tree is gone or no longer trusted. **And** an answer it did not offer raises the same page again, rather than another recovery, and at the refusal fail-safe the node ends KILLED. **And** after a refused archive, `KILL` ends the node without archiving again and without removing the tree, with the branch and the tree named in the housekeeping report. No attempt starts.
7. **Given** a node already rerun once, or a landing whose free rebases are spent, **When** either trigger occurs, **Then** the routing is exactly today's: the charged recovery, then escalation.
8. **Given** an operator's `RETRY` grant, **When** the granted cycle runs, **Then** it is today's charged cycle, never a rerun.
9. **Given** a history recorded without the `collision-rerun-v1` marker, **When** it replays through either trigger, **Then** it takes today's route, and a history recorded with the marker replays on the new code without nondeterminism.
10. **Given** a rerun node, **When** `epic_status` is read, **Then** the node carries `reruns: 1`, and every other node carries `reruns: 0`. **And** every node carries its `depends_on` and `depends_on_merged`, as compiled.

---

### User Story 5 - A contract story's files are frozen for every story that builds on it (Priority: P2)

As an Operator, when a spec has a contract story, I want every story that
builds on it told which files it may not change, and an attempt that changes
one refused. Then no sibling building in parallel is surprised by a moved
interface, and a change the contract needs comes back to me as a question.

**Independent Test**: Read frozen files from built graphs through
`frozen_contract_files`. Run `check_output` over scratch worktrees whose diffs
do and do not touch a frozen file. Assemble attempt prompts with and without
frozen files. Drive the interpreter's scripted world through one consumer's
dispatch and verification, and read the prompt and the `CheckOutputInput` it
sent.

**Acceptance Scenarios**:

1. **Given** an opted-in graph where `US1` is `kind: contract`, `US2` consumes `factory/x.py::Widget` and `factory/y.py::Gadget` from it, and `US3` waits on `US2`'s merge, **When** `frozen_contract_files` reads it, **Then** `us2` and `us3` each get `factory/x.py` and `factory/y.py`, each owned by `US1`, and `us1` gets none. **And** a story that does not wait on `US1`'s merge, directly or through others, gets none.
2. **Given** an opted-in graph with no contract story, or a graph that has not opted in, **When** `frozen_contract_files` reads it, **Then** every node gets none.
3. **Given** a frozen file and a worktree whose diff changes it, **When** `check_output` runs for a diff scope, **Then** it does not pass, and it carries one hygiene violation on that path whose rule names the contract story and `## OPERATOR QUESTION`. **And** a diff that changes only other files gets no such violation. **And** with no frozen files, the result is exactly today's.
4. **Given** a node with frozen files, **When** its attempt prompt is assembled, **Then** it carries a section that lists each frozen file with its contract story, says to build against them and not edit them, and says to ask under `## OPERATOR QUESTION` if one must change. **And** a node with none assembles byte-for-byte as before.
5. **Given** a consumer node in the scripted world, **When** it is dispatched and verified, **Then** its first attempt's prompt carries the frozen-file section, and the `CheckOutputInput` the workflow sends for it carries its frozen files. **And** the `check_output` activity passes them to both of its `diffcheck.check_output` calls. **And** a node in a graph with no contract story receives exactly today's prompt and sends exactly today's input.
6. **Given** an attempt refused for a frozen file, **When** the next attempt's prompt is assembled, **Then** the existing hygiene listing quotes the path and the rule.
7. **Given** a `CheckOutputInput` payload recorded before this story, **When** it is decoded, **Then** its frozen files are empty. **And** a history recorded before this story replays on the new code without nondeterminism.

---

### Edge Cases

- **A contract story nobody consumes.** Refused (US1-S8): a contract exists to
  be built against.
- **An artifact the parent's slice names in prose only.** It passes
  `consumes_unwritten`. The check is that the parent's slice names it, the same
  tree-blind reading 069's `named_files` does. Whether the parent's diff lands
  it is the parent's judge's question, not derivation's.
- **A pass-edge in a spec that has not opted in.** It compiles as today. A
  legacy spec is not re-read under the new rule. Seventy specs had not landed
  on 2026-11-23. Forty-six of them declare edges, thirteen of those at
  `ready`, and a mandatory rule would refuse every one of them.
- **Two consumers of one contract that also name one file.** Under `advise`
  they run in parallel and the second to land is absorbed by 069's rebase or
  US4's rerun. Under `order` they are ordered as 069 orders them.
- **A sibling lands during a rerun.** The rerun's landing is a new landing, and
  069's free path applies to it, carrying the count already spent.
- **A node set aside while its dependents wait on its merge.** They keep
  waiting. Its merge is still in the future.
- **A collision inside one merge group, before the sibling merges.** The
  ejected node's observed base still equals its enqueued base, so 069
  classifies the rejection `NODE_CODE`. It is charged as today, and no rerun
  runs. The rerun covers collisions with what has landed. Under advice this
  race grows more common, and what it costs is US4's success criterion to
  measure.
- **Opting in a spec some of whose stories have landed.** A story's landed
  fingerprint covers its whole declaration, so adding `consumes` to it
  reopens it for a delta rebuild. Opt in only specs none of whose stories
  have landed.
- **A rerun costs a fresh ladder.** A charged debugger cycle costs one
  attempt. A rerun can cost a whole ladder, in exchange for a tree built on
  the code that landed. Nothing yet measures which is cheaper.
- **A node set aside after a pass-edge dependent has started.** The dependent
  keeps running. Under US1 an opted-in spec has no pass-edges, and in a legacy
  spec the dependent never had the node's code in its base.
- **A consumer that needs the contract changed.** It asks under
  `## OPERATOR QUESTION`, and the node parks for the Operator by the route
  that already exists. An attempt that edits a frozen file anyway is refused,
  and the next attempt is shown why, as for any hygiene refusal.
- **A story that does not build on the contract edits its file.** Nothing
  freezes it. Its landing collides or it does not, and 069's rebase or US4's
  rerun settles it.
- **A frozen file named in a consumer's own task slice.** Derivation does not
  refuse it, because a slice names the files a story reads as well as the
  files it writes. US5 reads the diff.
- **A contract hint that is wrong.** The edges among the named stories may
  carry something other than the file's interfaces. The hint is advice. It is
  never a finding, and nothing adds a story.
- **A spec that declares `slice_contention` before the worker runs US3.** The
  roadmap's frontmatter grammar on an older worker refuses the unknown key, and
  the roadmap cannot read the corpus. No spec in this repository declares it
  until every worker runs the landing.

## Functional Requirements

- **FR-001**: A Work Graph declaration MAY carry `consumes`: a mapping from a story id to a non-empty list of consumed artifacts. A consumed artifact is a file path that `named_files` reads as exactly that one file, optionally followed by `::` and a symbol. Any other shape MUST be refused by name with rule `consumes`.
- **FR-002**: A spec in which any declaration carries `consumes` or `kind` is opted in. In an opted-in spec, every declaration MUST carry `consumes` (`{}` for none), every edge MUST be a `depends_on_merged` edge with a `consumes` entry for its target, and every `consumes` key MUST name one of the declaration's `depends_on_merged` edges. A `depends_on` edge MUST be refused with rule `pass_edge`. An edge with no entry MUST be refused with rule `edge_unnamed`. Each refusal names both ways out. A spec with neither key on any declaration MUST compile exactly as before this spec.
- **FR-003**: When `tasks_text` is supplied, each consumed artifact's path MUST be a file the parent's task slice names, as `factory.workgraph.contention.named_files` reads it, and its symbol, when given, MUST occur in that slice's text. Otherwise derivation MUST be refused with rule `consumes_unwritten`.
- **FR-004**: A declaration MAY carry `kind: contract`, and no other value. A contract story MUST be consumed by at least one story, and every artifact consumed from it MUST name a symbol. Otherwise derivation MUST be refused with rule `contract` (or `kind` for a value).
- **FR-005**: `WorkNode` MUST carry `consumes` (story ids lowercased) and `kind`, both with defaults, so a graph or `workgraph.json` without them is unchanged.
- **FR-006**: Both spec scaffolds MUST write `consumes: {}` on every story, and MUST open the `## Work Graph` section with the sentence telling the author to leave stories parallel unless one consumes what another lands. `docs/architecture.md` § 3.1 MUST describe the opt-in, the merge-edge rule, the contract story and its frozen files, naming D-086. `CONTEXT.md` MUST define **Consumed artifact**, **Contract story** and **Rerun**.
- **FR-007**: `graph_shape(graph)` MUST return the story count, the width and the longest chain of a compiled graph. Width is the size of the largest set of stories no two of which are joined by a path of edges of either kind. The longest chain is a longest such path's stories in order, with ties broken by declaration order. Inferred edges count.
- **FR-008**: `ergane spec validate` MUST report a compiled graph's shape: a `shape` object after `information` in `--json`, carrying the fan-out and the contract hints, and in human output one stdout line plus one line per contract hint. It MUST NOT be a finding and MUST NOT change the verdict, and it is absent when the graph did not compile.
- **FR-009**: `ergane spec derive` MUST print the shape on stderr outside `--json`. `ergane build status` MUST print a shape line after the epic's line when the status document's nodes carry their edges, and MUST put `rerun N` on the line of a node whose `reruns` is N ≥ 1. A document without those keys MUST render exactly as before.
- **FR-010**: A v2 manifest MAY declare `slice_contention: order` or `slice_contention: advise`. Absent means `advise`. Any other value MUST be refused naming the key, and v1 MUST refuse the key as unknown.
- **FR-011**: Under `advise`, derivation MUST add no inferred edge and MUST NOT refuse a contention cycle. `spec validate` MUST report each overlap the inference would have ordered or refused as a `slice_contention` advisory naming both stories and the files, and `spec derive` MUST name each on stderr as not ordered. A `concurrent_with` waiver MUST still silence its pair. The refine-spec skill and its `shared-decision-write` fixture MUST say, and show, that a `merge_order` disposition under advice needs a declared merge-edge, and the skill MUST say not to add an edge for caution.
- **FR-012**: Under `order`, derivation and validation MUST be exactly 069's.
- **FR-013**: `spec derive` (with and without `--delta`), `spec validate` and the roadmap's derivation MUST pass the declared mode: the spec's frontmatter declaration when it has one (FR-021), and otherwise the target manifest's. When the spec declares none, the manifest cannot be read and the inference finds an overlap, each MUST refuse, naming the manifest path and the pair. When it finds none, the mode MUST change nothing. `derive_workgraph`'s own default MUST stay 069's ordering.
- **FR-014**: With the `collision-rerun-v1` marker present, a landing rejected `BASE_MOVED` whose free-path sync conflicts, and a landing whose last requeue was a free rebase and whose tree is then rejected `NODE_CODE`, MUST each set the node aside and rerun it instead of taking the charged recovery. This holds while the landing has free rebases left and the node has not been rerun.
- **FR-015**: Setting a node aside MUST run `archive_and_clear_remote_branch` for it, which commits the worktree's state, archives the branch and retires the remote head. It MUST NOT change any other node. The node MUST escalate in four cases: the archive is refused; its report says the remote head was left in place; the fresh worktree cannot be made; or the fresh worktree's spec no longer proves the first criteria snapshot. It MUST escalate through the existing escalation child, naming what failed and offering only `KILL` and `KILL_EPIC`. An answer it did not offer MUST be refused and the same page raised again, never returned to the scheduler. A node whose archive was refused MUST end without a second archive and without removing a tree the archive did not commit, its branch kept under its live name. It MUST NOT start an attempt.
- **FR-016**: A rerun MUST run the node's ladder from its first rung on a fresh worktree whose base is the landing branch's fetched head. The ladder MUST read only the rerun's own attempts and escalations. Attempt numbers and launch ordinals MUST keep counting up. The criteria MUST be the node's first snapshot. The landing the rerun opens MUST carry the set-aside landing's free rebases plus one, and MUST start with no recovery cycles.
- **FR-017**: A node MUST be rerun at most once. With the node already rerun, the free rebases spent, an operator's `RETRY` grant, or the marker absent, the routing MUST be exactly today's.
- **FR-018**: `epic_status` MUST carry each node's rerun count, defaulting to 0, and its compiled `depends_on` and `depends_on_merged`, defaulting to empty. A payload without them MUST decode to those defaults.
- **FR-019**: `GraphShape` MUST carry `fan_out`: the story count divided by the longest chain's length, rounded to two places, and 0 for a graph with no stories.
- **FR-020**: When `tasks_text` is supplied, the shape MUST carry one contract hint per file that the task slices of three or more stories name, as `slice_files` reads them, leaving out the spec's own three documents. A hint is carried only when this holds: remove the declared edges among those stories, have each of them wait on one new story instead, and the longest chain becomes two or more stories shorter. Inferred edges MUST NOT be removed. A hint MUST name the file, the stories in declaration order, the longest chain's length now and with the contract. A hint MUST NOT be a finding and MUST NOT change the verdict. Without `tasks_text` there are none.
- **FR-021**: A spec's frontmatter MAY declare `slice_contention: order` or `slice_contention: advise`. The spec's declaration MUST decide that spec's mode over the target manifest's, and MUST decide it when the manifest cannot be read. The frontmatter grammar's closed key set MUST gain exactly this one name, and any other value MUST be refused by name, naming both allowed values.
- **FR-022**: `frozen_contract_files(graph, node_id)` MUST return, for a node that waits on a `kind: contract` story's merge, directly or through other stories, every path any story consumes from that contract, each with the contract's story key. Every other node MUST get none.
- **FR-023**: `check_output` MUST refuse a diff-scope attempt whose diff changes one of its frozen files, as a hygiene violation whose rule names the contract story and `## OPERATOR QUESTION`. With no frozen files it MUST be exactly today's. The workflow MUST pass each node's frozen files on its `CheckOutputInput`, the activity MUST pass them to both of its `diffcheck.check_output` calls, and a payload without them MUST decode to none.
- **FR-024**: The attempt prompt of a node with frozen files MUST carry a section naming each file and its contract story, and saying to ask under `## OPERATOR QUESTION` if one must change. A node with none MUST assemble byte-for-byte as before.

## Success Criteria

- **SC-001**: `validate_spec` over this spec's directory states five stories, width 3, longest chain 2 and fan-out 2.5, with no contract hint.
- **SC-002**: Every spec in the tree that has not opted in derives exactly as it did at `b83ac67f`.
- **SC-003**: A scripted collision is set aside and rerun. The pasted run shows the activity order, the ladder's counts before and after, and the new landing's free rebases.
- **SC-004**: After the first epics that run under advice on a worker with US4, the Operator compares the tokens reruns spent against the tokens charged recoveries spent, reading the usage ledger's rows for each rerun node by epic, node and attempt. A rerun's attempts are those after the attempt number its `rerun` event records. This is a measurement, not a gate, and it is what settles the trade-off named in the edge cases.

## Out of scope

- **Re-reading legacy specs.** A spec that has not opted in compiles as today,
  pass-edges included. No landed or open spec is edited.
- **What a contract story's diff contains.** Whether a contract story landed
  only stubs is its judge's question, read from its scenarios (D-037). No
  check reads its diff.
- **The prompt, beyond US5's frozen files.** No attempt is told it is a
  contract story or what it consumes. Its task slice says what to build. A
  story that builds on a contract is told only which files it may not change.
- **Three strictness levels.** There are two, `order` and `advise`. The
  prompt's middle level, "order only when one story needs something another
  creates", is US1's `consumes`, declared on the edge. Reading "creates" out
  of task prose would break on a rewording, which 069 refused (the module
  docstring of `factory/workgraph/contention.py`).
- **A contract story added automatically.** Derivation compiles the stories a
  spec declares and never writes one. US2's hint tells the author where one
  would help.
- **A contract the planner writes during refinement.** That would put code in
  a spec's pull request, where no judge reads it against scenarios. Bryan has
  not ruled on it.
- **Stacking consumers on an unmerged contract.** Neither edge starts a story
  from another story's unmerged commit. A pass-edge dependent starts from the
  landing branch's head, and a merge-edge dependent waits for the merge
  (`CONTEXT.md`, **Pass-edge** and **Base pin**). Stacking also needs the
  merge queue to land the contract with its first consumer, and a contract
  ejected from the queue invalidates every consumer built on it. That is a
  later spec, after SC-004's measurement.
- **A lighter gate for an interface-only contract.** The factory gate is one
  declared command, which 229 kept whole. Deciding that a diff holds only
  interfaces needs a reading of its content, which this spec leaves to the
  judge. The merge group runs the full suite in any case.
- **The classifier and the debugger.** `rejection_cause` is unchanged, and the
  conflicted-sync recovery is unchanged wherever US4 does not replace it.
- **Any manifest, and any spec's frontmatter.** Ergane's and plate-solver's
  manifests declare nothing new, and no spec in either declares
  `slice_contention`. Each target gets `advise` once the Operator runs this
  spec's landing. Whether either, or any spec, declares `order` is an Operator
  decision.
- **Deploying the change.** US4 and US5 reach an epic only on a worker that
  runs the landing commit, and US3 reaches the roadmap the same way. Deploying it is an
  Operator action on Bryan's word.
- **spec-html.** The rendered page shows what the validator reports. Drawing
  `consumes` on the DAG is a later change.
- **Telling the rerun why.** A rerun's prompt is a first dispatch's prompt.
  Its base already holds the sibling's change, and today's landing-evidence
  section speaks of conflict markers a fresh worktree does not have.
- **A comment on the set-aside pull request.** Retiring the remote head closes
  it on GitHub, the forge seam's one implementation. The archive ref,
  `reruns` and the status line say why. `close_proposal` stays the
  terminated-epic verb 069-US3 made it.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  concurrent_with: [US4]
US2:
  depends_on: []
  implements: [FR-007, FR-008, FR-009, FR-019, FR-020]
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-010, FR-011, FR-012, FR-013, FR-021]
US4:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-014, FR-015, FR-016, FR-017, FR-018]
  concurrent_with: [US1, US5]
US5:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-022, FR-023, FR-024]
  concurrent_with: [US4]
```

The graph is written in today's grammar, because the factory that builds it
does not have US1's yet. Four pairs share files, and two edges carry
behaviour rather than a file:

- US4 waits on US2's merge. US2's `render_status` prints the shape line
  whenever every node carries both edge keys, and US4 is what puts them on
  `NodeStatus`. A test pins `ergane status`'s steady-state bytes from a real
  `NodeStatus`
  (`tests/test_127_us2_both_surfaces_print_the_housekeeping.py`), so
  whichever story landed second would turn it red. US4 lands second, owns
  that one byte change, and proves the shape line end to end. In US1's
  grammar it would read
  `consumes: {US2: [factory/cli/nouns/build.py::render_status]}`. US2 reads
  US4's `reruns` key with a default, so it needs nothing from US4.

- US3 shares `factory/workgraph/derive.py` and `docs/architecture.md` with
  US1, and `factory/spec/composition.py` and `factory/workgraph/cli.py` with
  US2. Its two merge-edges are that contention, written out. 069's inference
  would add them anyway for the epic that builds this spec. They are written
  out because US3 itself turns that inference into advice, and a
  re-validation after US3 lands must still see the edges the Refinement
  Record cites. In US1's grammar they would read
  `consumes: {US1: [factory/workgraph/derive.py], US2: [factory/spec/composition.py]}`.
- US1 and US4 both edit `factory/workgraph/models.py`: US1 edits `WorkNode`
  and US4 edits `NodeRecord`, 140 lines apart. They waive the inference with
  `concurrent_with`. If they collide, 069's free rebase absorbs it. That is
  the bet this spec makes, and it takes the bet on itself first.
- US5 waits on US1's merge. `frozen_contract_files` reads `WorkNode.kind` and
  `WorkNode.consumes`, which US1 adds. In US1's grammar it would read
  `consumes: {US1: [factory/workgraph/models.py::WorkNode]}`.
- US4 and US5 both edit `factory/workgraph/workflow.py`. US5 adds one argument
  to each of the two `CheckOutputInput` constructions and to each
  `build_attempt_prompt` call. US4 changes `_run_recovery`, `_land`, the
  ladder's reads and `epic_status`. They waive the inference with
  `concurrent_with`, on the same bet.

The shape is five stories, width 3, longest chain 2 (US1 → US3), fan-out 2.5.
