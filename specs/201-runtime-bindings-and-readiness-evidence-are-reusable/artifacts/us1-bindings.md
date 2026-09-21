# US1 runtime binding evidence

## Scope

- Source revision checked: `6d93f381e90726a8d38c9bbcf5e164b6c759fc6d`.
- Scope: non-creating runtime/store projection only. No launch receipt, strict
  readback, parser, static checker, release, deployment or activation work.
- No new dependency was added.

## Reuse boundary for 129

`factory/workgraph/worktree.py` now exposes `select_factory_root` as the
non-creating selection half of `resolve_factory_root`. It accepts an explicit
host cwd and environment mapping, preserves modern/legacy precedence and
directory selection, and returns absolute path, source, existence, unavailable
reason and competing location. `resolve_factory_root` remains the creating
wrapper and keeps its original relative default returns and deprecation
warnings. `factory/supervision/runtime_bindings.py` reuses that selector and the
existing ledger, verification and launch-journal constants/resolvers; it does
not derive each store from the runtime root.

## Commands and results

```text
$ tracked_diff_bytes=$(git diff -- factory/env.py factory/workgraph/worktree.py | wc -c)
$ untracked_bytes=$(cat tests/test_201_us1_runtime_bindings.py factory/supervision/runtime_bindings.py specs/201-runtime-bindings-and-readiness-evidence-are-reusable/artifacts/us1-bindings.md | wc -c)
tracked_diff_bytes=7197 untracked_source_bytes=17777 total_input_bytes=24974
```

That assembled input is below the 64 KiB diff-refusal bound. It is a size
control, not a substitute for the independent verifier's own diff assembly.

```text
$ uv run pytest -q tests/test_runtime_root.py tests/test_runtime_root_findings.py tests/test_201_us1_runtime_bindings.py
24 passed, 2 warnings in 0.15s

$ uv run pytest -q
7154 passed, 58 skipped, 21 warnings in 841.50s (0:14:01)

$ git diff --check
(no output)
```

The focused run covers explicit host/cwd projection, modern and legacy
override precedence, absent/legacy-only/competing runtime directories, an
explicit absent `ERGANE_ROOT` while both defaults exist, actual ledger,
verification, CLI verification and launch-journal resolver agreement, packet
root separation, and the unchanged creating wrapper.

## Filesystem controls

- Every projection test captures a recursive filesystem snapshot before the
  read and compares it after. Projection did not add, move, delete or rewrite
  any entry.
- The absent-directory case proves the selector returns `.ergane/`, source
  `default`, and an unavailable reason before `_filesystem_snapshot(tmp_path)`
  compares equal; only the separate `resolve_factory_root` control then creates
  `.ergane/`.
- The explicit-override case creates both `.ergane/` and `.factory/`, then asks
  for an absent `ERGANE_ROOT`. The result retains that explicit path and source
  and reports `selected ERGANE_ROOT path is missing`; it neither creates the
  path nor claims either default won.
- Existing store files remain byte-identical after projection. No SQLite,
  writable, git, provider, Temporal, Telegram or forge operation is exercised
  by the US1 fixtures.

## Negative controls and qualification

- Negative controls cover missing runtime directories, missing selected
  override paths, competing defaults, missing store files, store paths that are
  directories, and modern-name precedence over legacy.
- Runtime binding inspection is read-only by construction and does not open a
  database. It reports unavailable paths and reasons; it does not create or
  repair them.
- No deployed worker qualification, provider qualification, private-target
  qualification or live Temporal/Telegram/forge service is claimed. Fixture
  runs used temporary repositories and no operator store.
