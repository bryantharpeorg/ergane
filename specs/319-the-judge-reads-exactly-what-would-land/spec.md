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
| Edits a file it marked `assume-unchanged` or `skip-worktree` | the edit | nothing |
| Has lost its own index | its files | its files, and the removal of a commit link that is not checked out |

The first two rows and the last pass the output check. So a change lands that no judge has
read.

**A name or a text that is not UTF-8 ends the story.** Old projects hold such
files, for example a text saved as Latin-1. Measured the same way:

- A changed file with such a name makes the output check raise.
- A changed file with such contents makes the judge's patch raise. The output check
  reads that patch too, to weigh it, so it raises as well.
- A gate that writes a file with such a name makes the gate's own check raise.
- Once a repository tracks such a name, the check that runs before every attempt
  raises. No story of that repository can start its agent. Validating a spec whose
  plan cites files raises too.

None of these is a verdict on the work. Each ends the story.

## The rule

1. The judge's patch is what salvage would add to the branch, no more and no less.
2. A name or a text that is not UTF-8 is read like any other. Each byte that is not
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

1. **Given** each layout in the plan's layout table, **When** `diff` is read and `salvage` then runs, **Then** the patch is the same text as git's own diff of the base against the salvage commit.
2. **Given** a base that holds a commit link and a story that replaced it with an ordinary file and committed, **When** `diff` is read, **Then** the patch shows the link's removal and the file's contents.
3. **Given** a file tracked at the base that a new ignore rule matches and that the story did not touch, **When** `diff` is read, **Then** the patch does not mention it.
4. **Given** each layout, **When** `diff` is read, **Then** the own index file holds the same bytes as before, and a second read gives the same patch. **And** a worktree whose own index is missing still has none.
5. **Given** a worktree whose own index git cannot read, **When** `diff` runs, **Then** it raises `WorktreeError` with the worktree's path, and gives no patch.

### User Story 2 - A file that is not UTF-8 is read like any other (Priority: P2)

As an Operator, I want a story in an old project to be able to change a Latin-1 file,
so that one letter in a file does not end the story.

**Why this priority**: it needs an unusual file, but then every story of that
repository fails.

**Independent Test**: real worktrees with names and contents built from bytes that
are not UTF-8, read by the real functions.

**Acceptance Scenarios**:

1. **Given** a worktree with a file whose name is not UTF-8, once new, once committed on the branch, once deleted, once renamed and once inside an uncommitted nested repository, **When** `check_output` runs, **Then** it answers without an error and `has_diff` and `passed` are true.
2. **Given** such a file that the target's ignore rules match and that the story committed by force, **When** `check_output` runs, **Then** it refuses the file under that rule and names it with the byte written as `\xe9`. **And** where the plan lists the story's writes, a file with such a name that is not among them is in `undeclared_paths` in the same form.
3. **Given** a story that changes one Latin-1 letter in a text file to another, **When** `diff` is read, **Then** the patch shows the old line with `\xe9` and the new line with `\xe8`, and `check_output` weighs that patch.
4. **Given** a gate that writes a file whose name is not UTF-8, **When** `run_gates` runs, **Then** the gate is reported as having changed the worktree and names the file in the same form.
5. **Given** the results of scenarios 1, 2 and 4 and the evidence of `capture_attempt_evidence` for the same trees, **When** each is encoded as UTF-8 text and as a Temporal payload and read back, **Then** nothing raises and the result is equal to the one sent.
6. **Given** a repository that already tracks a file whose name is not UTF-8, **When** the detector's `capture_start` runs, the file and a second such file change, and `compare_and_report` runs, **Then** neither raises, and the finding is in the store and names both files in the same form.
7. **Given** the same repository, **When** a spec whose plan cites an ordinary file there is validated, **Then** the check that the file is on the landing branch gives its normal answer.
8. **Given** a worktree with only UTF-8 names and contents, including names with an accent, a space and a newline, **When** each reader runs, **Then** every name and every line is the same as before this story.

## Functional Requirements

- **FR-001**: The judge's patch MUST equal git's diff of the base against the commit salvage would make from the same worktree, before `generated_paths` and the read limit are applied.
- **FR-002**: Reading the patch MUST NOT change the own index, and MUST NOT create one that is missing.
- **FR-003**: When git cannot read the own index, `diff` MUST raise `WorktreeError`. It MUST NOT fall back to the base.
- **FR-004**: The output check, the judge's patch, the gate's record of what it wrote, the attempt's list of changed files, the detector and the spec validator MUST NOT raise because a file's name or contents are not UTF-8.
- **FR-005**: Where a record, a page, a prompt or a finding names such a file or quotes such a text, each byte that is not UTF-8 MUST be written as `\x` and two hex digits. Every recorded name MUST be text that can be encoded as UTF-8.
- **FR-006**: A name handed back to git, or opened on disk, MUST be the file's real name and not the written form.
- **FR-007**: A complete-input read of a patch that is not UTF-8 MUST stay the typed refusal it is today.
- **FR-008**: A worktree with only UTF-8 names and contents MUST give the same records and the same patch as before, except where FR-001 changes the patch.

## Success Criteria

- **SC-001**: No layout in the plan's table gives a branch that differs from the judge's patch.
- **SC-002**: A repository that tracks a Latin-1 file name can run a story from start to landing.

## Out of scope

- **Files that salvage itself does not save**: those of a nested repository that has
  a commit, and those left where a commit link is not checked out. The judge is not
  shown them and the branch does not carry them, so the two agree. Spec 317 names
  both cases.
- **A gate that reads the worktree and not the branch.** A file marked
  `assume-unchanged` is still on disk when the gates run.
- **Guessing a text's encoding.** The judge is shown the bytes, not a translation.
- **Telling the judge what `\xe9` means.** A file that really holds those four
  characters looks the same to it.
- **The size of such a patch.** A byte that is not UTF-8 counts as the four
  characters the judge is sent.
- **Git output that is already ASCII.** Without `-z`, git writes such a name in
  quotes with octal digits. That is unchanged, also inside the patch, where the
  header of a file reads `"b/caf\351.txt"`.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-007, FR-008]
  consumes:
    US1: [factory/workgraph/worktree.py]
```
