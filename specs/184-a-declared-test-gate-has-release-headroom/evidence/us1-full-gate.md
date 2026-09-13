# US1 full-gate qualification

Command: `uv run pytest -q`

- Exit code: `0`
- Runtime: `710` seconds (against the declared `1800`-second boundary)
- Earlier `FAILED`/`ERROR` markers: none
- Final summary:

    ========== 6710 passed, 58 skipped, 16 warnings in 708.91s (0:11:48) ==========

The bounded scan searched the retained run output for lines beginning
`FAILED` or `ERROR` and for pytest `FAILURES`/`ERRORS` headings. It found no
matches; the run reached the complete final summary instead.
