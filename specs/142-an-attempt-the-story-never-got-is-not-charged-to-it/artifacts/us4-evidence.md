# US4 evidence: the rendered escalation history

Produced with `uv run python -c` over the worktree's own
`factory.notify.messages.render_history` (module path
`factory/notify/messages.py`). Output pasted verbatim.

## Four attempts spanning seven seconds

```text
Attempt 1 — FAIL (elapsed 2s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 2 — FAIL (elapsed 2s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 3 — FAIL (elapsed 2s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 4 — FAIL (elapsed 2s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Span across 4 attempts, first start to last finish: 7s
```

## Four attempts spanning forty minutes

```text
Attempt 1 — FAIL (elapsed 10m 0s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 2 — FAIL (elapsed 10m 0s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 3 — FAIL (elapsed 10m 0s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Attempt 4 — FAIL (elapsed 10m 0s)
  gate test: FAIL (exit 1, 1.0s)
── test output ──
1 failed

Span across 4 attempts, first start to last finish: 40m 0s
```
