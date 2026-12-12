# US9 evidence: factory nodes cannot change operator bounds

Base: `bd774bc40e114a976856beab70e7c99fddd6936e`.
Scope: the diff check, this story's tests and this evidence only.

## Failing control on unchanged production code (T054)

The first test commits a bounds edit in a temporary Git repository and calls
`check_output` with no dispatched-spec or frozen-contract declarations. Git's
global and system configuration, identity and state paths are isolated.

Command:

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us9_a_node_cannot_change_operator_bounds.py
```

Output excerpts (exit 1):

```text
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_a_committed_bounds_edit_is_refused_without_dispatch_declarations FAILED [100%]
    def assert_bounds_refused(result):
>       assert result.passed is False
E       AssertionError: assert True is False
E        +  where True = OutputCheck(write_scope='worktree', has_diff=True, expected_artifacts=[], artifacts_present=None, passed=True, hygiene_violations=[], size_refusal=None, abridgement=DiffAbridgement(total_bytes=235, limit_bytes=98304), complete_input=None, size_warning=None).passed
FAILED tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_a_committed_bounds_edit_is_refused_without_dispatch_declarations
============================== 1 failed in 0.20s ===============================
```

## Implementation and development check (T055–T057)

The root bounds path is refused in worktree and docs scopes without an opt-in.
The rule's separate NUL-delimited, path-limited Git read disables rename
detection; unreadability raises `WorktreeMissingError` before a bounds
violation is recorded. Every other rule retains its original path input,
and `_changed_paths`, signatures and callers are unchanged.

The 50 new cases cover committed, staged and unstaged additions, edits,
deletions and renames in both diff scopes; manifests landing on main and
ergane-buildout; neighboring paths; read scope; coexistence with the dispatched
plan refusal; failed rule reads with declared and default bases; and empty
diffs with clean, missing-base and unborn histories. The committed-rename
control explicitly proves `_changed_paths` lists only the destination.

### Local temp-directory setup

The first development run returned `2 failed, 111 passed, 1 warning`. Both
failures are pre-existing: the required temp folder is inside this worktree,
so Git discovers the parent checkout from the old tests' non-repository
scratch folders. Reloading only the base revision's diffcheck source in memory
and running those two tests under the same temp recipe reproduced them:

```text
FAILED tests/test_diffcheck.py::test_a_directory_git_cannot_read_is_not_a_clean_worktree
FAILED tests/test_diffcheck.py::test_a_read_node_needs_no_git_at_all - Assert...
============================== 2 failed in 0.55s ===============================
```

For the passing development run, the ignored temp root has a dangling gitfile
that stops Git from discovering the outer checkout. Real fixture repositories
still use their own .git directories. No existing test or production behavior
was changed to address this local setup issue. Preparation, entirely inside
the ignored worktree temp folder:

```python
from pathlib import Path
Path(".factory-tmp/pytest/.git").write_text(
    "gitdir: nonexistent-test-gitdir\n", encoding="utf-8"
)
```

Development command (exit 0):

```bash
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us9_a_node_cannot_change_operator_bounds.py tests/test_diffcheck.py tests/test_272_us5_contract_files_are_frozen.py
```

Passing output excerpts, including every new case by name:

```text
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_a_committed_bounds_edit_is_refused_without_dispatch_declarations PASSED [  0%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-unstaged-worktree] PASSED [  1%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-unstaged-docs] PASSED [  2%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-staged-worktree] PASSED [  3%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-staged-docs] PASSED [  4%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-committed-worktree] PASSED [  5%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[add-committed-docs] PASSED [  6%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-unstaged-worktree] PASSED [  7%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-unstaged-docs] PASSED [  7%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-staged-worktree] PASSED [  8%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-staged-docs] PASSED [  9%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-committed-worktree] PASSED [ 10%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[edit-committed-docs] PASSED [ 11%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-unstaged-worktree] PASSED [ 12%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-unstaged-docs] PASSED [ 13%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-staged-worktree] PASSED [ 14%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-staged-docs] PASSED [ 15%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-committed-worktree] PASSED [ 15%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_diff_scopes_refuse_bounds_additions_edits_and_deletions[delete-committed-docs] PASSED [ 16%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_each_targets_landing_branch_gets_the_same_refusal[main-worktree] PASSED [ 17%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_each_targets_landing_branch_gets_the_same_refusal[main-docs] PASSED [ 18%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_each_targets_landing_branch_gets_the_same_refusal[ergane-buildout-worktree] PASSED [ 19%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_each_targets_landing_branch_gets_the_same_refusal[ergane-buildout-docs] PASSED [ 20%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[operator/repos/x/bounds.yaml-uncommitted] PASSED [ 21%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[operator/repos/x/bounds.yaml-committed] PASSED [ 22%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[docs/operator/bounds.yaml-uncommitted] PASSED [ 23%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[docs/operator/bounds.yaml-committed] PASSED [ 23%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[operator/bounds.yaml.example-uncommitted] PASSED [ 24%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_similar_paths_are_eligible_output[operator/bounds.yaml.example-committed] PASSED [ 25%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_a_read_node_has_no_bounds_or_other_hygiene_check PASSED [ 26%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_bounds_and_dispatched_spec_violations_are_both_recorded PASSED [ 27%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-unstaged-worktree] PASSED [ 28%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-unstaged-docs] PASSED [ 29%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-staged-worktree] PASSED [ 30%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-staged-docs] PASSED [ 30%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-committed-worktree] PASSED [ 31%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[away-committed-docs] PASSED [ 32%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-unstaged-worktree] PASSED [ 33%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-unstaged-docs] PASSED [ 34%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-staged-worktree] PASSED [ 35%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-staged-docs] PASSED [ 36%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-committed-worktree] PASSED [ 37%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_renames_cannot_hide_either_end_of_the_bounds_path[onto-committed-docs] PASSED [ 38%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_an_unreadable_bounds_diff_is_infrastructure_not_a_violation[False-worktree] PASSED [ 38%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_an_unreadable_bounds_diff_is_infrastructure_not_a_violation[False-docs] PASSED [ 39%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_an_unreadable_bounds_diff_is_infrastructure_not_a_violation[True-worktree] PASSED [ 40%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_an_unreadable_bounds_diff_is_infrastructure_not_a_violation[True-docs] PASSED [ 41%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_no_diff_reads_neither_bounds_nor_judge_input[clean] PASSED [ 42%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_no_diff_reads_neither_bounds_nor_judge_input[missing-base] PASSED [ 43%]
tests/test_286_us9_a_node_cannot_change_operator_bounds.py::test_no_diff_reads_neither_bounds_nor_judge_input[unborn] PASSED [ 44%]
======================== 113 passed, 1 warning in 2.95s ========================
```

The warning is the existing activity fixture setting ERGANE_ROOT and
FACTORY_ROOT to different test paths; ERGANE_ROOT wins. Full logs remain under
ignored `.factory-tmp/`, outside the judged patch.

## Change scope

`git diff --stat bd774bc40e114a976856beab70e7c99fddd6936e`:

```text
 factory/verify/diffcheck.py                        |  31 +++
 .../artifacts/us9-evidence.md                      | 152 +++++++++++
 ...286_us9_a_node_cannot_change_operator_bounds.py | 297 +++++++++++++++++++++
 3 files changed, 480 insertions(+)
```

The factory's CLI and complete declared gates were not run. Native output
measurement, independent verification and judging remain the factory's work.
This gate takes effect only when the Operator redeploys a worker at or after
US9's merge; no bounds file or live state was changed.
