# US1 admission evidence

The refusal default is independently defined as `96 * 1024`; the preferred
value is `DIFF_PREFERRED_BYTES = 64 * 1024`. Production manifest tests load the
root `ergane.yaml` directly and retain its 98,304 declaration, accept 65,536,
and refuse bool/null under `diff_refusal_bytes_type` and nonpositive integers
under `diff_refusal_bytes_min`.

`check_output` reads one production scratch-index patch and measures one
`assembled` result. Warning and refusal use its same sections and bounded
largest-file helper. The warning is absent on refused diffs and does not enter
`decide_passed`. Tests cover SQLite round-trip, an older row without the key,
and an older Temporal payload. No manifest, workflow, activity, reader, judge,
route or governance changes are part of this slice. Source anchors were resolved
by symbol; their reviewed line numbers had moved.

The committed matrix derives these exact assembled totals from real git
worktrees, with tracked and untracked bulk-file variants and a newly ignored,
unchanged base-tracked file. That file has no patch section or listing entry.

| Assembled bytes | Warning | Refusal | Passed |
| --- | --- | --- | --- |
| 65,536 | none | none | yes |
| 65,537 | total / 65,536 preferred / five largest | none | yes |
| 98,304 | total / 65,536 preferred / five largest | none | yes |
| 98,305 | none | total / 98,304 limit / five largest | no |

The real `_verify` control serializes activity boundaries and runs the real
output-check activity over those bytes. With Ergane's parsed declaration:

| Bytes | check_output | run_gates | read_worktree_diff | run_judge | Result |
| --- | --- | --- | --- | --- | --- |
| 98,305 | 1 | 0 | 0 | 0 | FAIL |
| 98,304 | 2 | 1 | 1 | 1 | PASS, same warning after gates |

The judge reply and passing gates are fixtures; this is ordering evidence,
not an independent judge verdict. The grant path remains covered unchanged.

Actual command output for the admitted warning fixture (base pinned when the
fixture was created):

```text
$ ergane check output .cache/us1/demo/repo --base-ref 640310a830b213e97da34fe7e2fd7f478e7d8a72 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 65537
limit_bytes: 98304
size_warning: 65537 > 65536 preferred bytes
largest_files:
  bulk.py: 64330 bytes
  .gitignore: 139 bytes
  module.py: 131 bytes
  part0.py: 124 bytes
  part1.py: 124 bytes
exit: 0
```

Test-first control, before production changes:

```text
12 failed, 5 passed in 0.42s
```

Focused regressions use the exact US1 development command from the plan.
Full raw logs remain in ignored `.cache/us1/`.

Focused regression output:

```text
====================== 1208 passed, 2 warnings in 15.97s =======================
```

Pre-suite pinned production preflight, exit 0:

```text
$ ergane check output . --base-ref 627a0d8656218d671f921d57221822f19de4f095 --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 34383
limit_bytes: 98304
```

Complete declared gate at implementation checkpoint `9cb1eba`, exit 0:

```text
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
{"status": "PASS", "errors": []}
```

All four independently observed pytest partitions exited 0. The retained
records are under ignored `.cache/parallel-1a6e18e98a734a1a92e53dcdbfeebf23/`.
Only this bounded evidence is appended after the tested implementation;
production code and tests are unchanged. Activation remains Operator-owned.
