# US1 local evidence

Base: `c7d7ff2221a046b36f602c7edff5796fd61dcdd1` (frozen; worktree is uncommitted).
Corpus count: 213 actual trio directories; `EXPECTED_CORPUS_SIZE` is 213.

Approved trio SHA-256:

- `spec.md`: `ee542e254a0a46382c896097c71c5c62d38841b9f1dc3fba1af0f9fc57100d0f`
- `plan.md`: `4fc2f1637c4c221a19ecda73c03578d534e6d5f5dfd41df0b76ca2b50cbcac9a`
- `tasks.md`: `caefacfd21ace6fc638b866d9030b2463c9c3273b1f7de9d74d6f7d184b6ad43`

Byte comparisons against `/home/admin/ergane-ops/0.7/targets/ergane-buildout-230-clean/specs/230-required-ci-proves-opened-pr-identity-and-keeps-failures/` returned zero for all three files.

Focused controls: `uv run pytest -q tests/test_230_required_ci_evidence.py tests/test_229_planning_only_ci.py tests/test_185_required_ci_headroom.py` passed 80/80 in 85.56s. Controls exercise real Git histories, the rendered route command, all three event domains, missing/null/present metadata, exact and contradictory identities, source checkout, ordered/reversed/wrong parents, dirty/untracked inputs, planning refusal, mixed content, bounded real failing pytest, and upload mutations.
The bounded child control intercepted only `_fallback_check`'s launch, ran `/tmp` fixture `tests/test_failing_child.py::test_failure`, and observed `1 failed`, stdout node/assertion, test return and route status `1`.

The full gate was run once and did not pass: 8,169 passed, 58 skipped, 3 failed, all in `tests/test_220_shadow_workflow.py`, which still expects the 229-era five-step required job. Resolution of that plan/write-scope conflict remains with the Operator; no shadow contract was changed.

Workflow: pinned `actionlint 1.7.12` passed on real `.github/workflows/test.yml` with `-shellcheck= -pyflakes=`; its arm64 archive SHA-256 is `325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6`.
First output preflight passed at 28,490 bytes of 98,304.

Declared full gate is unchanged: `uv run pytest -q`, timeout 1800 seconds. `ergane.yaml verify` remains `[diff_check, gates, judge]`; judge execution is not duplicated or simulated here. All evidence is local fixture/control evidence. It neither attributes PR731's failure, proves hosted route qualification, sets a 221 pilot threshold, nor activates any shadow or release path.
