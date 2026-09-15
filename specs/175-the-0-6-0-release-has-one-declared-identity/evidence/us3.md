# US3 Evidence

## Reachability

- The release graph has `build-and-publish` and `publish-github-release` only.
- Both jobs are conditioned on `github.event_name == 'push' &&
  startsWith(github.ref, 'refs/tags/v')`.
- Package ordering is tag/version validation, wheel/source build, validation,
  then PyPI OIDC. The notes release needs `build-and-publish`, uses
  `--notes-file docs/releases/0.6.0.md` and `--verify-tag`, and uploads no asset.
- The executable denylist rejects Docker, Buildx, QEMU, GHCR, Cosign, image,
  registry write, and Compose/asset paths.

## Rehearsals

- Matching `v0.6.0`: passed tag/version and wheel/source validation, then
  stopped with `STOP: no PyPI credential present; publishing skipped`.
- Mismatching `v99.99.99`: exited on `TAG-MISMATCH` before build or validation.
- Every rehearsal put deny-stubs for `docker`, `docker-buildx`,
  `docker-compose`, `cosign`, and `gh` first on `PATH`. No rehearsal printed
  `RELEASE-MUTATION`, `PUBLISH:`, or reached a release mutation.

## Gates

- Focused release suites: 30 passed.
- Declared full gate (`uv run pytest -q`): 6937 passed, 58 skipped.
- The story diff measured 47,076 bytes, below the 65,536-byte refusal.

The exact landing/candidate SHA is left for operator qualification. No tag,
release, package publication, image build, or registry or provider side effect
was performed by this factory node.
