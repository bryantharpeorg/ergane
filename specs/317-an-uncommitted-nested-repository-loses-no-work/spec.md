---
state: landed
depends_on_landed: []
fixes:
  - adapter/salvage-fails-when-a-worktree-holds-an-empty-nested-repository
---

# An uncommitted nested repository loses no work

## Scope and authority

Bryan asked for this fix on 2026-12-24. It is one story.

Words used here:

- A **nested repository** is a folder in a node's worktree that git treats as a
  repository of its own, because it holds a valid `.git`.
- It is **uncommitted** when its `HEAD` names no commit. `git init` leaves it
  that way until somebody commits in it.
- The **outer** repository is the node's worktree.
- The **readers** are the four places that read a node's tree: `salvage` (with
  `remove` and the archive, which commit the same way), the judge's patch
  (`worktree.diff`), the gate snapshot (`snapshot_tree`) and the output check
  (`check_output`).

## What happens today

Builders run `git init` in a folder for ordinary reasons, such as a fixture for
a test that needs a repository. If they do not commit in it, `git add -A` in the
worktree refuses the whole tree. Every reader stages the tree with that command,
so every reader fails. Measured on `470a2e1d`:

- The output check runs first and raises. The exception leaves the attempt loop,
  and the story ends KILLED at that attempt, with no retry and no page.
- Salvage raises too, so nothing the attempt left is committed. The folder's
  files and every ordinary file beside them stay uncommitted.
- A gate snapshot that git refuses makes a passing gate fail.

Two related faults sit in the same code, and a fix that only silences the
refusal would expose both:

- **The judge and the branch can disagree.** Whether git records a nested
  repository as files or as a link to a commit depends on what the index already
  holds. The judge's patch is staged from the base and salvage is staged from the
  worktree's own index, so the two can differ. When the node has committed files
  in a new folder and then makes that folder a repository with a commit of its
  own, the judge is shown `Subproject commit` and the branch carries the files.
  This spec closes that case. "Out of scope" names three others that it leaves.
- **`git status` names an untracked nested repository as one path with a slash at
  its end.** So the output check counts an empty `git init` as a change, and its
  path rules never see the files inside.

## The rule

A nested repository is recorded as ordinary files when either is true:

- it is uncommitted; or
- the worktree's own index already holds files beneath it.

The files recorded are the ones git would record if the folder had no `.git`.
Any other nested repository is recorded exactly as today, which on the branch is
the commit it points to. Every reader applies this one rule.

The rule holds wherever the folder is. It may be new, it may be tracked, it may
stand where the index holds a commit link, or it may have replaced a tracked file
or symbolic link.

## User Scenarios & Testing

### User Story 1 - A folder made by `git init` costs a story nothing (Priority: P1)

As an Operator, I want a builder's uncommitted nested repository to be saved,
gated and judged as the ordinary files it holds, so that one stray `git init`
neither ends a story nor hides anything from review.

**Why this priority**: one folder ends a story today and leaves its work
uncommitted, against constitution Principle VI.

**Independent Test**: build real node worktrees with `worktree.ensure`, lay out
nested repositories in them with real git, and call the four readers directly.

**Acceptance Scenarios**:

1. **Given** a node worktree holding an ordinary new file and an uncommitted nested repository with a file, a file in a subfolder and a file that the outer `.gitignore` ignores, **When** `salvage` runs, **Then** its commit holds the ordinary file and the first two files as ordinary files with their content, and holds neither the ignored file nor any path that is not on disk. **And** a second `salvage` of the same attempt returns the same commit.
2. **Given** each layout in the plan's layout table, **When** the judge's patch and the gate snapshot are read and `salvage` then runs, **Then** neither read fails, the patch shows the same changes as a diff of the base against the salvage commit, and the snapshot's tree id is the salvage commit's tree id.
3. **Given** a node that committed files in a new folder on its branch and then made that folder a repository with a commit of its own, **When** the judge's patch is read, **Then** it shows the content of those files and no `Subproject commit` line.
4. **Given** an uncommitted nested repository named `operator`, in a target that has no such folder, holding a `bounds.yaml`, **When** `check_output` runs, **Then** it refuses `operator/bounds.yaml` by that path under the operator-bounds rule. **And** for an uncommitted nested repository at any other path, `undeclared_paths` names each file inside it and not the folder.
5. **Given** a node worktree whose only change is an uncommitted nested repository with no file git would record, once empty and once holding only ignored files, **When** `check_output` runs, **Then** `has_diff` and `passed` are false. **And** when an ordinary new file is added beside it, `check_output` passes, `salvage` commits only the ordinary file, a second `salvage` of the same attempt returns the same commit, and `remove` deletes the directory without adding a commit.
6. **Given** a node worktree with an uncommitted nested repository, **When** `run_gates` runs a gate that writes nothing and then a gate that writes a file into that nested repository, **Then** the first gate passes and the second is reported as having changed the worktree, naming that file. **And** `capture_attempt_evidence` lists the nested repository's files among the verified files.
7. **Given** a nested repository with a commit, in a folder beneath which neither the base nor the worktree's own index holds a file, **When** each reader runs, **Then** it is recorded as the commit it points to, as today, and `tests/test_nested_repository_filter.py` passes unedited.
8. **Given** an uncommitted nested repository whose own configuration names a clean filter and a file-system monitor, whose `.gitattributes` applies that filter, and whose `.git/info/exclude` lists its own files, **When** each reader runs, **Then** neither program runs and every one of those files is recorded.
9. **Given** a tree with an uncommitted nested repository that git refuses for some other reason, **When** `salvage` and the gate snapshot run, **Then** each reports the refusal with the worktree's path and git's own words, and the worktree's own index holds no path that is not on disk or at `HEAD`. **And** the judge's patch, the gate snapshot and `check_output` leave the entries of the worktree's own index as they found them, whether git accepts or refuses the tree.
10. **Given** a node worktree whose only change is an uncommitted nested repository holding a new file, once where the worktree's index holds a commit link from an earlier `salvage`, once where the base holds that link, and once where the folder replaced a tracked file, **When** `check_output` runs, **Then** it answers without an error, `has_diff` is true and `undeclared_paths` names the new file by its own path. **And** `remove` then leaves that file on the node's branch with its content.

## Functional Requirements

- **FR-001**: Every reader MUST record a nested repository as ordinary files when it is uncommitted, or when the worktree's own index already holds files beneath it. This includes one at a path that the index holds as a commit link, a file or a symbolic link, and it applies again to any nested repository inside one.
- **FR-002**: The files recorded MUST be exactly those git would record if the nested repository had no `.git`. The outer repository's ignore rules and any `.gitignore` in the folder apply. The nested repository's own configuration and its `.git/info/exclude` do not. Nothing under a `.git` is recorded.
- **FR-003**: The judge's patch, the gate snapshot and the salvage commit MUST record the same paths and content beneath each nested repository that FR-001 records as files.
- **FR-004**: The output check MUST list each file beneath such a nested repository by its own path, whether or not `git status` names the folder, so that every path rule and the undeclared-files advice sees it. `remove` MUST commit such files before it deletes the worktree.
- **FR-005**: A nested repository at a path the index does not hold, and beneath which git would record nothing, MUST count as nothing. It is no diff and it is not work to commit, so it neither passes the output check nor adds a commit.
- **FR-006**: Every other nested repository MUST be recorded exactly as today. A nested repository counts as uncommitted only when git ran and could not name a commit at its `HEAD`, never because git timed out or could not start.
- **FR-007**: No reader may put a path in a commit, a patch, a snapshot or a list of changed files that is neither on disk nor at the base nor at `HEAD`. The judge's patch, the gate snapshot and the output check MUST NOT change an entry of the worktree's own index. Salvage MUST NOT leave an invented path in it, also when git refuses the tree.
- **FR-008**: Reading a nested repository MUST run no program that its configuration names. Every git command this adds MUST go through the calling module's existing git helper, or a sibling of it that applies `safe_git_env()` last.

## Success Criteria

- **SC-001**: The Operator's reproduction script, which exits 1 on `470a2e1d`, exits 0 on the landed code.
- **SC-002**: A worktree with no nested repository gives the same patch, snapshot and salvage tree as before.

## Out of scope

- **The files of a nested repository that has a commit.** The branch records only
  the commit it points to, as today. Its files and history are not saved and the
  judge sees one `Subproject commit` line, except in the first case below. This
  spec does not widen or narrow that, apart from the case where the index already
  holds the files.
- **Three other cases where the judge's patch and the branch differ today.** In the
  first, the base holds files beneath a folder and the node replaces the folder
  with a repository that has a commit. In the second, the index holds a commit
  link and the node deletes that folder's `.git`. In both of these the branch carries
  a link and not the files. The judge is shown the files, or nothing at all in the
  second case when the base holds the link too. The files are not saved, and
  removing the worktree deletes them, as today. In the third, the base holds a
  commit link and the node replaces it with ordinary files and no `.git`. The branch
  carries the files and the judge is not shown them. None of these changes here. The
  first and the third need the judge's patch to start from another index, and the
  second needs a rule for submodules that nobody has checked out.
- **An uncommitted nested repository with nothing to record, where the index holds
  a commit link.** The link is dropped by the next commit. No file is lost.
- **Two nested repositories that git still refuses**: one with a commit in
  another hash format, and one at a path that a merge left unmerged.
- **File names that are not UTF-8 in the output check.** It cannot read them today,
  with or without a nested repository. The other readers can.
- **The commits of a nested repository whose `HEAD` is unborn** but which has
  other branches. Its files on disk are saved. Its history goes with its `.git`,
  as the history of every nested repository does.
- **Reporting a nested repository that holds nothing to record.** Git records no
  empty folder and no ignored file, and Ergane reports neither today. Nothing is
  lost by treating this one the same way.
- **Untracked files outside a target's sparse-checkout patterns.** Git refuses to
  stage those with or without a nested repository.
- **Telling builders not to run `git init`.** It is a reasonable thing to do.

## Work Graph

```yaml
US1:
  depends_on: []
  consumes: {}
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008]
```
