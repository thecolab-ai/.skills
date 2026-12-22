"""Command-line checks shared by the skills (stdlib only)."""
from __future__ import annotations

import argparse
import re
import sys

EMPTY_OPTION = re.compile(r"(--[A-Za-z][\w-]*)=\s*")


def parse(parser: argparse.ArgumentParser, argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the arguments, refusing an empty value.

    An empty value is nearly always a variable that was not set. Taken as "no filter" it
    turns a question about one thing into an answer about everything.
    """
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    for before, word in zip(["", *argv], argv):
        joined = EMPTY_OPTION.fullmatch(word)
        if joined or not word.strip():
            name = joined[1] if joined else before if before.startswith("-") else "an argument"
            parser.error(f"{name} was given an empty value: give a value or leave it out")
    return args
