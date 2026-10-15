# Implementation Plan: a node cannot move the bar it is measured against

Every `file:line` below was read from `ergane-buildout` at `602a92c` on
2026-09-04 and remapped by content to `b148a3f9` on 2026-10-13 (see the next
section). Do not trust an anchor that has moved; re-read before editing.

## Refinement 2026-10-13: what changed since `602a92c`

Read this first. The design is unchanged. These facts are new:

1. **Anchors.** All 158 `path:line` anchors were remapped by content from
   `602a92c` to `b148a3f9`. The validator went from 118 refusals to none.
   `_symbol_spans` moved to `factory/spec/anchors.py:69` — `_symbol_spans`
   in the 133 split.
2. **A third legitimate class, `artifacts/`.** Since 190, nodes commit their
   evidence as `specs/<feature>/artifacts/us<N>-<name>.md`: sixty files across
   twenty-eight directories, with fifty-seven tasks.md files instructing it.
   The rule (three documents by name) already lets it through. The tests now
   have to prove it (US1-S2, FR-003, T002), or a carve-out implementation
   ships green and refuses every current spec's evidence.
3. **New self-edits since the draft.**
   - 155/us1 `994dcccd` (#453, 2026-09-08) added 54 lines of measurements to
     its own `plan.md`.
   - 174/us1 `57e1077f` (#515) and 174/us2 `fbb34e44` (#517), both on
     2026-09-11, ticked their own `tasks.md` boxes unprompted.

   All three are refused by this rule, on purpose. The tick class is not
   dormant: trap 12 and trap 13's "none since 2026-08-17" is superseded by
   this.
4. **181 proves the spec at dispatch.** Since 2026-09-14 every dispatch runs
   `factory/workgraph/worktree.py:1634` — `prove_spec_revision`. It refuses a
   criteria source outside `target_repo`, and requires the pinned base's
   `spec.md` to hash to the snapshot. Three consequences:
   - US1-S6 (spec outside the target) is no longer reachable from a
     production dispatch. Keep it as the library's defensive answer.
   - FR-006's derivation must use the same relativization
     `prove_spec_revision`'s activity applies
     (`factory/activities/agent_activities.py:481` — `prove_spec_revision`),
     so the two cannot name different directories.
   - At dispatch, the base copy and the snapshot agree. US2's base-ref
     comparison still matters: nothing re-reads the worktree copy after
     dispatch, and drift still hashes only the operator-side path
     (`factory/activities/verify_activities.py:1350` — `_has_drifted`,
     re-read 2026-10-13).
5. **238/us1 `4a1e53a1` (2026-10-06) added its own trio** under D-066's
   finite complete-input grant, which is now spent. Under this rule, that
   diff would be refused. That is the intended answer for any ordinary
   dispatch: the trio lands on the landing branch before dispatch.

## Re-review 2026-10-14 (Operator, before dispatch)

Re-reviewed at `fe68bfd3`. None of this spec's files changed between
`b148a3f9` and `fe68bfd3`: `factory/verify/diffcheck.py`,
`factory/verify/models.py`, `factory/activities/verify_activities.py`,
`tests/test_diff_hygiene.py`, `tests/test_interpreter.py` and
`tests/test_verify_activities.py`. The anchors were carried by `#855`.

`factory/workgraph/workflow.py` did change, but only in landing code (247, 255),
not in `_run_node`, `_verify` or the recording site. `259`'s builder wrote
`specs/259-…/artifacts/us1-evidence.md`, which is exactly the third legitimate
class this plan admits.

Re-reviewed again at `0bbdf8b4` on 2026-10-15, after 257 landed. 257 changed
`factory/activities/verify_activities.py` only in `run_gates` (the gate-slot
wait), plus one import and one constant. It changed `factory/verify/gates.py`,
which this plan does not cite. It did not touch `check_output`,
`record_verification`, `_has_drifted` or the input dataclasses this plan
extends. The 26 anchors into `verify_activities.py` were remapped through that
diff, line for line, and validate reports 0 refusals.

Operator step 0 is done. The residue row was filed on 2026-10-14 as
`verify/a-node-can-still-write-another-specs-criteria-because-137-refuses-only-its-own-dispatched-spec-directory`
(critical, open). It names the write boundary, the other-spec diff that
`7d9f2079` landed, and the judge-prescription remedy as still open after this spec.

## What already exists, and where

**The output check already has the diff's whole path list, and already knows how
to refuse one.** `factory/verify/diffcheck.py:172` — `check_output` reads the
changed paths at `factory/verify/diffcheck.py:232` — `check_output` through
`factory/verify/diffcheck.py:407` — `_changed_paths` (uncommitted *and*
committed, in that order), then asks one question about them at
`factory/verify/diffcheck.py:240` — `check_output`:

```python
    violations = (
        hygiene_violations(worktree, changed) if scope in DIFF_SCOPES else []
    )
```

That list is what decides the verdict at `factory/verify/diffcheck.py:275` —
`check_output` and is kept as evidence at `factory/verify/diffcheck.py:282` —
`check_output`. `factory/verify/diffcheck.py:312` — `hygiene_violations` knows two
rules and no more: the target repository's own ignore rules, and
`factory/verify/diffcheck.py:513` — `_runtime_root_rule`. Neither mentions
`specs/`.

**The pass/fail rule needs no edit at all.**
`factory/verify/diffcheck.py:166` — `decide_passed` is
`return has_diff and not violations and refusal is None`. Appending the new
entries to the same list is therefore the whole verdict change. FR-004.

**The evidence type already carries "which path, and which rule".**
`factory/verify/models.py:551` — `HygieneViolation` is `path` plus `rule`, and its
docstring says *why* `rule` is a quotable string rather than a category: the next
attempt is shown it verbatim. It also enumerates the shapes — "Two shapes occur"
— which is why FR-002 requires that paragraph amended rather than only the code.
The field it lands on is `factory/verify/models.py:692` — `OutputCheck`.

**The workflow's two construction sites, and both are inside one function.**
`factory/workgraph/workflow.py:3595` — `_verify` builds the output check's input
at `factory/workgraph/workflow.py:3595` — `_verify` and the recording input at
`factory/workgraph/workflow.py:3896` — `_verify`. It already holds every half of
both derivations: `request.graph` (used at
`factory/workgraph/workflow.py:3836` — `_verify`), `prepared.path` (used at
`factory/workgraph/workflow.py:3595` — `_verify`) and `prepared.base_ref`, which
it already passes twice — into the output check at
`factory/workgraph/workflow.py:3595` — `_verify` and onto the composed result at
`factory/workgraph/workflow.py:3855` — `_verify`. The dataclasses are
`factory/activities/verify_activities.py:412` — `CheckOutputInput` and
`factory/activities/verify_activities.py:1160` — `RecordVerificationInput`, both
imported into workflow code under `workflow.unsafe.imports_passed_through()` at
`factory/workgraph/workflow.py:196`. Both already carry an optional field added
by an earlier spec with a default that keeps every older payload identical — copy
that shape.

**Everything the derivation needs is on the graph, and it is three strings.**
`factory/workgraph/models.py:255` — `WorkGraph` carries `feature`, `specs_root`
and `target_repo`; its docstring says outright that `specs_root` + `feature`
resolve the spec criteria are snapshotted from (D-023). The operator-side join is
already written once, at `factory/activities/verify_activities.py:248` —
`spec_path`, and the `SPEC_FILENAME` constant is beside it at
`factory/activities/verify_activities.py:164`. The new helper belongs there, as
its sibling: repository-relative directory in, no I/O.

**The two spec copies are two different revisions, and nothing keeps them in
step.** The dispatch snapshot is hashed from the operator's checkout:
`factory/workgraph/workflow.py:2464` — `_run_node` passes `graph.specs_root`, and
the compiled artifact
`specs/126-a-killed-node-leaves-no-ref-to-collide-with/workgraph.json` carries
`"specs_root": "/home/admin/code/ergane/specs"` beside
`"target_repo": "/home/admin/code/ergane"`. The node worktree is cut from
ORIGIN's landing head — `factory/workgraph/worktree.py:430` — `_remote_head`
fetches and resolves `origin/<branch>` — and then pinned for the node's whole
life: `factory/workgraph/worktree.py:443` — `ensure` says "no fetch, no rebase,
no reset". Nothing anywhere in `factory/` writes `SPEC_FILENAME` into a worktree.
Worktrees are placed by `factory/workgraph/worktree.py:370` — `worktree_path`
under the runtime root (`factory/workgraph/worktree.py:376` — `worktree_path`),
never inside the target clone, and `factory/workgraph/worktree.py:337` —
`PreparedWorktree` is what carries the path and the pin into the workflow.

**The pin is already on the row, so US2 needs no new field for it.**
`factory/verify/models.py:1077` — `VerificationResult` carries
`base_ref: str = UNKNOWN_BASE_REF`, and its docstring says the value "comes from
`PreparedWorktree.base_ref` and from nowhere else: re-reading git at
record-writing time gives an answer that can differ from the one the attempt ran
against". That sentence is the reason the drift read takes the base ref off
`request.result` rather than as a third input. The sentinel is
`factory/verify/models.py:937`, documented at `factory/verify/models.py:930`.

**Reading a blob at a ref is already solved, in an activity, with a precedent to
copy.** `factory/activities/agent_activities.py:1366` — `_git_show` is one
function: `worktrees._git(repo, "show", f"{rev}:{path}")`, with a docstring
saying why the worktree module's wrapper is the only git wrapper here.
`factory/workgraph/worktree.py:2092` — `_git` runs one command with a scrubbed
environment and a bounded timeout and raises `WorktreeError` on **any** non-zero
exit — which is why "the file is not at the base ref" and "git is broken" arrive
as the same exception and FR-008 has to say what each means.

**The drift path, end to end.** `factory/verify/criteria.py:480` —
`load_criteria` records `source_path`; `factory/workgraph/workflow.py:3896` —
`_verify` hands it to the activity; `factory/activities/verify_activities.py:1236`
— `record_verification` calls `factory/activities/verify_activities.py:1331` —
`_with_drift`, which delegates at `factory/activities/verify_activities.py:1346` —
`_with_drift` to `factory/activities/verify_activities.py:1350` — `_has_drifted`.
Read `_with_drift`'s docstring before touching it: two of its three sentences are
contracts this spec must preserve (FR-009).

**The test homes exist and both are the obvious ones.** US1's library tests belong
in `tests/test_diff_hygiene.py`, beside
`tests/test_diff_hygiene.py:207` —
`test_the_refusal_names_the_rule_that_refused_each_path` (the shape for FR-002)
and `tests/test_diff_hygiene.py:381` —
`test_an_ordinary_diff_produces_todays_output_check_exactly` (the shape for
FR-005); its one unit test of the new derivation helper (T006) belongs in
`tests/test_verify_activities.py`, which is where that helper's module is tested.
US2's belong in the same module, which already has the whole harness:
`tests/test_verify_activities.py:450` — `record`,
`tests/test_verify_activities.py:467` — `write_criteria_source`, and the four
existing drift tests at `tests/test_verify_activities.py:1238` —
`test_a_spec_edited_under_the_node_is_flagged_as_drift`,
`tests/test_verify_activities.py:1260` — `test_a_spec_that_vanished_is_drift_too`
and `tests/test_verify_activities.py:1276` —
`test_drift_the_caller_already_detected_is_never_cleared`.

**A real repository and a real node worktree are one import away.** That module
already imports `tests/target_repo.py:90` — `git` (at
`tests/test_verify_activities.py:150`) and uses it against a real worktree at
`tests/test_verify_activities.py:996`. `tests/target_repo.py:102` —
`build_target_repo` commits the fixture skeleton on a branch, and
`tests/target_repo.py:131` — `add_worktree` attaches a node worktree to it, "the
shape a node actually gets". US2's tests need exactly that: commit
`specs/<feature>/spec.md` into the repo, attach the worktree, edit the copy inside
it, and pass the repo's head as the base ref. Do not build a bare directory and
call it a worktree — a comparison against a base ref has nothing to read there.

**And both seams already have a recorder in the interpreter suite — one of them
sufficient, one of them not.** `tests/test_interpreter.py:1598` — `check_output`
appends the whole `CheckOutputInput` to `script.output_requests` (declared beside
its siblings at `tests/test_interpreter.py:1011`), and
`tests/test_interpreter.py:4594`, inside
`tests/test_interpreter.py:4571` —
`test_the_diff_the_judge_scores_is_read_by_an_activity`, is the exact assertion to
copy for US1-S5. `tests/test_interpreter.py:1643` — `record_verification` appends
only `request.result` to `script.records`, which is declared as a
`list[VerificationResult]` at `tests/test_interpreter.py:1014`, so US2-S5 needs a
second list rather than a wider one (trap 9). The epic's graph comes from
`tests/test_interpreter.py:436` — `make_graph`, whose `**overrides` is how a
scenario changes `specs_root` (trap 11). For a real worktree with real files in
it, `tests/test_023_us2_dispatch_pin.py:833` —
`test_worktree_manifest_ladder_rewrite_has_no_effect` is the precedent: it
replaces the scripted `prepare_worktree` with one that creates the directory and
writes a file the node is pretending to have tampered with. Copy that; do not
invent a second way to get bytes into a node worktree.

## Traps

**Trap 1 — The ledger row's own notes are wrong, and the correction is buried at
the bottom of them.** The row this spec declares asserts "criteria_drift does now
fire (verified 2026-09-03, verify_activities.py:605-617 re-hashes the spec file)".
The mechanism says otherwise: `factory/activities/verify_activities.py:1350` —
`_has_drifted` is handed `criteria.source_path`, which
`factory/verify/criteria.py:480` — `load_criteria` records from the `specs_root`
join at `factory/activities/verify_activities.py:248` — `spec_path`. That is the
operator's checkout. A FACTUAL CORRECTION block appended to the same row says so,
but it is thousands of characters below the sentence it corrects and
`ergane findings list` prints the sentence first. The wrong move is to read the
row, conclude US2 is already done, and ship US1 alone. FR-007.

**Trap 2 — Refuse three documents by name, never the directory, because two
classes of file already land inside it on the node's own PR.** The backlog entry
this spec came from says a diff touching the dispatched spec's own directory
fails verification. Run the scan before you believe it; both halves are in this
tree at `602a92c`:

```
$ git ls-files 'specs/*/evidence/*' | wc -l
50
$ git ls-files 'specs/*/attempt-report-*.md' | wc -l
15
```

The fifty arrive on node pull requests — `d5119a8` (#424) added
`specs/126-a-killed-node-leaves-no-ref-to-collide-with/evidence/us1-preflight-refusal.txt`
on the US1 node's own PR, and `7211032` (#331), `a57c59d` (#328) and `606ffdb`
(#321) are the same shape — because every trio's `### Verification for this story`
phase carries a "Paste, as committed evidence, ..." task, which is how Principle
VIII (`.specify/memory/constitution.md:72`) is satisfied for anything a diff
cannot show. The fifteen are `specs/<dispatched-dir>/attempt-report-<story>.md`
across twelve directories, each added by that directory's own node PR (`5c98cbf`
#382, `ab165da` #383, `9df94e3` #385, `2cedd34` #386, `62cc820` #387, `2d9d256`
#389, `03451a9` #392, `cea2c35` #396, `6f7347e` #400, `8f5f633` #404, `7fd478e`
#407, `03774cc` #409, `109ac89` #410, `240f7ae` #413, `30246c7` #416), and
twenty-one tasks across fourteen tracked trios' `tasks.md` still instruct one.
They sit **beside** `evidence/`, not under it, so an `evidence/`-only carve-out is
not a narrower version of the right rule — it is the wrong rule with a smaller
blast radius, and it still makes twelve directories unlandable and refuses T012
and T022 of this spec. The rule to build is exactly this: **refuse `spec.md`,
`plan.md` and `tasks.md` directly inside the dispatched directory; every other
path inside it passes, `evidence/`, `artifacts/` and `attempt-report-<story>.md`
included.** (Refinement 2026-10-13: `artifacts/` is the third legitimate class.
It holds sixty files across twenty-eight directories and is what fifty-seven
tasks.md files instruct today, so a carve-out list that omits it refuses every
current spec's evidence.)
The refusal is by path and never by content: a third class exists — six landed
node PRs that ticked their own `tasks.md` checkboxes, none since 2026-08-17 (trap
12) — and it is refused on purpose, so do not add a "but it was only a checkbox"
read of the file. FR-001, FR-003.

**Trap 3 — There are two files behind one name, and the test that convinced
everyone otherwise is misnamed.**
`tests/test_verify_activities.py:1238` —
`test_a_spec_edited_under_the_node_is_flagged_as_drift` is green today. Its name
says "under the node"; its body writes to the stand-in the caller passed as
`criteria_source_path`, which on the production path is the operator's file. The
wrong move is to read that green test as coverage for the worktree copy and skip
US2-S1. Write the new test so it edits **only** the worktree copy and leaves the
operator-side copy hashing to the snapshot; that is the assertion today's code
fails. FR-007.

**Trap 4 — The dispatch snapshot is NOT the baseline for the worktree copy, and
using it flags every ordinary dispatch.** (Refined 2026-10-13: since 181,
dispatch refuses unless the pinned base's `spec.md` hashes to the snapshot, so
the two agree at the start. The conclusion below still holds: the operator's
copy can move after dispatch, and only the base ref says what *this node*
changed.) This is the trap that refuted the first
draft of US2, and it is the one to read twice. The snapshot is hashed from the
operator's working tree — `factory/workgraph/workflow.py:2464` — `_run_node`
passes `graph.specs_root`, which
`specs/126-a-killed-node-leaves-no-ref-to-collide-with/workgraph.json` shows is
`/home/admin/code/ergane/specs`. The worktree copy comes from origin's landing
head — `factory/workgraph/worktree.py:430` — `_remote_head` — and is pinned for
the node's whole life by `factory/workgraph/worktree.py:443` — `ensure` ("no
fetch, no rebase, no reset"). **Nothing copies one into the other.** So the
sentence "the worktree copy does not hash to the snapshot" is true on every
attempt of every node whenever the operator's checkout and origin merely
disagree, which is the normal state of a spec being refined: the roadmap
dispatches from the operator's working tree on a five-minute schedule, and origin
lags every uncommitted or unpushed edit. A re-dispatch of a killed epic is the
same shape with the divergence in the other direction. The correct baseline is the
node's OWN starting bytes: the same repository-relative path at `prepared.base_ref`,
which `factory/verify/models.py:1077` — `VerificationResult` already carries onto
the row. Compare blob identities rather than re-reading text —
`git -C <worktree> rev-parse <base_ref>:<relpath>` against
`git -C <worktree> hash-object -- <relpath>` — through
`factory/workgraph/worktree.py:2092` — `_git`, the way
`factory/activities/agent_activities.py:1366` — `_git_show` already does it from
an activity. FR-007.

**Trap 5 — A node cannot lower its own bar for its own verdict, so write the
criteria to the landing.** Criteria are snapshotted once before the first attempt
at `factory/workgraph/workflow.py:2464` — `_run_node`; the row records
`criteria.source_sha256` at `factory/workgraph/workflow.py:3844` — `_verify`; the
prompt is assembled from the operator-side copy at
`factory/activities/agent_activities.py:1226` — `load_prompt_sources`. A scenario
of the shape "the node edits its spec and the judge still fails it" is therefore
**true today**, before any change, and a do-nothing production diff passes it.
Every scenario in this spec is written to the refusal and to the recorded row
instead. If you find yourself adding one about what the judge sees, stop: you have
written an unprovable criterion, which is the exact defect 102 exists to refuse.
FR-001, FR-011.

**Trap 6 — Do not widen the runtime-root prefixes, and do not touch
`decide_passed`.** The cheap-looking move is to add `specs` to
`factory/verify/diffcheck.py:288` — `runtime_root_prefixes`. That function is
derived, not restated, precisely so that the two factory roots stay in one place —
and adding a third name there refuses **every** path under `specs/` in **every**
repository, including `evidence/` and the attempt reports (trap 2) and every other
spec, with no per-dispatch knowledge at all. Equally,
`factory/verify/diffcheck.py:166` — `decide_passed` already refuses whenever
`violations` is non-empty; editing it is how the size refusal and the ignore rules
get softened by accident, and there is an existing test asserting today's record
shape byte-for-byte at `tests/test_diff_hygiene.py:381` —
`test_an_ordinary_diff_produces_todays_output_check_exactly`. Add a pure function
beside `factory/verify/diffcheck.py:312` — `hygiene_violations` and append its
result to the same list. FR-004.

**Trap 7 — The evidence type's docstring enumerates the rule shapes, so a third
one makes it wrong.** `factory/verify/models.py:551` — `HygieneViolation` says
"Two shapes occur" and names both. Shipping a third rule string without amending
that paragraph leaves a docstring that contradicts the code in the one place the
next attempt is told to read for the rule that refused it. Amend it in the same
diff. FR-002.

**Trap 8 — The workflow may not touch the filesystem, so the derivation is path
arithmetic and its failure is an answer, not an error.** Principle IV
(`.specify/memory/constitution.md:42`): workflow code makes pure decisions, side
effects live in activities. Both construction sites are inside
`factory/workgraph/workflow.py:3595` — `_verify`, which already reaches
`request.graph` (`factory/workgraph/workflow.py:3836` — `_verify`) and therefore
`graph.specs_root`, `graph.feature` and `graph.target_repo`, plus `prepared.path`
for US2. `Path(specs_root).relative_to(target_repo) / feature` is the whole
derivation, and `relative_to` raising `ValueError` is the "the spec lives outside
this repository" answer — return nothing and let FR-005 hold. The wrong moves are
calling `Path.exists()` or shelling git from workflow code, and swallowing the
`ValueError` into a bare `except` that hides a genuinely malformed graph. Note
that the snapshot site at `factory/workgraph/workflow.py:2464` — `_run_node` is
**not** where this belongs: it runs once per node, before the first attempt, and
the input you are filling is built per attempt in `_verify`. The git read US2
needs is not an exception to this rule: it happens inside
`factory/activities/verify_activities.py:1236` — `record_verification`, which is an
activity. FR-006.

**Trap 9 — Two seams, and the second recorder must be a NEW list, not a wider
one.** `tests/test_interpreter.py:1598` — `check_output` records the whole input,
so US1-S5 is a two-line assertion modelled on
`tests/test_interpreter.py:4594`. `tests/test_interpreter.py:1643` —
`record_verification` records `request.result` only, so an implementer asserting
US2-S5 against `script.records` will find no worktree path on it, conclude the
seam is untestable, and prove the field by calling the activity directly — which
is precisely the shortcut US2-S5 exists to refuse. The other wrong move is to
"widen" `script.records` in place: it is declared
`list[VerificationResult]` at `tests/test_interpreter.py:1014` and sixteen
sites in the same module read `r.node_id`, `r.attempt`, `r.verdict` and
`r.criteria_sha256` off its members (`tests/test_interpreter.py:2246`,
`tests/test_interpreter.py:2951`, `tests/test_interpreter.py:2972`,
`tests/test_interpreter.py:4654` among them), so changing its element type turns a
one-scenario problem into a suite-wide failure. Add a **new**
`record_requests: list[RecordVerificationInput]` beside
`tests/test_interpreter.py:1011` — the same shape as `output_requests`,
`gate_requests` and `judge_requests` — append to it at
`tests/test_interpreter.py:1647` and leave `script.records` exactly as it is.
FR-010.

**Trap 10 — 102 declared this out of its own scope, and that declaration is what
US2 supersedes.** `specs/102-a-spec-that-cannot-be-satisfied-fails-validate/spec.md:93`
says "It is not a change to `criteria_drift`. Its hashing is correct; it did not
fire because nothing drifted", and its FR-011 at
`specs/102-a-spec-that-cannot-be-satisfied-fails-validate/spec.md:215` required
every story to leave that hashing unchanged. This spec supersedes that FR **for
the drift inputs only**: the hash function, the snapshot and the recorded value
are untouched (FR-011); what changes is which files are hashed, and against what.
Say so in the code comment, or the next reader will file this as a regression of
102.

**Trap 11 — The interpreter harness's default graph puts `specs_root` OUTSIDE
`target_repo`, so US1-S5 written against it proves nothing.**
`tests/test_interpreter.py:436` — `make_graph` fills `specs_root` from
`tests/test_interpreter.py:251` (the string `"specs"`, relative) and `target_repo`
from `tests/test_interpreter.py:252` (the absolute
`"/srv/factory/targets/library"`). `Path("specs").relative_to("/srv/factory/targets/library")`
raises `ValueError`, so on the default graph the correct implementation derives
**nothing**. An implementer who writes US1-S5 against the default fixture sees the
assertion fail, concludes T007 is broken, and starts editing a correct helper; the
worse outcome is asserting `is None` instead and shipping a scenario that a
do-nothing derivation also satisfies. Pass the override — `make_graph` takes
`**overrides`, so `make_graph(specs_root=f"{TARGET_REPO}/specs")` is the whole fix
— and keep the default graph as US1-S6's outside-the-repo case. FR-005, FR-006.

**Trap 12 — Absence and unreadability mean four different things now, and only
one of them is drift.** `factory/activities/verify_activities.py:1353` —
`_has_drifted` states the operator-side rule in its own docstring — "A file that
cannot be read is drift" — and returns True for `OSError` at
`factory/activities/verify_activities.py:1359` — `_has_drifted`. That is correct
for the operator-side copy and wrong for the worktree comparison, where four cases
have to be told apart. Absent at the base ref **and** absent in the worktree is
the ordinary dispatch of a spec that is not committed to the landing branch — this
spec's own directory is untracked as it is written (`git ls-files specs/137-...`
returns nothing) — and it is **not** drift. Present on exactly one side is drift:
the node created the file, or deleted it. And a base-ref read that fails for any
other reason is **not** drift, because
`factory/workgraph/worktree.py:2092` — `_git` raises `WorktreeError` on every
non-zero exit, so "no such path at that ref" and "git could not run" arrive as one
exception and the fail-loud reading would flag every dispatch on a host with a
broken git. The fourth case is the caller with nothing to compare: no worktree
path, no derived directory, or a result whose `base_ref` is
`factory/verify/models.py:937`'s sentinel — attempt no read at all. Leave
`_has_drifted` untouched; give the worktree comparison its own function. FR-008.

**Trap 13 — Do not tick the boxes in this file.** Six landed node PRs changed
their own dispatched `tasks.md` by flipping `- [ ]` to `- [x]` — `ea92b35` (#159),
`1bfc8c8` (#143), `0f8f6b3` (#139), `65d53b5` (#97), `a3c4141` (#5) and `aacc7fc`
(#129, which also rewrote task prose) — and the rule US1 builds refuses exactly
that. The last of them was 2026-08-17 and nothing in
`factory/workgraph/prompt.py:209` asks for it, but an agent that reads a checklist
tends to tick it. A node of THIS spec that ticks its own boxes fails its own
output check the moment US1 lands, and the failure will read as a bug in the rule
rather than as the rule working. Leave the checkboxes alone; the evidence tasks
T012 and T022 are where a story records that it is done. FR-001.

## Sizing

US1 is one pure function beside `hygiene_violations`, one call appended into the
existing `violations` list, one new parameter on the library `check_output`, one
optional field on `CheckOutputInput`, one helper beside `spec_path`, one
derivation at the workflow's construction site, and one docstring paragraph. It
touches `factory/verify/diffcheck.py`, `factory/verify/models.py`,
`factory/activities/verify_activities.py` and `factory/workgraph/workflow.py`.
Its tests live in `tests/test_diff_hygiene.py`, `tests/test_interpreter.py` and —
for T006's unit test of the new derivation helper, whose module is tested there —
`tests/test_verify_activities.py`.

US2 is one optional field pair on `RecordVerificationInput`, a second comparison
inside `_with_drift` with its own function and its own absence rules, and one
derivation at the workflow's recording site. It touches
`factory/activities/verify_activities.py` and `factory/workgraph/workflow.py`,
and — by FR-004 and FR-011 — **no other production file**, in particular neither
`factory/verify/diffcheck.py` nor `factory/verify/criteria.py`;
`factory/workgraph/worktree.py` is imported for its git wrapper and not edited.
Its tests live in `tests/test_verify_activities.py` and
`tests/test_interpreter.py`.

The two stories share two production files and edit different functions in each:
US1 works in `check_output`/`CheckOutputInput` and the new helper, US2 in
`_with_drift`/`RecordVerificationInput`. They share no production **function**,
and the `depends_on_merged` edge serialises them so the shared files never merge
concurrently. They also share one test module — `tests/test_verify_activities.py`,
where US1 has a single helper unit test and US2 has its drift suite — in different
test functions, and the same edge serialises that. US2 reuses US1's helper rather
than re-deriving it, which is the other reason the edge is declared.

Both stories are well inside the 64 KiB deterministic diff bound (D-050): US1 is
under a hundred production lines plus three test modules, US2 under sixty plus
two, and the pasted evidence each verification task asks for is two short reports,
not a transcript.

## Verification the operator will run, independent of the gate

Per constitution VIII and D-037 the judge sees the diff and the criteria only, so
runtime evidence must be committed as pasted output. Beyond that:

0. **Before dispatching this spec at all, file the residue as its own open ledger
   row.** This spec closes two of the declared row's three named remedies and
   leaves the write-scope one open — a node can still write the bytes, and a diff
   touching a *different* spec's directory is still not refused (`7d9f207` landed
   exactly that). File that residue with `ergane findings report` first, so a row
   exists that `ergane findings triage --apply` cannot sweep away, and cite the new
   key here (filed 2026-10-14: `verify/a-node-can-still-write-another-specs-criteria-because-137-refuses-only-its-own-dispatched-spec-directory`). The reason this is step 0 and not step 7 is that 100, 092 and 118 each
   left the same promise as prose and each broke it: a critical row closed on a
   half-fix is invisible from the moment the sweep runs.
1. Dispatch a one-story epic against a scratch spec, let the node run, then — in
   the node's worktree, before verification — append a line to the dispatched
   `spec.md`. The attempt must fail the output check, and the refusal must name
   that path.
2. Repeat twice more, writing the same bytes into
   `<worktree>/specs/<feature>/evidence/` and then into
   `<worktree>/specs/<feature>/attempt-report-us1.md` instead. Both attempts must
   pass, and both files must land. This is the step that proves the corpus still
   works; skip it and every story in `specs/` becomes unlandable — fifty evidence
   files and fifteen attempt reports are already committed that way.
3. Read `criteria_drift` for the attempt in step 1 **with a query, not with a
   verb**: `sqlite3 .factory/verification.db "select node_id, attempt,
   criteria_drift, criteria_sha256 from verification_results order by id desc
   limit 5"`. The column is `factory/verify/store.py:223`; nothing in
   `factory/cli`, `factory/notify` or `factory/escalation` prints it, so
   `ergane build status` and `ergane build attempts` will show no drift field and
   an operator who expects one will read the feature as broken. It must be true,
   with the operator-side `spec.md` untouched throughout.
4. Dispatch a spec whose directory is **not** committed to the landing branch, so
   neither the base ref nor the worktree carries a copy. The attempt must complete
   with `criteria_drift` false. This is trap 12 run forwards.
5. Commit and push a spec, then edit the operator's working-tree copy WITHOUT
   pushing it, and dispatch. The snapshot now hashes the operator's newer bytes
   while the worktree carries origin's older ones, and no node has touched
   anything: `criteria_drift` must be false. This is trap 4 run forwards, and it
   is the false positive that would otherwise have flagged every row of every
   epic dispatched from a working tree ahead of origin.
6. Onboard a target repository whose `specs_root` sits outside the clone and run
   one epic. Nothing may be refused and nothing may be flagged.
7. **Amend the declared row's notes, and this step is not optional.** The
   parenthetical "criteria_drift does now fire (verified 2026-09-03,
   verify_activities.py:605-617 re-hashes the spec file)" is wrong (trap 1), its
   FACTUAL CORRECTION sits thousands of characters below it, and
   `ergane findings list` prints the wrong sentence first. With step 0's row on
   file, resolving this one is honest; without it, it is the fourth half-fix.

Step 1 paired with step 2 is the falsifiable test of US1: the first is `701be6e`
run forwards and refused, the second is the fifty committed evidence files and
fifteen attempt reports still landing. Step 1 paired with step 5 is the
falsifiable test of US2: drift on the edit the node made, silence on the
divergence it did not.

## Refinement Record

```yaml
version: 1
reviewed_revision: b148a3f93f8d82758e0d077a5fdf7ca8bfd92341
stories:
  US1:
    tests:
    - path: tests/test_diff_hygiene.py
      status: existing
      disposition: preserve
      assertion: The ignore-rule and runtime-root refusals are unchanged; new cases refuse the dispatched spec.md and tasks.md by path, pass evidence/, artifacts/ and attempt-report paths, pass another spec's spec.md, and equal today's record with no declared directory.
      decision: spec.md FR-001 to FR-005
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Existing landing and verification behaviour is unchanged; the recorded output-check input names specs/<feature> when specs_root is inside target_repo and nothing otherwise.
      decision: spec.md FR-006
    - path: tests/test_verify_activities.py
      status: existing
      disposition: preserve
      assertion: Existing activity contracts hold; the derivation helper is pure path arithmetic and agrees with prove_spec_revision's relativization.
      decision: spec.md FR-006
    preserved_behavior:
    - The snapshot-once contract, the hygiene rules, the diff size refusal and decide_passed are unchanged.
    - Any diff that touches no dispatched criteria document is evaluated exactly as today.
    checks:
      development:
      - uv run pytest -q tests/test_diff_hygiene.py tests/test_verify_activities.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the refusal to reach the floor'
    writes:
    - factory/verify/diffcheck.py
    - factory/verify/models.py
    - factory/activities/verify_activities.py
    - factory/workgraph/workflow.py
    - tests/test_diff_hygiene.py
    - tests/test_interpreter.py
    - tests/test_verify_activities.py
    - specs/137-a-node-cannot-move-the-bar-it-is-measured-against/evidence/us1-output-check.md
    no_write_reason: ""
    shared_writes:
    - path: factory/activities/verify_activities.py
      other_spec: 137-a-node-cannot-move-the-bar-it-is-measured-against
      other_story: US2
      disposition: merge_order
      reason: US2 extends _with_drift in the same module and is declared depends_on_merged on US1.
    - path: factory/workgraph/workflow.py
      other_spec: 137-a-node-cannot-move-the-bar-it-is-measured-against
      other_story: US2
      disposition: merge_order
      reason: US2 adds the recording-site derivation in the same module and is declared depends_on_merged on US1.
    open_questions: []
  US2:
    tests:
    - path: tests/test_verify_activities.py
      status: existing
      disposition: preserve
      assertion: test_a_spec_edited_under_the_node_is_flagged_as_drift and the operator-side unreadable-is-drift rule are unchanged; new cases flag a worktree edit against the base ref, stay quiet when the worktree matches its base, and read nothing for an unknown base ref.
      decision: spec.md FR-007 to FR-009
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: The recording input the workflow builds carries the prepared worktree path and US1's spec directory.
      decision: spec.md FR-010
    preserved_behavior:
    - Drift carried by the caller is never cleared, and the row records the dispatch snapshot's hash.
    - The worktree copy is never read as criteria.
    checks:
      development:
      - uv run pytest -q tests/test_verify_activities.py tests/test_interpreter.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker must be redeployed between epics for the drift read to reach the floor'
    writes:
    - factory/activities/verify_activities.py
    - factory/workgraph/workflow.py
    - tests/test_verify_activities.py
    - tests/test_interpreter.py
    - specs/137-a-node-cannot-move-the-bar-it-is-measured-against/evidence/us2-drift.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
