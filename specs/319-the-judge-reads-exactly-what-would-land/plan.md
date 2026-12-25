# Plan: The judge reads exactly what would land

## Reviewed source

Reviewed at `1f5aa27e1d9c18286938d771265ad3d0c4826c46`, which holds spec 317's code. The symbol governs and the line
is a hint (constitution Principle X).

US1:

- `factory/workgraph/worktree.py:1897` — `diff` fills a temporary index with `git read-tree <base>`, stages into it and compares it with the base.
- `factory/workgraph/worktree.py:2743` — `_stage_everything` is the one `git add -A` in the module. Salvage gives it the own index and `diff` the temporary one.
- `factory/workgraph/worktree.py:656` — `salvage` commits the own index.
- `NESTED_UNREAD` (`factory/git_safety.py:49`) is the `--ignore-submodules=dirty` that the other diffs of a worktree in the package pass.
- `factory/verify/diffcheck.py:199` — `check_output` collects the violations. `factory/verify/diffcheck.py:638` — `manifest_violations` already refuses one hidden file, the gate manifest, with a rule of its own.
- `factory/git_safety.py:21` — the module docstring says that nothing covers a file marked with `git update-index --assume-unchanged`.
- `factory/nested_repositories.py:86` — `expand_repositories` already copies the own index and shows how to find it: `git rev-parse --git-path index`, which answers relative to the worktree or absolutely.

US2, where git's output is decoded strictly today:

- `factory/verify/diffcheck.py:1041` — `_git`, behind every name the output check reads. `factory/verify/diffcheck.py:982` — `_ignore_matches` also sends names back to git through it.
- `factory/workgraph/worktree.py:1897` — `diff` decodes the patch. `factory/workgraph/worktree.py:2607` — `_git` is the module's text helper, and `factory/spec/anchors.py:515` — `_tree_paths` lists a commit's files through it.
- `factory/verify/worktree_snapshot.py:109` — `changes_between` lists what a gate wrote, through `factory/verify/worktree_snapshot.py:150` — `_git`.
- `factory/workgraph/detector.py:190` — `_git`, behind `factory/workgraph/detector.py:568` — `capture_start`, which runs before every attempt, and the comparison after it.

US2, where names are recorded:

- `factory/verify/diffcheck.py:199` — `check_output` builds the `OutputCheck` record.
- `factory/verify/git_evidence.py:72` — `_file_manifest` already reads such names, but records them with characters that UTF-8 text cannot hold.
- `factory/workgraph/detector.py:477` — `_build_finding` writes names into a finding, and the findings store refuses such characters.

A throwaway prototype of both stories added about 60 lines in six files. With it, every
case below agreed, and the name and text cases of US2 raised nothing. The existing modules of
the two development commands passed, except one sandbox test that also fails on unchanged code
when the code lies under `/tmp`, as the prototype did.

## US1 design

All of it is in `factory/workgraph/worktree.py`, apart from the call in `check_output`.

**1. The tree that would land.** Add a helper that takes the worktree and the temporary
folder's index path, and returns a tree id:

- find the own index as `expand_repositories` does (trap 2);
- when `os.path.lexists` says something is there, copy it with `shutil.copy2` (trap 1), and
  turn an `OSError` into a `WorktreeError` that names the worktree. When nothing is there,
  start from no index, because that is what salvage would do;
- run `_stage_everything` on the copy, then `git write-tree`.

**2. The patch.** `diff` compares two trees and no longer an index with a commit:
`git diff --ignore-submodules=dirty <base> <tree>`, with `NESTED_UNREAD` for that option and
`--attr-source=<base>` before the word `diff`. All three parts matter. A diff that involves an index trusts the recorded time and size of an entry, and
may then read the text from disk (trap 14). Without the option, one line in `.gitmodules` hides a
moved commit link. Without the last one, git reads every `.gitattributes` from the disk, ignored
ones too, and `*.py -diff` in one turns an edit into `Binary files differ`. What follows (`strict`, `generated_paths`, the read limit) stays.

**3. The marked files.** Add a public function there that returns the names FR-009 is about:

- read `git ls-files -v -z`. A lower-case letter means `assume-unchanged`, and `S` means
  `skip-worktree`. Leave out `S` when `git config --bool core.sparseCheckout` is true. When no
  name is left, answer at once: that is every ordinary story;
- otherwise fill a second temporary index with `git read-tree <tree>`, which carries no marks,
  and run `git -c diff.autoRefreshIndex=true diff --ignore-submodules=dirty --name-only -z`
  against the disk. Where that setting is off, git would otherwise name every file. Return the names
  that are both marked and in that answer, through `os.fsdecode`.

`check_output` calls it for `DIFF_SCOPES` after the ownership rules, turns a `WorktreeError`
into its `WorktreeMissingError`, and adds a violation for each name that no other violation
already carries. The rule is this text, which fits the 160 characters that a page shows:

```text
marked for git to skip, and not what would land: run git update-index --no-skip-worktree, then git update-index --no-assume-unchanged, on this file
```

It names two commands on purpose. Given both options at once, `git update-index` acts on the
first kind only, says nothing and exits 0. The builder would be refused again (trap 18).

**4. The words that are now wrong.** Rewrite the part of `diff`'s docstring that says the index
starts from the base. An unchanged tracked file that a new rule matches is still no deletion,
because the own index holds the tracked files too. In `factory/git_safety.py`, take the marked
file out of "no setting covers" and name the output check instead. In
`factory/verify/worktree_snapshot.py`, the docstring says the snapshot holds exactly what the
patch can carry. Say that the patch starts from the own index and the snapshot from an empty one.

### The cases of US1-S1

One parametrized test, with one id for each letter. The base holds `a.py`, `dir/f.txt`,
`old.log` and a commit link `sub`.

| Case | What the story does |
| --- | --- |
| a | removes `sub`, writes `sub/n.py`, runs `git rm --cached sub`, commits |
| b | runs `git rm -r --cached dir`, makes `dir` a repository, commits inside it |
| c, d | makes a new folder a repository: with a commit, and with a file and no commit |
| e | adds `*.log` to `.gitignore`, and one ordinary file |
| f | the same, and runs `git rm --cached old.log` |
| g | ignores `*.tmp`, and force-adds `x.tmp` |
| h, i | runs `git update-index` with the mark on `a.py`, then edits it |
| j | commits a changed `a.py`, marks it, writes the base's text back |
| k, l | runs `git update-index --cacheinfo 160000,<other id>,sub`. In k the base holds the `.gitmodules`, in l the story adds it |
| m | adds a new file, then writes it again |
| n | merges a branch that changed `a.py` too, and leaves the conflict |
| o | deletes the own index file, and writes a new file |
| p | edits one file, deletes one, adds one |

Compare with `git diff --ignore-submodules=dirty <base> <salvage commit>`, with
`--attr-source=<base>` before `diff`. Without `--ignore-submodules=dirty` the comparison is blind
in cases k and l, just as the patch is today.

**The decision.** D-062 says to "seed the scratch index from the frozen base". The base still
decides what the patch is compared with, but no longer what the index starts from. The Operator
adds the entry that says so to `docs/decisions.md` in the change that sets this spec to `ready`.
A builder does not write that file.

## US2 design

**One helper writes a name down.** Put `printable(text)` in
`factory/nested_repositories.py`, which both packages can import (trap 3). It turns
each byte that is not UTF-8 into `\x` and two digits:
`text.encode("utf-8", errors="surrogateescape").decode("utf-8", errors="backslashreplace")`.

**Names that go back to git keep their bytes.** In `diffcheck._git` and the
detector's `_git`, replace `text=True` by `encoding="utf-8",
errors="surrogateescape"`. That decodes and encodes a name without loss, so
`check-ignore`, `hash-object` and `Path` all get the real one.

**Output that is only read or recorded is written down at once.** In
`worktree._git` and `worktree_snapshot._git`, use `encoding="utf-8",
errors="backslashreplace"`. In `diff`, decode the ordinary patch the same way. Leave
the strict branch as it is (FR-007). `worktree._git` is also what runs the merge in
`sync_with_target`, where git prints `Auto-merging <name>` with the raw bytes, also with
`--quiet`.

**Two callers of `worktree._git` read a folder's name from it**: both loop over
`git worktree list --porcelain`. An escape there would name a folder that does not exist (FR-006).
Read those two with `os.fsdecode(_git_bytes(...))`.

**Records hold the written form.** Apply `printable` where a record is made, after
every rule has read the real name:

- in `check_output`, to each violation's path **and rule**, and to each undeclared path. The rule
  of an ignored file quotes the pattern, which can hold such a byte too;
- in `_file_manifest`, to `path` and `old_path`, after the lookup in the binary set;
- in `_build_finding`, to the summary, the refs and the notes.

## Named traps

1. **Copy the index with its time.** Git compares each entry's time with the index
   file's own time to decide which files to read again. A copy with a new time could
   make a file edited at the last moment look unchanged. A missed edit could not be
   reproduced here, but `copy2` costs nothing.
2. **`git rev-parse --git-path index` answers differently.** In a linked worktree it
   is an absolute path, in a plain repository a relative one. `path / answer` is right for
   both. Tests use both.
3. **The import cycle.** `factory/workgraph/worktree.py` imports
   `factory.verify.gates`. So nothing under `factory/verify` may import
   `factory.workgraph.worktree` at the top. `factory/nested_repositories.py` imports
   neither, which is why the helper goes there.
4. **Write the name down last.** A name in the written form matches no ignore rule and
   opens no file. `_ignore_matches` looks its answers up by name, so its question and
   its answer have to be decoded alike.
5. **A character that UTF-8 cannot hold passes many checks.** Python prints it in a list,
   and JSON hides it, so a Temporal payload carries it without a word. It raises later, when a
   prompt, a page or the findings store is written. Assert with `.encode("utf-8")`, on the rule
   as well as the name.
6. **`subprocess` encodes `input` too.** `diffcheck._git` sends names on standard
   input. `encoding` and `errors` apply to both directions, so one change covers it.
7. **Do not decode git's messages.** Keep on asserting exit codes and Ergane's own
   words (constitution Principle II).
8. **Building such a file in a test.** Write names with `os.fsdecode(b"caf\xe9.txt")`
   and contents with `write_bytes`. Some file systems refuse such names; the ones the gates
   use accept them, so do not skip the test.
9. **The size count.** `factory/verify/diffbounds.py` counts the patch as the judge
   gets it. Do not count the original bytes instead.
10. **Enforcement words.** `tests/test_final_sweep.py` refuses "cap", "budget", "quota",
    "throttle", "breach", "enforce", "exceed" and their inflections in the code under
    `factory/`.
11. **A test folder inside this checkout is not outside git.** Some tests in
    `tests/test_diffcheck.py` need a folder that belongs to no repository. Do not
    point `--basetemp` at a folder in the worktree.
12. **Run the development command, not the whole suite.** The factory runs the declared
    gate after you stop. Do not run `ergane` or `temporal` at any point.
13. **The judge sees only the diff and the gate results.** Name each test after its
    scenario, for example `test_us1_s2_...`.

14. **An index can vouch for text it does not hold.** `git diff --cached <base>` reads the file on
    disk when the entry's time and size match it. That is how today's patch can show the old text of
    a file whose committed text is different (case j). Compare trees.
15. **Do not compare every file with the disk.** An early version of FR-009 did, and refused every
    story in a sparse checkout, whose left-out files are missing by design. Look only at marked
    names. A story may not be refused for what the repository's setup does.
16. **US1-S7 needs a mark on an unchanged file.** Without any mark the function ends at its first
    answer, and the test would prove nothing.
17. **Build the base and the worktree in one helper** inside the test module, as
    `tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py` does.

18. **US1-S6 has to run what the rule says.** Take the commands out of the recorded rule, not from
    the test's own knowledge, for each mark and for a file with both.
19. **Use the option `--attr-source`, not the variable `GIT_ATTR_SOURCE`.** Both need git 2.41 or
    newer. An older git refuses the option, and `diff` raises. It ignores the variable without a
    word, and the text would be hidden again. Ergane's container has a newer one.

US1: about 45 lines of code in four files and one test module, 25 to 35 KB with evidence. US2:
about 30 lines in six files and one test module, 25 to 35 KB. If either passes 60 KB,
stop and ask rather than trimming.

## Refinement Record

```yaml
version: 1
reviewed_revision: 1f5aa27e1d9c18286938d771265ad3d0c4826c46
stories:
  US1:
    tests:
    - path: tests/test_319_us1_the_patch_is_what_would_land.py
      status: new
      disposition: add
      assertion: For every case of US1-S1 the patch equals git's diff of the base against the salvage commit, the own index keeps its bytes, a second read gives the same patch, a missing index stays missing, and an unreadable one raises WorktreeError. A marked file that would not land as it is on disk is refused by name, and the commands in the rule cure it; an unchanged marked file and a sparse checkout are not refused. A .gitattributes of the story hides no text.
      decision: spec.md FR-001 to FR-003 and FR-009
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: The patch holds committed, staged and untracked work, leaves ignored files out, fabricates no deletion for a tracked file a new rule matches, and changes nothing in the worktree.
      decision: docs/decisions.md D-027
    - path: tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py
      status: existing
      disposition: preserve
      assertion: An uncommitted nested repository is judged as the files it holds.
      decision: specs/317 FR-003
    - path: tests/test_nested_repository_filter.py
      status: existing
      disposition: preserve
      assertion: Reading a nested repository runs no program its configuration names.
      decision: specs/317 FR-008
    - path: tests/test_diff_hygiene.py
      status: existing
      disposition: preserve
      assertion: A hidden edit of the gate manifest is refused once, with the manifest's own rule.
      decision: spec.md FR-009
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A story that changes no .gitattributes, and whose own index agrees with the base for every path it did not change, gets the patch it got before.
    - generated_paths, the read limit and the strict read apply to the patch as before.
    - A worktree with no marked file gets the violations it got before.
    checks:
      development:
      - uv run pytest -q -p no:cacheprovider tests/test_319_us1_the_patch_is_what_would_land.py tests/test_worktree.py tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py tests/test_nested_repository_filter.py tests/test_diffcheck.py tests/test_diff_hygiene.py tests/test_diff_size.py tests/test_a_merged_landing_branch_is_not_the_nodes_edit.py tests/test_238_complete_review_input.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Reaches builders only with a later worker deploy, which needs its own yes.'
    writes:
    - factory/git_safety.py
    - factory/verify/diffcheck.py
    - factory/verify/worktree_snapshot.py
    - factory/workgraph/worktree.py
    - tests/test_319_us1_the_patch_is_what_would_land.py
    - specs/319-the-judge-reads-exactly-what-would-land/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_319_us2_a_file_that_is_not_utf8.py
      status: new
      disposition: add
      assertion: Names and contents that are not UTF-8 raise nothing in the output check, the patch, the gate's record, the attempt evidence, the merge of the landing branch, the detector or the spec validator; each is recorded with the byte as an escape, encodes as UTF-8 and survives a Temporal payload; ordinary names and texts are unchanged.
      decision: spec.md FR-004 to FR-008
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: The output check's verdicts, and its error for a folder git cannot read, are unchanged.
      decision: spec.md FR-008
    - path: tests/test_diff_hygiene.py
      status: existing
      disposition: preserve
      assertion: The ignore rules and the runtime roots refuse the same paths with the same rule text.
      decision: spec.md FR-008
    - path: tests/test_a_gate_that_writes_does_not_pass.py
      status: existing
      disposition: preserve
      assertion: A gate that writes into the worktree is reported with the paths it wrote.
      decision: spec.md FR-008
    - path: tests/test_attestation_git_evidence.py
      status: existing
      disposition: preserve
      assertion: The attempt evidence lists every changed file with its status.
      decision: spec.md FR-008
    - path: tests/test_us1_detector.py
      status: existing
      disposition: preserve
      assertion: The detector names a path the attempt changed in the target.
      decision: spec.md FR-008
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: A complete-input patch that is not UTF-8 stays a typed refusal.
      decision: spec.md FR-007
    - path: tests/test_worktree_us2_landing.py
      status: existing
      disposition: preserve
      assertion: Taking in the landing branch reports a clean merge or its conflicted files.
      decision: spec.md FR-008
    - path: tests/test_spec_validate_landing_reachability.py
      status: existing
      disposition: preserve
      assertion: The validator tells a file on the landing branch from one that is not.
      decision: spec.md FR-008
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: The patch and the text helper answer as before for UTF-8 output.
      decision: spec.md FR-008
    preserved_behavior:
    - A complete-input patch that is not UTF-8 is refused with INCOMPLETE_OUTPUT.
    - Names with an accent, a space or a newline are recorded as they are today.
    checks:
      development:
      - uv run pytest -q -p no:cacheprovider tests/test_319_us2_a_file_that_is_not_utf8.py tests/test_diffcheck.py tests/test_diff_hygiene.py tests/test_diff_size.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_attestation_git_evidence.py tests/test_us1_detector.py tests/test_238_complete_review_input.py tests/test_spec_validate_landing_reachability.py tests/test_worktree.py tests/test_worktree_us2_landing.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Reaches builders only with a later worker deploy, which needs its own yes.'
    writes:
    - factory/nested_repositories.py
    - factory/verify/diffcheck.py
    - factory/verify/git_evidence.py
    - factory/verify/worktree_snapshot.py
    - factory/workgraph/detector.py
    - factory/workgraph/worktree.py
    - tests/test_319_us2_a_file_that_is_not_utf8.py
    - specs/319-the-judge-reads-exactly-what-would-land/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
