#!/usr/bin/env python3
"""Inland Revenue's statistics workbooks: download, provenance, and the bits of layout they share."""
from __future__ import annotations

import argparse
import re
from datetime import date
from typing import Any, Callable

import tablekit as kit
from tablekit import InputError, SourceChanged

HOST = "www.ird.govt.nz"
SITE = "https://www.ird.govt.nz"
FILES = SITE + "/-/media/project/ir/home/documents/about-us/tax-statistics---current/"
PUBLISHER = "Inland Revenue"
LICENCE = ("CC BY 4.0 New Zealand (https://www.ird.govt.nz/about-us/tax-statistics/licensing). Say: \"This work is based on Inland "
           "Revenue's Tax Statistics which are licensed by Inland Revenue for re-use under the Creative Commons Attribution 4.0 "
           "New Zealand Licence.\" Do not use Inland Revenue's logo.")

Cells = dict[tuple[int, int], str]


def fetch(url: str, read: Callable[[bytes], Any]) -> kit.Copy:
    return kit.fetch(url, HOST, read, gap=2, timeout=45, max_bytes=10_000_000)


def describe(copy: kit.Copy, page: str, url: str, title: str, last: date, due: int, notes: list[str]) -> dict[str, Any]:
    """Provenance, with a warning when a newer edition should have been out for a while (`due` months after `last`)."""
    meta = kit.base_meta(page, PUBLISHER, LICENCE, copy, last.isoformat())
    meta.update(title=title, download_url=url)
    if kit.new_zealand_today() >= kit.months_after(last, due):
        meta["warnings"].append(f"The newest figures here are for the period ending {last}. A later release was expected by now. "
                                f"Check {page}")
    meta["notes"] = list(notes)
    return meta


def expect(cells: Cells, row: int, col: int, pattern: str, sheet: str) -> str:
    """The text of a title or heading, which must match so that no figure is read under the wrong name."""
    text = re.sub(r"\s+", " ", cells.get((row, col), ""))
    if not re.fullmatch(pattern, text, re.I):
        raise SourceChanged(f"sheet {sheet!r}, row {row}: expected {pattern!r}, found {text[:80]!r}")
    return text


def source_notes(cells: Cells) -> list[str]:
    """The sheet's own technical notes, which change with each edition."""
    lines = {}
    for (row, col), text in sorted(cells.items()):
        lines.setdefault(row, []).append(re.sub(r"\s+", " ", text).strip())
    out: list[str] = []
    reading = False
    for row in sorted(lines):
        text = " ".join(lines[row])
        if text.startswith(("Technical notes", "Source:", "Return")):
            reading = text.startswith("Technical notes")
        elif reading and text.startswith("\u00b7") and out:
            out[-1] += ("; " if ": " in out[-1] and not out[-1].endswith(":") else " ") + text.lstrip("\u00b7 ")
        elif reading:
            out.append(re.sub(r"^\d+[:.] ?", "", text))
    return out


class Skips:
    """Cells that hold something other than a number, named so that an answer can say what it lacks."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def value(self, text: str | None, key: dict[str, Any], where: str) -> tuple[bool, int | float | None]:
        """(readable, number). A blank or '-' is readable and has no number."""
        if text is None or text.strip() in ("-", "\u2013", ""):
            return True, None
        number = kit.number(text)
        if number is None:
            self.items.append({**key, "said": f"{where}: {text!r}"[:200]})
        return number is not None, number

    def report(self, meta: dict, fits: Callable[[dict], bool]) -> None:
        here = [item["said"] for item in self.items if fits(item)]
        if here:
            kit.partly(meta, f"{len(here)} source cells for this question could not be read and are left out")
            meta["skipped_count"], meta["skipped"] = len(here), here[:20]
        if len(self.items) > len(here):
            meta["warnings"].append(f"{len(self.items) - len(here)} cells elsewhere in the workbook could not be read. "
                                    f"They are not part of this answer.")

    def check(self, good: int, least: int) -> None:
        if good < least:
            raise SourceChanged(f"only {good} figures could be read where at least {least} were expected")
        if len(self.items) > max(10, good // 10):
            raise SourceChanged(f"{len(self.items)} cells could not be read, first {self.items[0]['said']}")


def add_years(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--year", help="one year, or latest (default latest)")
    parser.add_argument("--from", dest="start", metavar="YEAR", help="first year of a range")
    parser.add_argument("--to", dest="end", metavar="YEAR", help="last year of a range")


def pick_years(args: argparse.Namespace, years: list[int]) -> tuple[int, int]:
    def one(text: str, flag: str) -> int:
        if text.strip().casefold() == "latest":
            return years[-1]
        if not re.fullmatch(r"\d{4}", text.strip()):
            raise InputError(f"{flag} must be a year such as {years[-1]}, not {text!r}")
        if int(text) not in years:
            raise InputError(f"{flag} {text} is not published here. The figures cover {years[0]} to {years[-1]}")
        return int(text)

    if args.year is not None and (args.start or args.end):
        raise InputError("use --year, or --from and --to, not both")
    if args.start or args.end:
        low = one(args.start, "--from") if args.start else years[0]
        high = one(args.end, "--to") if args.end else years[-1]
        if low > high:
            raise InputError(f"--from {low} is after --to {high}")
        return low, high
    year = one(args.year, "--year") if args.year is not None else years[-1]
    return year, year
