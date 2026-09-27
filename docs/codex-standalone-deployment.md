# Declared standalone Codex runtime

A factory worker using the `codex` runner with `runtime: bwrap` may select an
exact standalone installation through three host-side deployment declarations:

| Variable | Required value |
| --- | --- |
| `ERGANE_CODEX_EXECUTABLE` | Absolute path to the selected Codex executable |
| `ERGANE_CODEX_INSTALL_ROOT` | Absolute path to its versioned installation root |
| `ERGANE_CODEX_DECLARED_VERSION` | Exact `codex-cli --version` version, without the prefix |

Declare all three together. A partial or empty declaration, relative path,
missing installation, missing required tool, or mismatched version refuses
backend resolution before an agent launch. Nothing substitutes a newer PATH
installation. Canonical paths ensure a launcher symlink outside the installation
cannot leave the executable absent from the sandbox.

The production `SharedAttemptPolicy._resolve_backend` selects the existing
`resolve_codex_toolchain` path. `BwrapBackend` then mounts that installation
read-only and derives the child PATH from the same resolved layout. This carries
sibling runtime files such as `codex-code-mode-host`, which a standalone leaf
bind omits. Select the narrow versioned installation, never an entire home or
credential directory.

These declarations do not enter the child environment. The per-node writable
home, empty durable-owner overlay, explicit environment allowlist, PID namespace
and process-group cleanup remain unchanged. No declaration means the existing
discovery behavior, including npm handling, remains unchanged. Other runners
and explicitly injected backend controls do not acquire this configuration.

This is installation selection, not model or credential authority. It does not
change personas, permit subscription execution, initialize an attempt allowance,
deploy a worker, or qualify a live model request. A producing-route activation
still requires the applicable approval, account qualification, exact confined
runtime proof, independent gates/judge, and safe supported deployment.
