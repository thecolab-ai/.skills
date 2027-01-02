#!/usr/bin/env python3
"""TAIC inquiries into aviation accidents and incidents in New Zealand."""
from __future__ import annotations

import inquiries
import runner
import taic
from runner import Parser, nzfetch  # noqa: F401  (nzfetch is replaced in tests)

MODES = ["aviation"]


def answer(args, source):
    return (inquiries.search if args.command == "search" else inquiries.detail)(args, source, MODES)


def build() -> Parser:
    parser = Parser(description=__doc__)
    inquiries.add_commands(parser, "AO-2024-007")
    return parser


def main(argv: list[str] | None = None) -> int:
    return runner.run(build(), taic.source(taic.REGISTER), answer, inquiries.show, argv, inquiries.feature)


if __name__ == "__main__":
    raise SystemExit(main())
