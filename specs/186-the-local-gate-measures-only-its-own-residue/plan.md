# Plan: the local gate measures only its own residue

## Implementation map

- `factory/cli/status.py:387` — `_readiness_basis` and
  `factory/cli/status.py:451` — `_repo_holding` keep the existing readiness-basis contract,
  but make `_repo_holding` verify candidate ancestors through Git instead of
  treating any `.git` path as sufficient. An invalid nearer marker must not
  prevent discovery of a higher valid repository.
- `tests/test_ergane_status.py:1120-1245` — add real filesystem/Git controls for
  an invalid `.git` directory, an invalid marker below a valid repository, a
  normal checkout, a linked worktree and an unreadable landing basis. Exercise
  the production status path rather than a duplicate path classifier.
- `tests/test_ergane_install_closing_step.py:427-451` — replace the global
  absence assertion with an identity-based before/after measurement around the
  existing closing-step seam. Preserve all schedule, registration and registry
  assertions.
- The active `/tmp` contents, historical qualification clones and runtime
  archives are evidence and explicit non-targets; do not delete them.

## Test-first sequence

1. Add a failing status regression whose controlled ancestor contains an empty
   `.git` directory but is not a Git repository. Require successful
   attestation-only output with no fetch or write.
2. Add the higher-valid-ancestor, ordinary checkout and linked-worktree
   controls. Then change the production discovery seam minimally so all
   repository shapes are distinguished by Git's answer rather than marker
   shape.
3. Add a failing closing-step regression under a controlled temp root with a
   pre-existing Ergane directory containing `specs/`. Capture path identities
   before the exercised seam and compare them with the identities afterward.
4. Add negative controls for a new surviving directory and for one old path
   disappearing while a different new path appears. Require the failure to
   name the new survivor.
5. Run both focused modules, the existing status and install controls, then the
   exact complete `uv run pytest -q` command with historical host temp
   directories left in place.

## Traps and non-goals

1. **A `.git` file can be valid.** Linked worktrees deliberately use a file,
   while this occurrence used an invalid directory. `is_dir()` is not a valid
   repair; ask Git whether the candidate is a repository.
2. **Continue walking.** An invalid closer marker can live below a real outer
   repository. Returning `None` at the first invalid marker would under-report
   observed landing.
3. **Do not hide real repository failures.** Once a valid repository is found,
   an unreadable branch or head must stay visible as a conservative degraded
   basis.
4. **Compare identities, not counts.** One old path can disappear as one new
   path leaks. Equal counts do not prove no new residue.
5. **Never clean the host to satisfy the assertion.** Preserved qualification
   clones and archives are not test output. The test owns only the delta its
   invocation creates.
6. **Keep the stories separate.** US1 changes one production read seam and its
   status tests. US2 changes only the closing-step test seam. Neither story may
   absorb the unrelated mkdtemp fixture leak, Docker work, release identity or
   CI deadline work.

## Independent qualification

After both stories land, read the exact buildout commit and verify the diff
against these two declared surfaces. Re-run both focused modules with the
controlled positive and negative cases. Leave the historical Ergane temp
directories present and run the unchanged complete `uv run pytest -q` command
to a green final summary and exit code 0. Require the exact candidate's normal
head and merge-group checks before resolving the finding.
