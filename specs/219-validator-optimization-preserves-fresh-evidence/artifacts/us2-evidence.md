# US2 evidence

Base `b1081f20b832cfbc5a46824c31aba7fd53330846`. Baseline `787ba8503855dca30a5b67c39feca463d0663666`; models SHA-256 `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`. Raw candidate `9138e3d407d7617db1766003b6d610f636bb1a96` is a disposable snapshot before the fixture correction below; driver/validator unchanged. Candidate models SHA-256 `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d`.

- Focused `uv run pytest -q tests/test_219_validator_parity.py`: 8 passed in 577.63s, exit 0.
- Complete `uv run pytest -q`, checkpoint `9edaebfb87e76945e17a7aed39d5166d57c0b017`: 7483 passed, 57 skipped, 21 warnings, 1252.71s, exit 0; unchanged source. Proof SHA-256 `5922a19fc9390f66df386694e0e4d7350e1f61c412e06413f51564e0f01e5fdb`.
- Nested parity SHA-256 `312f06014dae375617a17d73516ec8f231b10514f1c03df74788049e43bd7059`, documented `--work-dir "$TARGET/.us2-work"`: 209 fresh members/executions, all agreements true, equal per-execution streams, independent identities.
- Nested profiles SHA-256 `6987d75927120215d3ab5b54aba0ebdc5edc9d4c799efb8610d1c5c73f330fa3`: 209 members, three observations per side; reads 49560→49560; parses 44897→1425; selected-symbol means 148.755463497→6.080145013s; variance 0.156004440008→0.000273365305. No later delivery target claimed.
- Later fixture correction: run 36258885406 failed on shallow pushes after the pin became available. A depth-one checkout seeded with the pin reproduced 3 failures/1.30s; the non-shallow guard gave 3 passes/18.67s, full-checkout controls 3 passes/16.25s. Earlier full-suite results precede this correction; final gate/judge proofs are retained externally.
- Final source SHA-256: driver `21bffcb8f03288e5a558588bb3b08a6b9ca61f54055f0f1716492070a89df592`; tests `42b18c536d6cbee7785c110155d5bba976fdae297088174c3009d996d7c5e558`; docs `e958bae62afbf37e557c136c70ad7a6b7007c14a210ea0a8a39baa949a04e46d`.
- Final canonical assembled `97599`; passing-gate summary adds 455 bytes; combined ≤ 98304.
