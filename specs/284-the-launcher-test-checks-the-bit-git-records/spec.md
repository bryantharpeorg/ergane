---
state: landed
---

# The launcher test checks the bit git records

## Scope and authority

`tests/test_280_us3_the_brief_shows_the_wake.py` asserts that
`operator/wake-current.sh` has mode exactly 0755. Git does not record that.
It records only whether a file is executable (`100755` against `100644`), and
a checkout sets the rest of the mode from the process umask. The factory's
worker runs with umask 0002, so every story worktree checks the launcher out
as 0775. The test then fails every local gate, whatever the story changed.
GitHub's runners use umask 0022, so the hosted check stays green and hides it.

It has failed local gates three times on two epics: once on 281 US2, and twice
on 283 US1, whose builder then asked the Operator and was told to `chmod` the
file in its worktree. On 2026-12-09 the Operator offered two fixes, setting
the worker unit's umask to 0022 or making the test check what git records, and
Bryan chose the test ("Fix the test").

This story changes that one assertion to check the owner-execute bit, which a
`100755` checkout always sets under any umask that a working host uses. It
keeps the shebang check. It does not touch the launcher, its committed mode,
the worker unit, or any other file-mode test. The other exact-mode assertions
in the suite check files that the code under test creates with an explicit
mode, so the umask does not decide them.

## User Scenarios & Testing

### User Story 1 - The launcher test passes under the worker's umask (Priority: P1)

As an Operator dispatching any Ergane story, the factory's local gate passes
`test_the_launcher_is_an_executable_posix_shell_script` when the launcher is
checked out under umask 0002, and still fails it when the launcher is not
executable.

**Independent Test**: Run the launcher-mode test in a worktree checked out under
umask 0002, where `operator/wake-current.sh` is 0775. It passes. Apply the test's
mode check to scratch files of mode 0755, 0775 and 0644. It is true, true and
false.

**Acceptance Scenarios**:

1. **Given** a checkout where `operator/wake-current.sh` has mode 0775, **When**
   `test_the_launcher_is_an_executable_posix_shell_script` runs, **Then** it
   passes.
2. **Given** scratch files of mode 0755, 0775 and 0644, **When** the test's mode
   check is applied to each, **Then** it is true, true and false.
3. **Given** the test's mode assertion, **When** it is read, **Then** it requires
   the owner-execute bit (`stat.S_IXUSR`) and compares no other permission bit,
   and the test still requires the first line to be exactly `#!/bin/sh`.
4. **Given** the story's diff, **When** it is read, **Then** it changes only that
   test's mode assertion, the comment the diff adds above it, and the story's
   evidence.
   `operator/wake-current.sh`,
   its committed mode `100755`, and the test's name are unchanged.

## Functional Requirements

- **FR-001**: `test_the_launcher_is_an_executable_posix_shell_script` MUST assert
  that `operator/wake-current.sh` has the owner-execute bit set, and MUST NOT
  compare any other permission bit. It MUST keep its name and its `#!/bin/sh`
  first-line check.
- **FR-002**: The story MUST NOT change `operator/wake-current.sh`, its committed
  mode, any systemd unit, or any other test.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002]
  consumes: {}
```
