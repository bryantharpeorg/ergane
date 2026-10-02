# US2 activation evidence

Revision: `HEAD of factory/221-protected-ci-pilot-measures-real-landing/us2`; frozen base `a1599d37f0656d2b4826159bc470308002fd9bf3`.

- Focused: `uv run pytest -q tests/test_221_activation_patch.py` — exit 0, 9 passed.
- Handoff: `uv run pytest -q` — pending final execution.
- Output: `uv run ergane check output . --base-ref a1599d37f0656d2b4826159bc470308002fd9bf3 --write-scope worktree --diff-size-limit 98304` — pending final measurement.
- Controls: real PR/native tuple events; complete selected/deselected envelopes; four real workers; route, dependency, skip/missing, identity-fallback and four owner-policy negatives; exact forward/inverse restoration; protected push serial child.
- Hashes: pending final source hashes.
- Authority: no live workflow, ruleset, dispatch, secret, required check, activation, or pilot action occurred.
