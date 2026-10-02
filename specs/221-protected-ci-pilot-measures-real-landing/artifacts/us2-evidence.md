# US2 prepared activation evidence

Revision: worktree on `factory/221-protected-ci-pilot-measures-real-landing/us2`; frozen base `1ba95510d21cb783498654adb207556cbe002326`.

- Focused gate: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 6 passed, 0 failed.
- Complete handoff gate: `uv run pytest -q` — exit 0, 8,224 passed, 58 skipped, 0 failed, duration 1,454.38 seconds.
- Size gate: `.venv/bin/ergane check output . --base-ref 1ba95510d21cb783498654adb207556cbe002326 --write-scope worktree --diff-size-limit 98304` — PASS; 86,684 bytes against the 98,304-byte ceiling.
- Positive controls: generated PR and native event/select/plan chains, four real child workers, separate artifact roots, aggregate PASS with the literal 11-node selected/5-node deselected complement.
- Negative controls: foreign/post-filtered inventory, drift, missing authority/drift, missing/cancelled/failed/skipped worker conclusions, undeclared runtime skip, and ten activated-policy mutations across four accepted stage-policy owners.
- Rollback: forward and inverse workflow plus all four owner patches restore byte-for-byte on disposable repository copies.
- Push route: literal generated `record_serial.py` child completed and uploads `.activation/serial`; push routes remain `ergane-buildout` and `main`.
- Source hashes: `prepare_activation.py` `8a25a720db44fa7a41fd260546d11b7fcaae27a1d88484370f0c940db1e100f9`; `activation-template.yml` `72c90f16f7efe124d0f177beb6fd74d9d5278f059eb4282c4e22566d5b7a7f37`; `activation-policy.md` `623c1177e321e6f10ba96ba63750283ba6bf8e9eaa70ba4c5346a4b97f99090c`; `test_221_activation_patch.py` `b6a39a95b115fb92de98b9a1d052fd0f17a264c68014da3445ad35e46cd16c40`.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, or pilot action occurred.
