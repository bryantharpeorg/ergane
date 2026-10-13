# US1 release identity evidence

Recorded on 2026-10-13 for the 0.7.0 candidate in this story worktree.
The test-first control was retained from the first attempt; artifact, installation,
notes and focused checks below were rerun on the preserved story head `b0b7094`.
Full retry logs and build/install environments are under ignored
`.cache/us1/retry-2/`; the original failing-test log is `.cache/us1/focused-red.log`.

## Test-first control

Before changing the package, notes, onboarding or workflow, ran:

```bash
uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py
```

Captured terminal summary:

```text
======================== 12 failed, 14 passed in 7.05s =========================
```

## Wheel and source distribution

```bash
uv lock
uv build --wheel --sdist --out-dir .cache/us1/retry-2/dist
```

Captured output:

```text
Resolved 21 packages in 1ms
Building source distribution...
Building wheel...
Successfully built .cache/us1/retry-2/dist/ergane_cli-0.7.0.tar.gz
Successfully built .cache/us1/retry-2/dist/ergane_cli-0.7.0-py3-none-any.whl
```

Read the wheel's `.dist-info/METADATA` and the sdist's `PKG-INFO` with
`zipfile`, `tarfile` and `email.parser.BytesParser`; asserted both names and versions.
Captured output:

```text
ergane_cli-0.7.0-py3-none-any.whl
Name: ergane-cli
Version: 0.7.0
ergane_cli-0.7.0.tar.gz
Name: ergane-cli
Version: 0.7.0
```

## Clean wheel installation

```bash
uv venv .cache/us1/retry-2/clean-install
uv pip install --python .cache/us1/retry-2/clean-install/bin/python .cache/us1/retry-2/dist/ergane_cli-0.7.0-py3-none-any.whl
```

Ran the installed `ergane --version` from `.cache/us1/retry-2/` with an environment
containing only `PATH` and an empty home at `.cache/us1/retry-2/clean-home`.
The installed Python ran with `-I`, read distribution metadata, and asserted
that `factory.__file__` came from `clean-install`, proving it used the wheel.
The CLI discovers the containing checkout's revision at invocation time.
Captured output:

```text
ergane 0.7.0 (b0b7094)
Temporal: localhost:7233 (namespace ergane)
Proxy: not configured
Installed version: 0.7.0
```

## Approved notes

```bash
cmp docs/releases/0.7.0.md specs/254-the-0-7-0-release-has-one-declared-identity/artifacts/release-notes-0.7.0.md
```

Captured exit status:

```text
cmp exit status: 0
```

The approved artifact and `docs/releases/0.6.0.md` have no diff against the
assignment base `8f8c15d17ab60127a808226aff10a3913342979b`.

## Focused checks after the release changes

```bash
uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py
```

Captured terminal summary:

```text
============================== 26 passed in 7.31s ==============================
```
