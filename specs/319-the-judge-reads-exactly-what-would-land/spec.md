---
state: draft
depends_on_landed: [317-an-uncommitted-nested-repository-loses-no-work]
fixes:
  - verify/files-that-replace-a-commit-link-land-without-the-judge-seeing-them
  - verify/a-file-name-that-is-not-utf-8-ends-the-story
---

# The judge reads exactly what would land

## Scope and authority

Bryan asked for this draft on 2026-12-24. It has two stories. Setting it to `ready`
is a separate decision.

Words used here:

- The **judge's patch** is the text the judge scores: everything a story changed
  since its base.
- **Salvage** commits a story's worktree onto its branch. What salvage commits is
  what lands.
- The **own index** is the worktree's own git index, which salvage stages into.
- A **commit link** is git's record of a nested repository: the id of a commit, and
  none of its files.

## What happens today

**The patch and the branch can differ.** Salvage stages into the own index. The
judge's patch is staged into a temporary index that starts from the base commit.
Where the two indexes disagree, so do the results. Measured with real worktrees,
once spec 317 had been built:

| The story's change | The judge is shown | The branch carries |
| --- | --- | --- |
| Replaces a commit link of the base with ordinary files, and commits | nothing | the files |
| Replaces a tracked folder of the base with a repository that has a commit | nothing | the files' removal and a commit link |
| Adds an ignore rule, and force-adds a file it matches | the rule | the rule and the file |
| Adds an ignore rule, and removes a tracked file it matches from the index | the rule | the rule and the file's removal |
| Commits a file, marks it `assume-unchanged`, and puts the old text back on disk | nothing | the committed file |
| Moves a commit link, in a repository whose `.gitmodules` says `ignore = all` | nothing | the moved link |
| Edits a text file, and adds a `.gitattributes` that says `*.txt -diff` and an ignore rule that hides it | that the file changed, but not its text | the edit |
| Edits or deletes a file it marked `assume-unchanged` or `skip-worktree` | the edit | nothing |
| Has lost its own index | its files | its files, and the removal of a commit link that is not checked out |

The third and fourth rows fail the output check, which names the file. The row with
the marked file fails too when that edit is the story's only change. All the other rows pass
it. So a change can land that no judge has read.

**A marked file also changes what the gates run.** Git passes over a file with one of those
two marks, but the gates read it from disk. A story can weaken or delete a test that way: the
gates pass without it, and the branch still carries the old test. Today the judge at least
sees that edit. Once the judge reads what lands, nobody would, so the output check has to
refuse it.

**A name or a text that is not UTF-8 ends the story.** Old projects hold such
files, for example a text saved as Latin-1. Measured the same way:

- A changed file with such a name makes the output check raise.
- A changed file with such contents makes the judge's patch raise. The output check
  reads that patch too, to weigh it, so it raises as well.
- A gate that writes a file with such a name makes the gate's own check raise.
- A story and the landing branch both changed a file with such a name. Taking in the
  landing branch raises, because git prints the name as it merges.
- Once a repository tracks such a name, the check that runs before every attempt
  raises. No story of that repository can start its agent. Validating a spec whose
  plan cites files skips the check that they are on the landing branch.

None of these is a verdict on the work. All but the skipped check end the story.

## The rule

1. The judge's patch is what salvage would add to the branch, no more and no less. No
   `.gitattributes` of the story can keep a file's text out of it. Only the base's can.
2. A file that git was told to pass over has to be on disk as it would land. If it is
   not, the output check refuses the attempt and names the file.
3. A name or a text that is not UTF-8 is read like any other. Each byte that is not
   UTF-8 is written as `\x` and two hex digits, so `caf\xe9.txt` stands for a name
   that ends in the Latin-1 é. The file itself is never changed.

## User Scenarios & Testing

### User Story 1 - The judge is shown what the branch will carry (Priority: P1)

As an Operator, I want the judge to read exactly the change that will land, so that
nothing lands unread.

**Why this priority**: today a story can land files that its judge never saw.

**Independent Test**: build real node worktrees with `worktree.ensure`, make each
change with real git, read the patch, run `salvage`, and compare.

**Acceptance Scenarios**:

1. **Given** a worktree in which the story did one of these: (a) replaced a commit link with files; (b) replaced a tracked folder with a nested repository; (c) added a nested repository with a commit, or (d) without one; (e) added an ignore rule that matches a tracked file and left the file alone, (f) removed the file from the index, or (g) force-added a file the rule matches; (h) edited a file it had marked `assume-unchanged`, or (i) `skip-worktree`; (j) committed a file, marked it and put the old text back on disk; (k) moved a commit link where the base's `.gitmodules` says `ignore = all`, or (l) where it added that line itself; (m) staged a new file and edited it again; (n) left a merge conflict; (o) lost its own index; (p) edited, deleted and added ordinary files, **When** `diff` is read and `salvage` then runs, **Then** in each case the patch is the same text as git's own diff of the base against the salvage commit, read with `--ignore-submodules=dirty` and with git's `--attr-source` set to the base.
2. **Given** a base that holds a commit link and a story that replaced it with an ordinary file and committed, **When** `diff` is read, **Then** the patch shows the link's removal and the file's contents.
3. **Given** a file tracked at the base that a new ignore rule matches and that the story did not touch, **When** `diff` is read, **Then** the patch does not mention it.
4. **Given** each worktree of scenario 1, **When** `diff` and `check_output` run, **Then** the own index file holds the same bytes as before, and a second read gives the same patch. **And** a worktree whose own index is missing still has none.
5. **Given** a worktree whose own index is cut to half its length, is a folder, or is a link to nothing, **When** `diff` runs, **Then** it raises `WorktreeError` with the worktree's path, and gives no patch.
6. **Given** a story that marked a tracked test `assume-unchanged` or `skip-worktree` and then weakened or deleted it on disk, **When** `check_output` runs, **Then** it fails with one violation for that file, whose rule names the commands that remove the mark. **And** after the test has run the commands the rule names, `check_output` passes and the patch shows the edit. This holds for each mark alone and for both at once.
7. **Given** a marked file that is on disk as it would land, or a sparse checkout whose left-out files are missing from disk, **When** `check_output` runs, **Then** it refuses neither.
8. **Given** a story that adds a `.gitattributes` that says `*.txt -diff` and edits such a file, once with an ignore rule that hides the `.gitattributes` and once without, **When** `diff` is read, **Then** the patch shows the file's old and new text. **And** where the base already says `*.txt -diff`, the patch says only that the file differs, as today.

### User Story 2 - A file that is not UTF-8 is read like any other (Priority: P2)

As an Operator, I want a story in an old project to be able to change a Latin-1 file,
so that one letter in a file does not end the story.

**Why this priority**: it needs an unusual file, but then every story of that
repository fails.

**Independent Test**: real worktrees with names and contents built from bytes that
are not UTF-8, read by the real functions.

**Acceptance Scenarios**:

1. **Given** a worktree with a file whose name is not UTF-8, once new, once committed on the branch, once deleted, once renamed and once inside an uncommitted nested repository, **When** `check_output` runs, **Then** it answers without an error and `has_diff` and `passed` are true.
2. **Given** such a file that the target's ignore rules match and that the story committed by force, once under the pattern `*.txt` and once under a pattern that itself holds the Latin-1 byte, **When** `check_output` runs, **Then** it refuses the file and writes the byte as `\xe9` in the file's name and in the rule. **And** where the plan lists the story's writes, a file with such a name that is not among them is in `undeclared_paths` in the same form.
3. **Given** a story that changes one Latin-1 letter in a text file to another, **When** `diff` is read, **Then** the patch shows the old line with `\xe9` and the new line with `\xe8`, and `check_output` weighs that patch.
4. **Given** a gate that writes a file whose name is not UTF-8, **When** `run_gates` runs, **Then** the gate is reported as having changed the worktree and names the file in the same form.
5. **Given** the results of scenarios 1, 2 and 4 and the evidence of `capture_attempt_evidence` for the same trees, **When** each name and each rule is encoded with `.encode("utf-8")`, and each result is sent as a Temporal payload and read back, **Then** nothing raises and the result is equal to the one sent.
6. **Given** a repository that already tracks a file whose name is not UTF-8, **When** the detector's `capture_start` runs, the file and a second such file change, and `compare_and_report` runs, **Then** neither raises, and the finding is in the store and names both files in the same form.
7. **Given** the same repository, **When** a spec whose plan cites one file that is on the landing branch and one that is not is validated, **Then** the check for the landing branch is not among the skipped ones, and it reports only the second file.
8. **Given** a story and a landing branch that both changed a file whose name is not UTF-8, once in different lines and once in the same line, **When** `sync_with_target` runs, **Then** the first answers `clean` and the second lists the file as conflicted, and neither raises.
9. **Given** a story whose patch is not UTF-8, **When** `diff` is read with `strict=True`, **Then** it raises `CompleteInputRefused` with the kind `INCOMPLETE_OUTPUT`, as today.
10. **Given** a worktree with only UTF-8 names and contents, including names with an accent, a space and a newline, **When** each reader runs, **Then** every name and every line is the same as before this story.

## Functional Requirements

- **FR-001**: The judge's patch MUST equal git's diff of the base against the commit salvage would make from the same worktree, before `generated_paths` and the read limit are applied, and apart from what Out of scope names. Both are read with the base's `.gitattributes`.
- **FR-002**: Reading the patch MUST NOT change the own index, and MUST NOT create one that is missing.
- **FR-003**: Only a path that does not exist counts as a missing index. When there is something at the own index's path that cannot be copied or read, `diff` MUST raise `WorktreeError`. It MUST NOT fall back to the base or to an empty index.
- **FR-009**: For a scope that owes a diff, the output check MUST refuse a file that the own index marks `assume-unchanged` or `skip-worktree` when its contents, its mode or its absence on disk would not land. It MUST add nothing for a file that an earlier rule already refused. The rule's text MUST name commands that remove either mark and both. In a sparse checkout, `skip-worktree` alone MUST NOT count.
- **FR-004**: The output check, the judge's patch, the gate's record of what it wrote, the attempt's list of changed files, the merge of the landing branch, the detector and the spec validator MUST NOT raise because a file's name or contents are not UTF-8.
- **FR-005**: Where a record, a page, a prompt or a finding names such a file or quotes such a text, each byte that is not UTF-8 MUST be written as `\x` and two hex digits. Every recorded name and rule MUST be text that can be encoded as UTF-8. A name that Ergane reads from git's own quoted output keeps git's form (see Out of scope).
- **FR-006**: A name handed back to git, or opened on disk, MUST be the file's real name and not the written form.
- **FR-007**: A complete-input read of a patch that is not UTF-8 MUST stay the typed refusal it is today.
- **FR-008**: A worktree with only UTF-8 names and contents MUST give the same records and the same patch as before, except where FR-001 changes the patch.

## Success Criteria

- **SC-001**: In no case of US1's first scenario does the branch differ from the judge's patch.
- **SC-002**: In a repository that tracks a Latin-1 file name, the check before the attempt, the output check, the gates, salvage and the merge of the landing branch all answer.

## Out of scope

- **Files that salvage itself does not save**: those of a nested repository that has
  a commit, and those left where a commit link is not checked out. The judge is not
  shown them and the branch does not carry them, so the two agree. Spec 317 names
  both cases.
- **An own index forged by hand.** A story can write an entry whose recorded time and size
  match a file that it does not match. The judge then still reads what lands, but the gates
  read the disk. `factory/git_safety.py` names cases of this kind.
- **A target that uses sparse checkout.** Git passes over edits outside the kept folders when
  it stages, so the judge is not shown them and the branch does not carry them, as today. New
  with this spec: a file inside those folders that a story marks `skip-worktree` and deletes
  is neither shown nor refused, because it looks like a left-out file. The branch keeps it.
- **A marked file that git would convert.** A file stored with Windows line endings under a
  `text` attribute differs from what git would store. If a story marks such a file, it is
  refused although nobody edited it.
- **A story that leaves its branch.** Salvage then commits somewhere else. The patch still
  equals that commit.
- **The attempt's evidence.** `git_evidence` and the gate snapshot read the tree through an
  empty index, so their list of files can still differ from the patch in these cases. They
  decide nothing.
- **A file that git takes for binary**, such as one with a NUL byte near its start. The judge is
  shown that it changed and not its text, as today.
- **A story that changes which files the base hides.** A line that says `-diff` in the base still
  counts for the story that removes it, so that story's edits of such a file show only as
  changed. A line the story adds does not count yet, so a large machine-written file it adds is
  read and weighed in full. `generated_paths` on the landing branch is the way to leave such a
  file out.
- **A carriage return in a file's contents or name.** The ordinary patch and the recorded names
  turn it into a line ending, as today. A story that only changes line endings shows the judge
  equal lines.
- **A repository whose own folder has a name that is not UTF-8.** Salvage fails there
  today and still will.
- **Guessing a text's encoding.** The judge is shown the bytes, not a translation.
- **Telling the judge what `\xe9` means.** A file that really holds those four
  characters looks the same to it.
- **The size of such a patch.** A byte that is not UTF-8 counts as the four
  characters the judge is sent.
- **Git output that is already ASCII.** Without `-z`, git writes such a name in
  quotes with octal digits. That is unchanged: in the header of a file in the patch, which
  reads `"b/caf\351.txt"`, in what Ergane reads from those headers (a file with a conflict
  marker, the largest files, the generated files), and in the list of conflicted files.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-009]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-007, FR-008]
  consumes:
    US1: [factory/verify/diffcheck.py, factory/workgraph/worktree.py]
```
