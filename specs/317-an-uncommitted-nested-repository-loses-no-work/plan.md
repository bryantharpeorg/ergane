# Plan: An uncommitted nested repository loses no work

## Reviewed source

Reviewed at `470a2e1d1326ca17dffc509912b4b396f90d817c` on `ergane-buildout`. The
symbol governs and the line is a hint (constitution Principle X).

Where the tree is staged:

- `factory/workgraph/worktree.py:2733` — `_stage_everything` stages for salvage, for the archive and `remove`, and for the judge's patch. It is the only `git add -A` in that module.
- `factory/verify/worktree_snapshot.py:85` — `snapshot_tree` stages into an empty index in a temporary folder. The gates and the attempt evidence read it.

What calls them:

- `factory/workgraph/worktree.py:655` — `salvage` returns the existing commit when its marker is at `HEAD` and the tree is not dirty, and otherwise commits.
- `factory/workgraph/worktree.py:699` — `_commit_all` stages into the worktree's own index, with a git ceiling at the worktree's parent.
- `factory/workgraph/worktree.py:2373` — `_commit_leftovers` commits before a removal when the tree is dirty; `factory/workgraph/worktree.py:2189` — `remove` reaches it.
- `factory/workgraph/worktree.py:1896` — `diff` seeds a temporary index from the base and stages into that.
- `factory/verify/gates.py:2240` — `_run_watched` compares the snapshots taken before and after a gate.
- `factory/verify/git_evidence.py:47` — `_tree_or_commit` raises when a snapshot carries an error; `factory/verify/git_evidence.py:16` — `capture_attempt_evidence` calls it.

What lists the tree without staging it:

- `factory/workgraph/worktree.py:2697` — `_is_dirty` reads `git status`.
- `factory/verify/diffcheck.py:880` — `_changed_paths` reads `git status` and a diff against the base. `factory/verify/diffcheck.py:198` — `check_output` takes `has_diff`, the hygiene rules and `factory/verify/diffcheck.py:397` — `_ownership` from that list.

The neighbouring rule, which stays:

- `factory/workgraph/worktree.py:2704` — `_nested_repositories` lists the nested repositories the index holds as commit links.
- `factory/workgraph/worktree.py:2758` — `_nested_repositories_unread` marks those while `git add` or `git merge` runs, so that git does not run their filters.

The git helpers, each with its own environment, timeout and error:

- `factory/workgraph/worktree.py:2606` — `_git` and `factory/workgraph/worktree.py:2657` — `_git_bytes`
- `factory/verify/worktree_snapshot.py:143` — `_git`
- `factory/verify/diffcheck.py:1029` — `_git`
- `factory/git_safety.py:52` — `safe_git_env`

## What git does, measured

Measured with git 2.53 on 2026-12-24, in a throwaway repository.

1. `git ls-files --others --exclude-standard -z` lists an untracked nested
   repository as its name with a slash at the end, and lists nothing beneath it.
   Every other untracked path is a file and has no such slash. An ignored nested
   repository is not listed.
2. Once the index holds any path beneath a nested repository, git treats it as an
   ordinary folder. The next `git add -A` records what is in it under the outer
   repository's rules: the outer ignore file and a `.gitignore` in the folder
   apply, the nested `.git/info/exclude` and configuration do not, and `.git`
   itself is never recorded.
3. That path need not exist on disk. `git update-index -z --add --replace
   --index-info` accepts a **placeholder**: a made-up name beneath the folder with
   the id of the empty blob. `git add -A` then drops it, because nothing on disk
   matches it. A folder with nothing to record therefore ends up recorded as
   nothing, with no separate case. With `--replace` the placeholder also takes the
   place of whatever the index held at the folder's own path: a commit link, a file
   or a symbolic link.
4. A nested repository inside an uncommitted one is not listed until the outer one
   has been opened this way. So one pass is not enough.
5. Fact 1's list leaves out a folder that stands where the index holds an entry of
   any kind. And `git status` prints nothing at all for an uncommitted nested
   repository where the index holds a commit link, whatever files are in it. So
   neither command finds these. The index's own entries do.

A throwaway prototype of the approach below was run over the layouts in the
table. In every one, the patch, the snapshot and the salvage commit agreed. It
also passed scenario 10 and the modules the Refinement Record preserves, apart from
the one test that trap 7 is about.

## US1 design

**One new module, `factory/nested_repositories.py`.** `worktree.py`,
`worktree_snapshot.py` and `diffcheck.py` import it. It imports none of them
(trap 1), and it starts no process of its own: each caller passes its own git
helper, so the environment, the timeout and the error stay the caller's (FR-008).

The three helpers differ today, so give what is passed one contract. It takes a
folder, the git arguments, extra environment entries and input bytes, and returns
output bytes. It raises its module's own error when git refuses or cannot run. A
switch makes a refusal, a non-zero exit, come back as `None` instead, while a git
that could not run or timed out still raises. `_git_bytes` in `worktree.py` needs
only the switch. `worktree_snapshot.py` and `diffcheck.py` have no helper that
reads bytes, so add one beside each `_git`. Each builds its environment as that
`_git` does, with `safe_git_env()` last.

It offers two operations over one rule. Choose the names.

- **Open.** For a worktree and a given index, find each nested repository the rule
  says to record as files, and put one placeholder beneath each in that index.
  Repeat until a pass finds none. Return the opened folders. A pass has
  two sources of candidates. The first is the untracked list (fact 1). The second is
  that index's own entries, stage 0 and of any mode, whose path on disk is a real
  folder that holds a `.git` and is not behind a symbolic link (fact 5). Both have
  the same condition: open a candidate that is uncommitted, or beneath which the
  worktree's **own** index holds a path (traps 4 and 15).
- **Expand.** For the two places that list the tree, answer which paths git would
  newly record beneath each opened folder. Do it on a temporary copy of the
  worktree's own index, found with `git rev-parse --git-path index`. When there is
  no such file, as in a repository with nothing staged yet, start from an empty
  index. Open there, list the untracked paths again, and group them
  by opened folder. An opened folder with no path beneath it holds nothing.

**Uncommitted** is git's answer, taken from the exit status of
`git rev-parse --verify --quiet HEAD` run in the nested repository, with
`GIT_CEILING_DIRECTORIES` set to its parent folder (trap 2). Any non-zero exit
counts as uncommitted: git cannot record a commit it cannot name, and the files are
on disk. A git that timed out or could not start has not answered, so that is a
refusal of the whole read.

**The callers.**

- `_stage_everything`: open in the index it was given, then do what it does today.
  Open first: `_nested_repositories_unread` reads the commit links from the index,
  and an opened folder must no longer be one. Whether or not git accepts the tree,
  take out any placeholder that is still in the index (trap 5). This covers
  salvage, the archive, `remove` and the judge's patch.
- `snapshot_tree`: the same, in its temporary index. A refusal still becomes the
  snapshot's `error` (trap 7).
- `_is_dirty`: true when any opened folder has a path beneath it, **whatever `git
  status` says** (fact 5). Otherwise it is today's answer, less the slash-ended
  entry of an opened folder with nothing beneath it.
- `_changed_paths`: add the paths beneath every opened folder, **whether or not
  `git status` named the folder**, and drop only the folder's slash-ended entry. Do
  it once `git status` has answered, so that a read-scoped persona with no
  repository still gets the empty list. When git then refuses, raise
  `WorktreeMissingError` where `required` is true, as today, and otherwise return
  today's answer. `has_diff`, the hygiene rules, the owner rules and
  `undeclared_paths` then need no change of their own.

When nothing is opened, both give today's answer unchanged (SC-002).

Rewrite the docstrings that this makes untrue, in the same style and no longer
than they need to be: `_nested_repositories`, `_stage_everything` and `_is_dirty`
in `worktree.py`, the snapshot module's, and `_changed_paths`'s.

Change nothing in `workflow.py`, the evidence models, the store or any prompt.

## Layout table (US1-S2)

Each row is one case of one parametrized test. Every case also has an ordinary
new file at the worktree's root. The base holds `base/a.py`, a file `plain.txt`, a
symbolic link `link` to `base` and a `.gitignore` that ignores `*.pyc`.

| Layout | Recorded as |
| --- | --- |
| Uncommitted, with a file, a file in a subfolder and a `.pyc` | the two files |
| Uncommitted, holding nothing | nothing |
| Uncommitted, holding only a `.pyc` | nothing |
| Uncommitted, holding an uncommitted one with a file and another with nothing | the one file |
| Uncommitted, holding one that has a commit | the inner one's commit link |
| Uncommitted, with `*` in its `.git/info/exclude` | its files |
| Uncommitted, with a `.git/config` that git cannot parse | its files |
| `HEAD` on an unborn branch, with commits on another branch | its files |
| Uncommitted, with a file name that is not UTF-8, and a folder name with a space, a `*` and a new line | its files |
| Has a commit, nothing beneath it in the base or in the worktree's index | its commit link |
| Its files committed on the node's branch, then made a repository with a commit | its files |
| Salvaged as a commit link, then its `.git` replaced by a new uncommitted one | its files |
| `git init` in the tracked folder `base`, with a new file | the tracked and the new file |
| Uncommitted, with a file, where the tracked file `plain.txt` was | the file, beneath `plain.txt/` |
| Uncommitted, with a file, where the tracked symbolic link `link` was | the file, beneath `link/` |
| Uncommitted, with a file, where `plain.txt` was; then salvaged; then given another file and a commit of its own | both files, beneath `plain.txt/` |

To compare a patch with a commit, take `git diff <base> <salvage commit>` with
the same options `worktree.diff` uses and compare the text. To compare a
snapshot, compare its `tree_id` with `<salvage commit>^{tree}`.

## Named traps

1. **The import cycle.** `factory/workgraph/worktree.py` imports
   `factory.verify.gates`, which imports `factory/verify/worktree_snapshot.py`. So
   the snapshot module may not import `factory.workgraph.worktree`, and neither
   may anything it imports. That is why the rule gets a module of its own at the
   top of `factory/`.
2. **Git walks up.** `git -C <folder> rev-parse HEAD` in a folder whose `.git` is
   damaged finds the outer repository and answers with the node's `HEAD`. The
   ceiling stops that. Never decide by git's message: it moves between releases,
   and no test may spell it out (constitution Principle II, D-098).
3. **Paths are bytes.** The snapshot's `_git` decodes output strictly. A worktree
   with an ordinary untracked file whose name is not UTF-8 is snapshotted today,
   because only an object id is ever read back. Listing untracked paths through
   that helper would break it. Read and pass paths as bytes with `-z`. `diffcheck`'s
   `_git` decodes strictly too, and names that are not UTF-8 stay out of scope
   there: pass on what `os.fsdecode` gives and add no handling. Ask about
   one folder with a `:(literal)` pathspec, because a name can hold `*` or `[`.
4. **Whose index answers "already holds files beneath it".** It is always the
   worktree's own index, so ask with no `GIT_INDEX_FILE`, also while staging into a
   temporary one. Asking the temporary index makes scenario 3 fail, because the
   judge's patch starts from the base and the snapshot starts from nothing.
5. **A placeholder that stays.** Git refuses a tree for many reasons, and a
   placeholder left in the worktree's own index would then be committed by the next
   plain `git commit`. Take placeholders out when the add is refused, and raise the
   first refusal, not a later one.
6. **Leaving the folder out is not a fix.** An exclusion pathspec, `git add
   --ignore-errors` or a skip saves the other files and loses the folder's, which
   the removal of the worktree then deletes. It would also hide them from the judge
   (constitution Principle VI).
7. **Refusals keep their words.** A refused snapshot or salvage names the worktree
   and carries git's own output.
   `tests/test_a_gate_that_writes_does_not_pass.py:416` — `test_an_unreadable_snapshot_is_evidence_not_a_clean_worktree`
   pins it: when the first git command of a snapshot is no longer `git add -A`, the
   message must still hold what `git add -A` would have said about that tree. On
   git 2.53 `git ls-files --others` refuses that tree in the same words.
8. **Only salvage may change the worktree's index.** `_is_dirty`, `_changed_paths`,
   `diff` and `snapshot_tree` ask questions. Open folders for them in a temporary
   index only. `check_output` already refreshes file times in the index, so compare
   the entries (`git ls-files --stage -z`), not the file's bytes.
9. **Enforcement words.** `tests/test_final_sweep.py` refuses "cap", "budget",
   "quota", "throttle", "breach", "enforce", "exceed" and their inflections
   in the code under `factory/`.
10. **Hosted machines differ.** They have no git identity, so a test that commits
    sets its own, as
    `tests/test_nested_repository_filter.py:78` — `planted` does with a `HOME` under
    `tmp_path`. Clear `GIT_*` from the environment as it does, name the branch in
    every `git init`, and add no runtime skip. Do not make git refuse a file by its
    mode, because a test may run as root. In the outer clone, set
    `core.autocrlf=input` and `core.safecrlf=true` and add a file with a carriage
    return: git then refuses the tree on every host.
11. **Leave the neighbours alone.** Import helpers from
    `tests/test_nested_repository_filter.py` and
    `tests/test_a_gate_that_writes_does_not_pass.py` if they fit, and edit neither
    module.
12. **Run the development command, not the whole suite.** The factory runs the
    declared gate after you stop, and it takes about 25 minutes. Do not run
    `ergane` at any point.
13. **The judge sees only the diff and the gate results.** Each scenario is proved
    by a test in the diff. Name each test after its scenario, for example
    `test_us1_s4_...`.
14. **A link is not the only entry a folder can replace.** Do not take the second
    source from `_nested_repositories`: it lists commit links only, and the staging
    code around it must keep doing exactly that.
15. **"Beneath" means below, not at.** `git ls-files -- ':(literal)n/'` also
    answers with a commit link named `n` itself. Count only the paths that start
    with `n/`. Otherwise every one that the index records as a commit link is opened.

One new module of about 100 lines, three small call-site changes and one test
module: expect 25 to 45 KB with tests and evidence. If it passes 60 KB, stop and
ask rather than trimming.

## Refinement Record

```yaml
version: 1
reviewed_revision: 470a2e1d1326ca17dffc509912b4b396f90d817c
stories:
  US1:
    tests:
    - path: tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py
      status: new
      disposition: add
      assertion: Over real node worktrees, salvage records an uncommitted nested repository's files and no invented path; the judge's patch, the gate snapshot and the salvage commit agree in every row of the layout table; files the branch already holds are shown to the judge; the output check names each file inside and refuses operator/bounds.yaml there; a folder with nothing to record is no diff, not dirty and adds no commit; one that stands where the index held a commit link or a file is a diff, is named file by file and survives removal on the branch; a gate that writes nothing passes and one that writes inside is named; no program the nested configuration names runs; a refused tree leaves no placeholder in the worktree's index.
      decision: spec.md FR-001 to FR-008
    - path: tests/test_nested_repository_filter.py
      status: existing
      disposition: preserve
      assertion: A nested repository with a commit is still recorded as the commit it points to, and no filter it names runs in any reader or in a merge.
      decision: spec.md FR-006, FR-008
    - path: tests/test_a_gate_that_writes_does_not_pass.py
      status: existing
      disposition: preserve
      assertion: A gate that writes only ignored paths passes, one that changes the judge's patch does not, and an unreadable snapshot is reported with the worktree's path and git's own words.
      decision: spec.md FR-003, FR-007
    - path: tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py
      status: existing
      disposition: preserve
      assertion: Every git subprocess in the listed modules applies the safety settings last.
      decision: spec.md FR-008
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: The output check's rules over ordinary trees are unchanged, and a read-scoped persona with no repository still gets a verdict.
      decision: spec.md FR-004
    - path: tests/test_286_us9_a_node_cannot_change_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The output check refuses a node's change to the operator bounds, and still answers over a repository with no commit and no index.
      decision: spec.md FR-004
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: Salvage, the judge's patch, the archive and removal over ordinary trees are unchanged.
      decision: spec.md FR-003, FR-006
    - path: tests/test_attestation_git_evidence.py
      status: existing
      disposition: preserve
      assertion: The attempt evidence's file manifest is exact over ordinary trees.
      decision: spec.md FR-003
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A worktree with no nested repository gives the same patch, snapshot, changed paths and salvage tree as before.
    - A nested repository with a commit, beneath which neither the base nor the worktree's index holds a file, is recorded as the commit it points to, and no program it names runs.
    - An ignored nested repository stays out of every reader.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py tests/test_nested_repository_filter.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py tests/test_diffcheck.py tests/test_286_us9_a_node_cannot_change_operator_bounds.py tests/test_worktree.py tests/test_attestation_git_evidence.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Run the reproduction script on the landed commit and see it exit 0 (SC-001). The fix reaches builders only with a later worker deploy, which needs its own yes.'
    writes:
    - factory/nested_repositories.py
    - factory/workgraph/worktree.py
    - factory/verify/worktree_snapshot.py
    - factory/verify/diffcheck.py
    - tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py
    - specs/317-an-uncommitted-nested-repository-loses-no-work/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
