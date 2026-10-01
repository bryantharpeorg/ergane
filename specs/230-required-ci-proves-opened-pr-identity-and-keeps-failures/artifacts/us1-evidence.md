# US1 evidence

This is local control evidence only. It does not attribute PR731's hidden failure,
claim a hosted route qualification or speedup, activate a pilot, or replace the
independent gate, judge, native merge-group check or protected reconciliation.

## Identity and corpus

- Worktree branch: `factory/230-required-ci-proves-opened-pr-identity-and-keeps-failures/us1`.
- Frozen base and starting HEAD: `f0ced9ac75849e321080733bd23fad09b325c707`.
- Approved `spec.md` SHA-256: `f5dcebe5399e2a30cf898319fef6fff29647f5b17018c0c7e485d11494ef8131`.
- Approved `plan.md` SHA-256: `30758965a25d2ec66afc815e609a5d11357d8f67a6e46255952dd92090d5de65`.
- Approved `tasks.md` SHA-256: `23c73e0204099bfb9e81e0df66437e126c7ea1e8cecb954b662ee122fccb1998`.
- Resulting complete corpus count: `213` directories containing `spec.md`.

## Controls

The committed new controls use disposable real Git histories and the actual route
command. Positive controls prove missing and null opened metadata with an exact
available tested commit, clean checkout/tree, distinct source, and ordered
base/source parents. Negative controls cover a present merge SHA that disagrees,
all three event domains with contradictory checkout input, missing, malformed,
source-substituted and unavailable checkout identities, wrong/reversed parents,
dirty and untracked input, mixed/code/unknown paths, refused planning content,
and workflow mutations to checkout, route, status, upload action/name/path/
retention/missing-file behavior and masking. The bounded real pytest control
intercepts only the literal fallback launch and proves the failing node/assertion
reach normal streams while status `1` remains the route status.

Preserved 185/220/229 controls still reject job/step skips, route replacement,
exit masking, lock/integrity changes, shallow checkout, trigger drift, deadline
drift, permissions, shadow activation, worker-envelope drift and their existing
release/identity refusals. The unmutated required workflow passes before those
route-specific mutations execute.

## Commands

- Exact frozen-base output preflight before the full gate: `PASS`, `36697/98304` bytes.
- Pinned workflow check: `actionlint 1.7.7` against `.github/workflows/test.yml`: `PASS`.
- Focused controls: the declared four-file pytest command, including the exact
  trio controls: `109 passed` in `89.72s`.
- Unchanged full factory gate: `uv run pytest -q`: `8178 passed, 58 skipped` in `1431.98s`.
- Exact final output preflight: `PASS`, `040058/98304` bytes.

Gate availability remains the unchanged `ergane.yaml` declaration
`gates.test: uv run pytest -q` with its 1800-second timeout. Judge availability
remains the unchanged `ergane.yaml` `verify: [diff_check, gates, judge]`; the
independent judge and required hosted checks run after this return and are not
claimed here.
