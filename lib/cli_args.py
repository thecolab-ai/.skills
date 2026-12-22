"""Command-line checks shared by the skills (stdlib only)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Callable

EMPTY_OPTION = re.compile(r"(--[A-Za-z][\w-]*)=\s*")


def refuse_as_json(message: str) -> None:
    """For skills whose own checks answer bad input with JSON on stderr."""
    print(json.dumps({"error": "invalid_input", "message": message}), file=sys.stderr)
    raise SystemExit(2)


def parse(parser: argparse.ArgumentParser, argv: list[str] | None = None, refuse: Callable[[str], None] | None = None) -> argparse.Namespace:
    """Parse the arguments, refusing an empty value with `refuse`, or with the parser's own error.

    An empty value is nearly always a variable that was not set. Taken as "no filter" it
    turns a question about one thing into an answer about everything.
    """
    argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(argv)
    for before, word in zip(["", *argv], argv):
        joined = EMPTY_OPTION.fullmatch(word)
        if joined or not word.strip():
            name = joined[1] if joined else before if before.startswith("-") else "an argument"
            (refuse or parser.error)(f"{name} was given an empty value: give a value or leave it out")
    return args
