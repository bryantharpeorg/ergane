# US4 evidence — the escalation says how long each attempt took

Produced with the worktree's own `factory.notify.messages.render_history`
(`uv run python -c`, run from the worktree root). Each history is four failing
attempts, each with one failing gate. The timestamps are stored values; no
clock is read. The first output line prints the module path relative to the
worktree, so the render is of this worktree's code.

Command (abridged to the two histories; each attempt is built as a
`VerificationResult` with one `GateResult(name="test", status=FAIL, exit_code=1,
duration_s=1.5, output_tail="1 failed in 1.5s")`):

```
uv run python -c '<build four attempts per history; print render_history(...)>'
```

Output, verbatim:

```
module: factory/notify/messages.py
--- four attempts spanning seven seconds ---
Attempt 1 — FAIL, elapsed 2s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 2 — FAIL, elapsed 2s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 3 — FAIL, elapsed 2s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 4 — FAIL, elapsed 1s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Span across 4 attempts: 7s, from the first start to the last finish
--- four attempts spanning forty minutes ---
Attempt 1 — FAIL, elapsed 9m 50s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 2 — FAIL, elapsed 9m 40s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 3 — FAIL, elapsed 9m 55s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Attempt 4 — FAIL, elapsed 10m 00s
  gate test: FAIL (exit 1, 1.5s)
── test output ──
1 failed in 1.5s

Span across 4 attempts: 40m 00s, from the first start to the last finish
```

The two pages differ on the span line, `7s` against `40m 00s`, and on every
attempt line's elapsed clause. An operator reading the seven-second page sees
four attempts that did no work; the forty-minute page reads as four real fights.
