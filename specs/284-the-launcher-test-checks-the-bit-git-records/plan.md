# Plan: The launcher test checks the bit git records

## Reviewed source

Reviewed at `85a57c66983ab90d3241821e9de929b145e39325` on `ergane-buildout`
(#992, the v0.9.0 release commit). Recheck the anchors by symbol at your
assignment base; the line numbers are hints.

- `test_the_launcher_is_an_executable_posix_shell_script`
  (`tests/test_280_us3_the_brief_shows_the_wake.py:323`), whose first line is
  `assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755`. The module already
  imports `stat` (`tests/test_280_us3_the_brief_shows_the_wake.py:17`), and
  `LAUNCHER` is `REPO / "operator" / "wake-current.sh"`
  (`tests/test_280_us3_the_brief_shows_the_wake.py:27`).
- `operator/wake-current.sh` is committed as `100755`
  (`git ls-tree HEAD operator/wake-current.sh`).
- The suite already checks executability by bit rather than by mode in two
  places: `tests/test_219_corpus_batches.py:73` and
  `tests/test_supervision_units.py:211` both assert `st_mode & 0o111`.
- The worker unit runs with `UMask=0002`
  (`systemctl --user show -p UMask ergane-worker@<version>.service`), so a
  story worktree checks the launcher out as 0775. The parallel gate's
  `snapshot` copies each file with `shutil.copy2`
  (`scripts/ci_evidence/parallel_gate.py`), which keeps that mode, so the gate
  tests 0775.

`git grep -nE "S_IMODE\(|st_mode & 0o777" -- tests/` at the reviewed source finds
the other exact-mode assertions. Each one checks a file or directory created
with an explicit mode, by the code under test or by the test itself, such as
0600 credentials, 0700 owner directories and the 0644 container manifest. None
is a checked-out repository file, so a checkout's umask does not decide it. None of them changes.

## Dispatch

One story, one assertion. It writes one test file and its evidence, and nothing
under `factory/` or `operator/`. Build it on the registry's implementer.

## US1 design

In `test_the_launcher_is_an_executable_posix_shell_script`, replace

```python
    assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755
```

with

```python
    # Git records only the executable bit (100755); the checkout's umask sets
    # the rest, and the worker's umask makes it 0775.
    assert LAUNCHER.stat().st_mode & stat.S_IXUSR
```

Keep the second line, the `#!/bin/sh` check, and the test's name.

The two precedents above test `st_mode & 0o111`. This plan uses `stat.S_IXUSR`
on purpose: it is the bit FR-001 names, and it is the one a `100755` checkout
sets for the owner under any working umask. Do not change it to match them.

### Writes

- `tests/test_280_us3_the_brief_shows_the_wake.py`
- `specs/284-the-launcher-test-checks-the-bit-git-records/artifacts/us1-evidence.md`

Any other path needs refinement first.

## Named traps

1. **Your worktree probably shows the bug.** The worker's umask is 0002, so
   `operator/wake-current.sh` is likely 0775 in your worktree and the
   unchanged test fails there. That failure is this story's red. Record
   `stat -c %a operator/wake-current.sh` and the failing run in the evidence
   before you change the test, with your `umask`. If the file is 0755 in your worktree, record
   that and the passing run instead; the scratch-file check in trap 6 then
   carries the 0775 case.
2. **Do not `chmod` the launcher.** Leave its mode as the checkout made it. The
   point of the story is that the test passes at that mode. Changing the mode
   would hide the evidence, and git would record no change anyway.
3. **Do not change `operator/wake-current.sh`, its committed mode, or any unit
   file.** The fix is in the test.
4. **Rename no test and add none.** A module's hosted timing hint is keyed by
   its test node ids. Do not refresh `scripts/ci_evidence/hosted-timings.json`;
   a refreshed timing file written by a builder is invented evidence.
5. **Change no other mode assertion.** The other exact-mode checks in the suite
   test files the code creates with an explicit mode. They are correct as they
   are.
6. **The judge sees only the diff (D-037).** Paste into the evidence the
   launcher's mode in your worktree, the failing run before the change (trap
   1), the passing run after it, and the output of this one-line check of the
   new assertion on a scratch file at 0755, 0775 and 0644, which is
   acceptance scenario 2's evidence:
   `python3 -c 'import os,stat,tempfile; f=tempfile.NamedTemporaryFile(); print([bool(os.chmod(f.name,m) or os.stat(f.name).st_mode & stat.S_IXUSR) for m in (0o755,0o775,0o644)])'`.
   It prints `[True, True, False]`. The scratch file is not the launcher, so
   this is not the `chmod` trap 2 forbids.

## Open questions for Bryan

None. Bryan chose this fix on 2026-12-09 ("Fix the test"), over setting the
worker unit's umask.

## Refinement Record

```yaml
version: 1
reviewed_revision: 85a57c66983ab90d3241821e9de929b145e39325
stories:
  US1:
    tests:
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: replace
      assertion: test_the_launcher_is_an_executable_posix_shell_script requires the owner-execute bit on operator/wake-current.sh instead of mode exactly 0755, and still requires the first line to be exactly #!/bin/sh; every other test in the module is unchanged.
      decision: spec.md FR-001; Bryan 2026-12-09 "Fix the test"
    preserved_behavior:
    - operator/wake-current.sh and its committed mode 100755 are unchanged.
    - A launcher committed without the executable bit still fails the test.
    - Every other file-mode assertion in the suite is unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After landing, the next Ergane story dispatched on the worker passes this test in its local gate with the launcher at 0775 and no chmod.'
    writes:
    - tests/test_280_us3_the_brief_shows_the_wake.py
    - specs/284-the-launcher-test-checks-the-bit-git-records/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
