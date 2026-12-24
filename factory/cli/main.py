"""The `ergane` root parser and noun discovery.

`ergane` with no arguments lists every discovered noun. `ergane <noun>`
dispatches to that noun's subparser. Nouns are discovered from
`factory/cli/nouns/`; adding one is adding a file, removing one is deleting it,
and the dispatcher holds no literal list of names.

The exit-code contract is implemented by `factory.cli.errors.run_cli`, which
wraps every handler. argparse itself supplies exit code 2 for usage errors; no
subclass of `argparse.ArgumentParser` exists here.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import os
import pkgutil
import sys
from pathlib import Path
from typing import Any, Sequence

import factory.cli.nouns as _nouns_package
from factory.build_identity import code_identity, installed_build
from factory.cli.errors import (
    EXIT_OK,
    EXIT_USER,
    EXIT_USAGE,
    OperatorError,
    run_cli,
)
from factory.cli.nouns import Noun
from factory.supervision.engine_identity import cli_version
from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    resolve_proxy_url,
    resolve_temporal_target,
)


#: Package name used by discovery. Tests patch these two values to point at a
#: fixture noun package.
_NOUN_PACKAGE_NAME = "factory.cli.nouns"
_NOUN_PACKAGE_PATH: str | None = None


def _noun_package_path() -> str:
    if _NOUN_PACKAGE_PATH is not None:
        return _NOUN_PACKAGE_PATH
    return str(Path(_nouns_package.__file__).resolve().parent)


def _discover_nouns_with_failures() -> tuple[list[Noun], list[str]]:
    """Load every `NOUN` from the noun package, returning healthy nouns and failures separately.

    A module that fails to import is reported by name and does not prevent the
    other nouns from loading. The caller decides how to render the failures: the
    parser builder raises, the bare listing prints the healthy nouns first and
    then the failure lines.
    """
    package_path = _noun_package_path()
    found: list[Noun] = []
    failures: list[str] = []

    for module_info in pkgutil.iter_modules([package_path]):
        name = module_info.name
        full_name = f"{_NOUN_PACKAGE_NAME}.{name}"
        try:
            spec = importlib.util.spec_from_file_location(full_name, Path(package_path) / f"{name}.py")
            if spec is None or spec.loader is None:
                failures.append(f"noun '{name}' failed to load: could not create module spec")
                continue
            module = importlib.util.module_from_spec(spec)
            sys.modules[full_name] = module
            spec.loader.exec_module(module)
        except Exception as exc:  # pragma: no cover - defensive boundary
            failures.append(f"noun '{name}' failed to load: {exc}")
            continue
        noun = getattr(module, "NOUN", None)
        if isinstance(noun, Noun):
            found.append(noun)

    found.sort(key=lambda noun: (noun.order, noun.name))
    return found, failures


def _discover_nouns() -> list[Noun]:
    """Load every `NOUN`; raise OperatorError if any module failed to load.

    Used while building the parser: a broken noun prevents argparse from
    presenting an incomplete tree, because the operator must fix the install.
    """
    nouns, failures = _discover_nouns_with_failures()
    if failures:
        raise OperatorError("\n".join(failures))
    return nouns


def _build_parser() -> argparse.ArgumentParser:
    """Build the root `ergane` parser with discovered nouns attached.

    Import failures are attached to the parser object rather than raised here,
    so the bare `ergane` invocation can still list the healthy nouns before
    reporting the broken ones. Commands that need a complete tree report the
    failures on stderr and exit 1.
    """
    parser = argparse.ArgumentParser(
        prog="ergane",
        description="The operator's front door to the Ergane factory.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="print full tracebacks for unexpected errors",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="print version, revision and endpoints without dialing them",
    )
    subparsers = parser.add_subparsers(dest="noun", metavar="NOUN")

    nouns, failures = _discover_nouns_with_failures()
    for noun in nouns:
        noun.add_parser(subparsers)
    parser._discovery_failures = failures  # type: ignore[attr-defined]

    return parser


#: How many modified files `--version` names before it only counts them.
_MODIFIED_NAMED = 5


def _build_text(package_dir: Path) -> tuple[str, str]:
    """What identifies the code beside its version, and a line on local edits.

    A checkout is its commit. A package is the commit it was built from, where one
    was recorded, and a hash of what was installed. Two installs of one version
    can hold different code, and this is where that shows.
    """
    try:
        installed = installed_build(package_dir)
        if installed is None:
            return code_identity(package_dir) or "unknown", ""
    except Exception:
        # The command someone runs to find out what they have must still answer.
        return "unknown", ""

    build = f"build {installed.build}"
    if installed.revision is not None:
        build = f"{installed.revision}, {build}"
    if not installed.modified:
        return build, ""
    count = len(installed.modified)
    named = ", ".join(installed.modified[:_MODIFIED_NAMED])
    if count > _MODIFIED_NAMED:
        named += f" and {count - _MODIFIED_NAMED} more"
    return build, (
        f"{count} installed file{'s' if count > 1 else ''} modified since, which a "
        f"reinstall or an upgrade puts back: {named}\n"
    )


def _version_text() -> str:
    """What `ergane --version` prints: version, build, endpoints."""
    pkg_version = cli_version()
    build, modified = _build_text(Path(__file__).resolve().parents[1])

    # 048-US4, plan trap 12b. All three lines read `os.environ`, so on a host
    # that had completed `ergane install` the banner named `localhost:7233` and
    # called the gateway "not configured" — about a control plane just declared.
    # A broken config must not stop `--version` answering, though: it is the
    # command run to find out what you have, so the refusal replaces the values.
    try:
        target = resolve_temporal_target()
        temporal_address, temporal_namespace = target.address, target.namespace
    except ControlPlaneResolutionError as refusal:
        temporal_address, temporal_namespace = f"unresolved ({refusal})", "unresolved"

    try:
        proxy_url = resolve_proxy_url().url
    except ControlPlaneResolutionError:
        # Unchanged wording: nothing declared it and nothing exported it, which
        # is what this string has always meant.
        proxy_url = "not configured"

    return (
        f"ergane {pkg_version} ({build})\n{modified}"
        f"Temporal: {temporal_address} (namespace {temporal_namespace})\n"
        f"Proxy: {proxy_url}"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run one `ergane` invocation and return the process status."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    failures = getattr(parser, "_discovery_failures", [])

    if args.version:
        print(_version_text())
        return EXIT_OK

    debug = args.debug

    if args.noun is None:
        # Bare invocation: list the nouns and exit 0, unless some nouns failed
        # to load; then still list the healthy ones and report the failures.
        nouns, _ = _discover_nouns_with_failures()
        for noun in nouns:
            print(f"{noun.name:<12} {noun.summary}")
        if failures:
            for failure in failures:
                print(f"ergane: {failure}", file=sys.stderr)
            return EXIT_USER
        return EXIT_OK

    if failures:
        for failure in failures:
            print(f"ergane: {failure}", file=sys.stderr)
        return EXIT_USER

    run = getattr(args, "run", None)
    if run is None:
        # A noun with no verbs: argparse already printed usage and exited 2.
        return EXIT_USAGE

    return run_cli(lambda: int(run(args)), debug=debug)


if __name__ == "__main__":  # pragma: no cover - console script uses `main`
    sys.exit(main())
