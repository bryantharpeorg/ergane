# US2 activation/rollback evidence

## Commands and outcomes

| command | revision | result |
| --- | --- | --- |
| `uv run pytest -q tests/test_221_activation_patch.py` | 4e5494b05c198aafd5e6c2a6aeae246bf253cb54 | 5 passed / 0 failed |
| `uv run pytest -q tests/test_221_activation_patch.py tests/test_185_required_ci_headroom.py tests/test_220_shadow_workflow.py tests/test_229_planning_only_ci.py tests/test_230_required_ci_evidence.py` | same | 119 passed / 0 failed |
| `uv run pytest -q` | same | 8215 passed / 58 skipped / 0 failed |
| `uv run ergane check output . --base-ref 4e5494b05c198aafd5e6c2a6aeae246bf253cb54 --write-scope worktree --diff-size-limit 98304` | same | PASS / 41999 bytes |

## Evidence and boundaries

- `prepare_activation.prepare` refuses missing approval or incomplete
  correctness/plausibility evidence, as well as workflow or policy hash
  drift.  Review output is a patch pair plus a manifest; it does not apply,
  dispatch, write a ruleset, or execute a secret.
- Applying a forward patch to a disposable copy creates the bounded active
  template from the hash-bound candidate bytes.  Applying the inverse patch
  restores the exact prior workflow and accepted policy bytes.
- The policy uses the accepted test-lane selector and inventory.  It proves
  routine plus live and the exact selected extended family envelope, with
  policy-bound deselection/retention.  It also documents fail-closed
  handling for missing or skipped/cancelled dependencies and for ambiguous
  identity or routing.
- The exact four-worker DAG collects, runs at most four assigned workers,
  finishes each, then aggregates under the sole required `test` job.  Push
  branches stay serial; local manifest gates and publication workflows are
  untouched.

## Qualification state

The fixture rehearsal exercises only the inert activation/rollback patch and
the proposed policy semantics.  It does not prove measured hosted speed,
complete selected and deselected execution, or actual pilot benefit.  Those
qualifications remain post-return.
