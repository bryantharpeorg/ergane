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
