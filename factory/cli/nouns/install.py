"""The `install` noun: `ergane install` and `ergane install --verify`.

This noun is intentionally small.  Bare `ergane install` runs the walkthrough
(`factory.cli.install`), which interviews the operator, writes the control-plane
config and ends by verifying it; `--verify` runs that verification alone.  The
heavy lifting lives outside this module — in `factory.cli.install` and
`factory.controlplane.verify` — so both can be tested without the CLI boundary
and so noun discovery, which re-executes this file, holds no state.
"""

from __future__ import annotations

import argparse
from typing import Any

from factory.cli.errors import EXIT_OK, EXIT_USER, OperatorError
from factory.cli.install import (
    ENGINE_BACKENDS,
    add_install_arguments,
    install_command,
)
from factory.cli.nouns import Noun
from factory.config import is_example_alias
from factory.controlplane.config import ControlPlaneConfigError
from factory.controlplane.verify import render_findings, verify_controlplane
from factory.discovery.llm_scanner import render_scan_results, scan_endpoints


def _verify_command(args: argparse.Namespace) -> int:
    """Run every verify probe, print findings, and return 0 only if all pass.

    A config the parser refuses — most often one that is simply not there yet —
    is an *expected* condition on a first run, not a bug. Left uncaught it
    reached `run_cli`'s defensive boundary and came back as `ergane: unexpected
    error (…); re-run with --debug for the traceback`, which tells a new user
    the tool is broken when in fact they have not run `ergane install` yet. The
    guidance was already inside the message; only the wrapper was wrong.
    """
    try:
        findings, exit_code = verify_controlplane(
            send_test_message=args.send_test_message
        )
    except ControlPlaneConfigError as error:
        raise OperatorError(str(error), code=EXIT_USER) from None
    print(render_findings(findings))
    return EXIT_OK if exit_code == 0 else EXIT_USER


def _scan_command(args: argparse.Namespace) -> int:
    """Probe candidate LLM endpoints and report what they advertise.

    Read-only: writes no config and does not start the interview. The scanner
    is unauthenticated by design; any address the operator wants to use is
    confirmed in the interview, not here.
    """
    addresses = None
    if getattr(args, "address", None):
        addresses = [args.address]
    results = scan_endpoints(addresses=addresses)
    print(render_scan_results(results))
    return EXIT_OK


def _requirements_command(_args: argparse.Namespace) -> int:
    """Print what the gateway must serve, derived from the persona registry.

    Read-only: mints no key and issues no completion. A registry with no alias
    to serve is reported as unconfigured, naming the file to change and the
    resolution order — after printing the requirements that do not depend on it,
    because an operator choosing a gateway asks this before configuring one.
    """
    from factory.config import load_personas
    from factory.controlplane.verify import (
        gather_gateway_aliases,
        subscription_only_personas,
    )

    try:
        registry = load_personas()
    except Exception as exc:
        raise OperatorError(
            f"cannot load persona registry: {type(exc).__name__}: {exc}",
            code=EXIT_USER,
        ) from None

    subscribed = subscription_only_personas(registry)
    if subscribed:
        print(
            f"The gateway has no model to serve: every LLM persona "
            f"({', '.join(subscribed)}) uses a subscription."
        )
        return EXIT_OK

    alias_to_personas = gather_gateway_aliases(registry)
    if not alias_to_personas:
        _print_persona_needs()
        _print_key_management_endpoints()
        raise _unconfigured_registry(
            "declare at least one persona with a gateway model alias"
        )
    if all(is_example_alias(alias) for alias in alias_to_personas):
        _print_persona_needs()
        _print_key_management_endpoints()
        raise _unconfigured_registry("replace the example/ placeholder aliases")

    aliases = sorted(alias_to_personas)
    print("The gateway must serve every distinct model and fallback alias:")
    for alias in aliases:
        personas = ", ".join(sorted(alias_to_personas[alias]))
        print(f"  {alias}  (personas: {personas})")
    print("")
    if len(aliases) > 1:
        print(
            "One epic may call several of these close together: each builder rung, a\n"
            "fallback, a debugger or closer, and the judge, for stories that run side by\n"
            "side. Ergane does not check that they can be loaded at the same time. A\n"
            "gateway that serves them on one machine has to hold them all together."
        )
        print("")
    _print_key_management_endpoints()
    return EXIT_OK


def _print_key_management_endpoints() -> None:
    """The gateway API every attempt depends on, whatever the registry says."""
    print("The gateway must answer these key-management endpoints:")
    print("  POST /key/generate")
    print("  GET /key/info")
    print("  GET /spend/logs/v2")


def _print_persona_needs() -> None:
    """What each persona's model must support, for a registry that names none yet."""
    from factory.discovery.proposal import PERSONA_REQUIREMENTS

    print("Each gateway persona needs a model alias that offers:")
    for name, requirement in PERSONA_REQUIREMENTS.items():
        print(f"  {name}: {requirement.description}")
    print("")


def _unconfigured_registry(change: str) -> OperatorError:
    """The refusal for a registry that names no alias, and the file to change."""
    from factory.config import (
        DEFAULT_REGISTRY_REL,
        ERGANE_PERSONAS_PATH_ENV,
        FACTORY_PERSONAS_PATH_ENV,
        operator_registry_path,
        registry_edit_instruction,
    )

    return OperatorError(
        f"persona registry has not been configured yet: "
        f"{registry_edit_instruction(operator_registry_path())} and {change}; "
        f"the registry is resolved from "
        f"{ERGANE_PERSONAS_PATH_ENV}, then {FACTORY_PERSONAS_PATH_ENV}, then "
        f"$XDG_CONFIG_HOME/{DEFAULT_REGISTRY_REL} "
        f"(or ~/.config/{DEFAULT_REGISTRY_REL}), then the packaged default",
        code=EXIT_USER,
    )


def add_parser(subparsers: Any) -> None:
    parser = subparsers.add_parser(
        "install",
        help="configure and verify the Ergane control plane",
        description=(
            "Interview the operator for the five control-plane subsystems, "
            "write ~/.config/ergane/config.toml, and verify what was written. "
            "Re-running loads the existing file as defaults."
        ),
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="skip the interview: probe the declared subsystems and report one finding per check",
    )
    parser.add_argument(
        "--send-test-message",
        action="store_true",
        help=(
            "with --verify: also deliver one test message through the escalation "
            "channel; without it --verify proves the bot and the chat and sends nothing"
        ),
    )
    parser.add_argument(
        "--engine",
        choices=ENGINE_BACKENDS,
        help=(
            "where the engine runs, instead of being asked: `container` (the "
            "engine container), `systemd` (today's path) or `none` (configure "
            "only); refused beside --non-interactive and --from-file, which "
            "configure only and never reach an engine step"
        ),
    )
    parser.add_argument(
        "--engine-image",
        metavar="REF",
        help=(
            "run the engine container from this image, one you built from the "
            "engine's own, instead of building that; implies --engine=container. "
            "Its tag has to be this CLI's version"
        ),
    )
    parser.add_argument(
        "--requirements",
        action="store_true",
        help="print the model aliases and key-management endpoints the gateway must serve",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="read-only discovery: list reachable LLM endpoints and their capabilities",
    )
    parser.add_argument(
        "--address",
        metavar="URL",
        help="probe this address instead of the default loopback candidates",
    )
    add_install_arguments(parser)
    parser.set_defaults(run=_run)


def _run(args: argparse.Namespace) -> int:
    if args.send_test_message and not args.verify:
        raise OperatorError(
            "--send-test-message only means something beside --verify: run "
            "`ergane install --verify --send-test-message`",
            code=EXIT_USER,
        )
    if args.scan:
        return _scan_command(args)
    if args.verify:
        return _verify_command(args)
    if args.requirements:
        return _requirements_command(args)
    return install_command(args)


NOUN = Noun(
    name="install",
    summary="configure and verify the control plane",
    order=5,
    add_parser=add_parser,
)
