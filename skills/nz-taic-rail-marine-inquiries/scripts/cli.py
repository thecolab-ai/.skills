#!/usr/bin/env python3
"""TAIC inquiries into rail and maritime accidents and incidents in New Zealand."""
from __future__ import annotations

import inquiries
import runner
import taic
from runner import Parser, nzfetch  # noqa: F401  (nzfetch is replaced in tests)

MODES = ["rail", "maritime"]


def answer(args, source):
    if args.command == "search":
        return inquiries.search(args, source, [args.mode] if args.mode else MODES)
    return inquiries.detail(args, source, MODES)


def build() -> Parser:
    parser = Parser(description=__doc__)
    find = inquiries.add_commands(parser, "RO-2026-105 or MO-2024-205")
    find.add_argument("--mode", choices=MODES, help="rail or maritime only (default both)")
    return parser


def main(argv: list[str] | None = None) -> int:
    return runner.run(build(), taic.source(taic.REGISTER), answer, inquiries.show, argv, inquiries.feature)


if __name__ == "__main__":
    raise SystemExit(main())
