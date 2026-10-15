# US1 output check evidence

Captured with `check_output(worktree, "worktree", base_ref=base,
dispatched_spec_dir="specs/137-a-node-cannot-move-the-bar-it-is-measured-against")`
against one real fixture repository and attached node worktree. The base commits
both specs. Each state writes identical bytes and then restores the initial state
before the next check. The following JSON records are pasted tool output:

```jsonl
{"changed_path": "specs/137-a-node-cannot-move-the-bar-it-is-measured-against/spec.md", "record": {"abridgement": {"limit_bytes": 98304, "total_bytes": 498}, "artifacts_present": null, "complete_input": null, "expected_artifacts": [], "has_diff": true, "hygiene_violations": [{"path": "specs/137-a-node-cannot-move-the-bar-it-is-measured-against/spec.md", "rule": "dispatched spec: specs/137-a-node-cannot-move-the-bar-it-is-measured-against/"}], "passed": false, "size_refusal": null, "write_scope": "worktree"}}
{"changed_path": "specs/137-a-node-cannot-move-the-bar-it-is-measured-against/evidence/us1-report.txt", "record": {"abridgement": {"limit_bytes": 98304, "total_bytes": 518}, "artifacts_present": null, "complete_input": null, "expected_artifacts": [], "has_diff": true, "hygiene_violations": [], "passed": true, "size_refusal": null, "write_scope": "worktree"}}
{"changed_path": "specs/137-a-node-cannot-move-the-bar-it-is-measured-against/attempt-report-us1.md", "record": {"abridgement": {"limit_bytes": 98304, "total_bytes": 510}, "artifacts_present": null, "complete_input": null, "expected_artifacts": [], "has_diff": true, "hygiene_violations": [], "passed": true, "size_refusal": null, "write_scope": "worktree"}}
{"changed_path": "specs/137-a-node-cannot-move-the-bar-it-is-measured-against/artifacts/us1-evidence.md", "record": {"abridgement": {"limit_bytes": 98304, "total_bytes": 526}, "artifacts_present": null, "complete_input": null, "expected_artifacts": [], "has_diff": true, "hygiene_violations": [], "passed": true, "size_refusal": null, "write_scope": "worktree"}}
{"changed_path": "specs/another-feature/spec.md", "record": {"abridgement": {"limit_bytes": 98304, "total_bytes": 308}, "artifacts_present": null, "complete_input": null, "expected_artifacts": [], "has_diff": true, "hygiene_violations": [], "passed": true, "size_refusal": null, "write_scope": "worktree"}}
```
