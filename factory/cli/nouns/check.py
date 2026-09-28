"""Noun registration for ``ergane check``."""

from __future__ import annotations

from factory.cli.check import add_check_parser
from factory.cli.nouns import Noun

NOUN = Noun(
    name="check",
    summary="run exact local factory preflights",
    order=27,
    add_parser=add_check_parser,
)
