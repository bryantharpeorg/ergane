# US1: 0.8.0 release identity evidence

Assignment base: `492050b7ce5589db426a0f67c25cb824ce849b2e`.
All commands ran in this story's worktree. Build products, clean environment and
full logs are under ignored `.cache/`; only bounded output is copied here.

## Test-first boundary

After changing only the four existing test modules, before changing the release
surfaces:

```console
$ uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py
======================== 12 failed, 27 passed in 5.70s =========================
```

## Built distribution metadata

```console
$ UV_CACHE_DIR="$PWD/.cache/uv" uv build --wheel --sdist --out-dir .cache/us1-release/dist
Building source distribution...
Building wheel...
Successfully built .cache/us1-release/dist/ergane_cli-0.8.0.tar.gz
Successfully built .cache/us1-release/dist/ergane_cli-0.8.0-py3-none-any.whl
```

Read the wheel's `.dist-info/METADATA` with `zipfile` and the sdist's `PKG-INFO`
with `tarfile`, parsed their headers and asserted both names and versions:

```text
ergane_cli-0.8.0-py3-none-any.whl: Name: ergane-cli; Version: 0.8.0
ergane_cli-0.8.0.tar.gz: Name: ergane-cli; Version: 0.8.0
```

## Clean wheel installation

Created a new environment with `uv venv .cache/us1-release/venv`, then installed
only the built wheel and its runtime dependencies with `uv pip install --python
.cache/us1-release/venv/bin/python .cache/us1-release/dist/ergane_cli-0.8.0-py3-none-any.whl`.
The CLI ran from an empty directory with fresh HOME and XDG_STATE_HOME, without
PYTHONPATH or an inherited virtual environment. An isolated Python invocation
asserted that `factory.__file__` resolves inside the new environment and read
its installed distribution metadata.

```console
clean-install metadata: 0.8.0
$ ergane --version (clean wheel environment)
ergane 0.8.0 (492050b)
Temporal: localhost:7233 (namespace ergane)
Proxy: not configured
```

## Notes and retained controls

`cmp` compared the published notes directly with the approved artifact. The
other checks compared bytes and AST test function names with the assignment
base; the workflow comparison allowed only the declared notes-file replacement.

```text
tests/test_release_identity.py: test functions unchanged (6)
tests/test_release_notes.py: test functions unchanged (8)
tests/test_release_path.py: test functions unchanged (12)
tests/test_087_us3_skills_status.py: test functions unchanged (6)
docs/releases/0.7.0.md: unchanged from assignment base
docs/releases/0.6.0.md: unchanged from assignment base
specs/260-the-0-8-0-release-has-one-declared-identity/artifacts/release-notes-0.8.0.md: unchanged from assignment base
.github/workflows/release.yml: only the notes-file path changed
cmp docs/releases/0.8.0.md approved artifact: exit 0
```

## Focused regression

The complete four-module run includes package metadata and artifact checks,
release rehearsals and refusal controls, the public-bytes guard, onboarding and
skills status. No tests were added, removed or renamed.

```console
$ UV_CACHE_DIR="$PWD/.cache/uv" uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py
============================== 39 passed in 5.55s ==============================
```
