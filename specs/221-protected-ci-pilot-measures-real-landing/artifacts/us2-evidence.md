# US2 prepared activation evidence

Revision: worktree on `factory/221-protected-ci-pilot-measures-real-landing/us2`; frozen base `70effb3b5af2e4ba45bc98609bdd43e99d39d392`.

- Focused gate: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 6 passed, 0 failed.
- Complete handoff gate: `uv run pytest -q` — exit 0, 8,224 passed, 58 skipped, 0 failed, duration 1,443.74 seconds.
- Size gate: `.venv/bin/ergane check output . --base-ref 70effb3b5af2e4ba45bc98609bdd43e99d39d392 --write-scope worktree --diff-size-limit 98304` — PASS; 92,930 bytes against the 98,304-byte ceiling.
- Positive controls: generated PR and native event/select/plan chains, four real child workers, separate artifact roots, aggregate PASS with the literal 11-node selected/5-node deselected complement.
- Negative controls: foreign/post-filtered inventory, drift, missing authority/drift, missing/cancelled/failed/skipped worker conclusions, undeclared runtime skip, and one hash-bound mutation in each of the four accepted stage-policy owners.
- Rollback: forward and inverse workflow plus all four owner patches restore byte-for-byte on disposable repository copies.
- Push route: literal generated `record_serial.py` child completed and uploads `.activation/serial`; push routes remain `ergane-buildout` and `main`.
- Source hashes: `prepare_activation.py` `496d720a14a8e6334b1f50a212f39fb8d147080f78ed9c415c12483d73876475`; `activation-template.yml` `830c145e202e33442852adec6b2ab1c1f6f1129a0508ff90e1949e8a196dad14`; `activation-policy.md` `623c1177e321e6f10ba96ba63750283ba6bf8e9eaa70ba4c5346a4b97f99090c`; `test_221_activation_patch.py` `0d5731bc8131600394f6da1e20310f06c8fb517e60fa9636e917e00fb02b56b4`.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, or pilot action occurred.
