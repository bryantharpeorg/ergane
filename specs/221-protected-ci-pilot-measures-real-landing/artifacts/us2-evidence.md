# US2 evidence

## Fresh current-base verification

- Focused command: `uv run pytest -q tests/test_221_activation_patch.py`; exit 0, 7 passed.
- Full gate: `uv run pytest -q`; exit 0; `8225 passed, 58 skipped, 25 warnings` in `1453.42s`.
- Exact preflight: `ergane check output . --base-ref 9fccb3602f3a49f16e1df5a15a90a5c2b6f9f480 --write-scope worktree --diff-size-limit 98304`; before/after gate, exit 0, `PASS`, `98293` bytes.

## Source artifact SHA-256

Adapter `73e8b7992e26ae110f23e37eed1ed6e69d42affebc69237680d60233e5379501`; tests
`75938865560ee85388470d11b1267977596e50ed9804b1b8da50063177b54f86`; template
`9c056291a589b4407e9aabd3b80f229bd1be7533bcd1db908d9b395782ab9351`; policy
`623c1177e321e6f10ba96ba63750283ba6bf8e9eaa70ba4c5346a4b97f99090c`.

- Includes authority, envelope, serial, worker, dependency, skip, root and rollback controls.
