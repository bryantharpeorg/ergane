# Plan: The judge reads exactly what would land

## Reviewed source

Reviewed at `e4446cbd349e2d661949fd20308734cbf3412d54`, which holds spec 317's code. The symbol governs and the line
is a hint (constitution Principle X).

US1:

- `factory/workgraph/worktree.py:1897` — `diff` fills a temporary index with `git read-tree <base>`, stages into it and compares it with the base.
- `factory/workgraph/worktree.py:2743` — `_stage_everything` is the one `git add -A` in the module. Salvage gives it the own index and `diff` the temporary one.
- `factory/workgraph/worktree.py:656` — `salvage` commits the own index.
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

A throwaway prototype of both stories changed about 30 lines in six files. With it,
every layout below agreed, and the name and text cases of US2 raised nothing.

## US1 design

In `diff`, replace the `read-tree` by a copy of the own index: find it as
`expand_repositories` does, and copy it into the temporary folder with its time
(`shutil.copy2`, trap 1). When there is none, start from an empty index, because that
is what salvage would do. Everything after that stays.

The docstring explains why the index is filled from the base. Rewrite that part: the
index starts as the own index because that is what salvage commits. The own index
holds the tracked files too, so an ignore rule still fabricates no deletion.

### Layout table

Each row is one case of one parametrized test (US1-S1 and US1-S4). The base holds
`a.py`, `dir/f.txt`, `old.log` and a commit link `sub`.

| Case | What the story does |
| --- | --- |
| link to files | removes `sub`, writes `sub/n.py`, runs `git rm --cached sub`, commits |
| files to repository | runs `git rm -r --cached dir`, makes `dir` a repository, commits inside it |
| new repository with a commit | makes a new folder one |
| new repository with no commit | makes a new folder one, with a file |
| ignored, untouched | adds `*.log` to `.gitignore`, and one ordinary file |
| ignored, dropped | the same, and runs `git rm --cached old.log` |
| ignored, forced | ignores `*.tmp`, and force-adds `x.tmp` |
| marked unchanged | runs `git update-index --assume-unchanged a.py`, edits it |
| marked skip-worktree | the same with `--skip-worktree` |
| staged, then edited | adds a new file, then writes it again |
| conflicted | merges a branch that changed `a.py` too, and leaves the conflict |
| no index | deletes the own index file, and writes a new file |
| ordinary | edits one file, deletes one, adds one |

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
the strict branch as it is (FR-007).

**Records hold the written form.** Apply `printable` where a record is made, after
every rule has read the real name:

- in `check_output`, to each violation's path and each undeclared path;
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
   and JSON hides it. It raises later, when a prompt, a page or the findings store
   is written. Assert with `name.encode("utf-8")`.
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

US1: about 10 lines of code and one test module, 12 to 20 KB with evidence. US2:
about 25 lines in six files and one test module, 20 to 30 KB. If either passes 60 KB,
stop and ask rather than trimming.

## Refinement Record

```yaml
version: 1
reviewed_revision: e4446cbd349e2d661949fd20308734cbf3412d54
stories:
  US1:
    tests:
    - path: tests/test_319_us1_the_patch_is_what_would_land.py
      status: new
      disposition: add
      assertion: For every layout of the plan's table the patch equals git's diff of the base against the salvage commit, the own index keeps its bytes, a second read gives the same patch, a missing index stays missing, and an unreadable one raises WorktreeError.
      decision: spec.md FR-001 to FR-003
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
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A worktree whose own index agrees with the base for every path the story did not change gives the patch it gave before.
    - generated_paths, the read limit and the strict read apply to the patch as before.
    checks:
      development:
      - uv run pytest -q -p no:cacheprovider tests/test_319_us1_the_patch_is_what_would_land.py tests/test_worktree.py tests/test_317_us1_an_uncommitted_nested_repository_is_saved.py tests/test_nested_repository_filter.py tests/test_diff_size.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. Reaches builders only with a later worker deploy, which needs its own yes.'
    writes:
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
      assertion: Names and contents that are not UTF-8 raise nothing in the output check, the patch, the gate's record, the attempt evidence, the detector or the spec validator; each is recorded with the byte as an escape, encodes as UTF-8 and survives a Temporal payload; ordinary names and texts are unchanged.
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
    - path: tests/test_anchor_resolution.py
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
      - uv run pytest -q -p no:cacheprovider tests/test_319_us2_a_file_that_is_not_utf8.py tests/test_diffcheck.py tests/test_diff_hygiene.py tests/test_diff_size.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_attestation_git_evidence.py tests/test_us1_detector.py tests/test_anchor_resolution.py tests/test_worktree.py tests/test_final_sweep.py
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
