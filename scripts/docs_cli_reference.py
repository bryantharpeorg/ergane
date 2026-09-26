"""Render CLI argument documentation from argparse without running handlers."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from factory.cli.main import _build_parser


def _cell(value: object) -> str:
    return " ".join(str(value).split()).replace("|", "\\|")


def _default(action: argparse.Action) -> str:
    if action.required:
        return "required"
    if action.default is argparse.SUPPRESS:
        return "omitted"
    if action.default is None:
        return "unset"
    return f"`{_cell(action.default)}`"


def render() -> str:
    # usage --db reads these at parser construction. Document the portable
    # fallback, never the generating operator's override or filesystem path.
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"ERGANE_LEDGER_PATH", "FACTORY_LEDGER_PATH"}}
    with patch.dict(os.environ, environment, clear=True):
        parser = _build_parser()
    failures = getattr(parser, "_discovery_failures", [])
    if failures:
        raise RuntimeError("\n".join(failures))
    lines = [
        "# CLI arguments and defaults",
        "",
        "Generated from the current `ergane` parser by",
        "[`scripts/docs_cli_reference.py`](../../scripts/docs_cli_reference.py).",
        "Do not edit this page by hand. Run `python scripts/docs_cli_reference.py`",
        "to regenerate, or add `--check` to detect drift without writing.",
        "",
        "The tables cover every parser node, positional argument and option.",
        "Defaults are parser defaults: **unset** can trigger configuration or",
        "environment resolution in a handler. The [noun guides](README.md) explain",
        "those effective defaults, output and side effects. Global options precede",
        "the noun. `-h`/`--help` prints help and exits at every level.",
        "",
        "Generation imports the parser; it never invokes command handlers, services",
        "or subprocesses. Mutually exclusive options are identified below.",
    ]

    def visit(current: argparse.ArgumentParser, command: list[str]) -> None:
        lines.extend(["", "## `" + " ".join(command) + "`", ""])
        if current.description:
            lines.extend([_cell(current.description), ""])
        children = []
        rows = []
        for action in current._actions:
            if isinstance(action, argparse._SubParsersAction):
                children.extend(action.choices.items())
                continue
            if isinstance(action, argparse._HelpAction):
                continue
            label = ", ".join(action.option_strings) or action.dest
            if action.nargs == 0:
                shape = "switch"
            elif action.choices is not None:
                shape = ", ".join(map(str, action.choices))
            else:
                shape = str(action.metavar or action.dest).upper()
            if action.nargs == "?":
                shape += " (optional)"
            elif action.nargs == "*":
                shape += " (zero or more)"
            elif action.nargs == "+":
                shape += " (one or more)"
            if isinstance(action, argparse._AppendAction):
                shape += " (repeatable)"
            help_text = current._get_formatter()._expand_help(action) if action.help else ""
            rows.append(
                f"| `{_cell(label)}` | {_cell(shape)} | {_default(action)} | {_cell(help_text)} |"
            )
        if rows:
            lines.extend([
                "| Argument | Value | Default | Meaning |",
                "| --- | --- | --- | --- |",
                *rows,
                "",
            ])
        for group in current._mutually_exclusive_groups:
            names = ["`" + ", ".join(a.option_strings) + "`" for a in group._group_actions]
            lines.append(("Choose exactly one: " if group.required else "Choose at most one: ") + "; ".join(names) + ".")
        if children:
            lines.append("Subcommands: " + ", ".join(f"`{name}`" for name, _ in children) + ".")
        for name, child in children:
            visit(child, [*command, name])

    visit(parser, [parser.prog])
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/cli/options.md")
    args = parser.parse_args()
    content = render()
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != content:
            print(f"CLI reference differs: regenerate {args.output}", file=sys.stderr)
            return 1
        return 0
    args.output.write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
