# US4 qualification evidence

Operator rescue of `f90b6797`; base `024f4454981cbbef24d520bb220dd64484a81e2a`.
Accepted US3 is `339c9dcd93b01a2edbf11b3f41072ec964584786`.
Its two matched 244-case measurements passed without skips in 626.984/625.393s.
The committed policy preserves their family timings and analysis digest
`403dfbf92b8d839830dc3628977533ad052b0a01c29232075cd412a7d0c03b05`.

September 27 prequalification, with `CODEX_HOME` and `PYTEST_ADDOPTS` removed:

- `uv run --frozen pytest -q --tb=short tests/test_219_test_lanes.py tests/test_release_path.py`:
  63 passed, 71.40s. Log SHA-256
  `5f3227cc6afb4fd528c66000f5e7d1d9770064d28d6820bad9ef5cde40b63f05`.
- `test_lanes.py inventory --repo "$PWD" --output OUT` independently collected
  8,031 nodes: routine 7,765, extended 217, live 49; routine envelope 7,814,
  validator category 212, container category 4. Exact union digest
  `b8e0039ac8990cbb94166a5c49344e5f85d97f5f1ac5be0d418269bd22eacb56`.
- Real complete fixtures pass; resealed subsets, malformed packets, foreign
  results, invalid skips and changed candidates HOLD. Six private guard removals
  each made its corresponding control fail. Required workflow, local gate and
  US3 driver/batch controls are unchanged; legacy changes add markers only.

Full recorder qualification and final declared `uv run pytest -q` gate remain
pending in this prequalification record. Collection is not execution or release
authority. Raw evidence and the acceptance matrix are retained under
`/home/admin/ergane-ops/0.7/219-us4-*`.
