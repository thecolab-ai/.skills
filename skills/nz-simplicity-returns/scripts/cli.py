#!/usr/bin/env python3
"""Canonical Python CLI for nz-simplicity-returns."""
from __future__ import annotations

import html
import unicodedata
import argparse
import json
import sys
import re
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://simplicity.kiwi/investment-funds/performance"
PUBLISHER = "Simplicity NZ Limited"
LICENCE = "© Simplicity, no open licence identified"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


SOURCES = {"investment": SOURCE_URL, "kiwisaver": "https://simplicity.kiwi/kiwisaver/performance"}
NAMES = {
    "investment": [
        ["High Growth", "Growth", "Balanced", "Conservative", "Homes and Income"],
        ["NZ Share", "NZ Bond", "NZ Cash", "Hedged Global Share", "Unhedged Global Share", "Hedged Global Bond"],
    ],
    "kiwisaver": [["High Growth", "Growth", "Balanced", "Default", "Conservative", "Defensive"]],
}
BASIS = ("Returns in percent, before tax and after fund management fees. Multi-year periods annualised. "
         "Unreported periods unknown. Past performance does not predict future returns.")


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def percentage(cell):
    shown = text(cell)
    dash = re.search(r'<svg\b[^>]*class="svg-dash\s*"[^>]*>.*?</svg>', cell, re.S)
    if not shown and dash and cell.count("<svg") == 1:
        return None
    if "<svg" in cell.lower() or not re.fullmatch(r"-?\d{1,3}\.\d{2}%", shown) or float(shown[:-1]) < -100:
        raise ValueError("Unexpected percentage or missing dash marker")
    return float(shown[:-1])


# rel is a space-separated list. Query separators can be HTML-escaped.
PAGING = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next\b)|(?:[?&]|&amp;)page=\d""", re.I)


def parse(page, scheme, today):
    if ("</html>" not in page or "\ufffd" in page
            or PAGING.search(page)):
        raise ValueError("Incomplete or paged performance page")
    (details,) = re.findall(r"<p>\s*(These returns are to .*?)</p>", page, re.S)
    details = text(details)
    stamp, = re.findall(r"These returns are to (\d\d-\d\d-\d{4}) and are before tax and after fund "
                        r"management fees\. Yearly returns are per annum\.", details)
    day = datetime.strptime(stamp, "%d-%m-%Y").date()
    if day > today:
        raise ValueError(f"Future reporting date {day}")
    periods = ["1 Month", "6 Months", "1 Year", "3 years annualised", "5 years annualised", "7 years annualised"]
    if scheme == "kiwisaver":
        periods.append("10 years annualised")
        note, = re.findall(r"(Effective from [^.]+Defensive Fund[^.]+benchmark asset allocation[^.]*\.)", details)
        annotated = "Defensive"
    else:
        note, = re.findall(r"(\* This return includes [^.]+Defensive Investment Fund[^.]+\.)", details)
        annotated = "NZ Cash"
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(tables) != len(NAMES[scheme]) or page.count("<table") != len(tables):
        raise ValueError("Unexpected table count")
    records, skipped = [], []
    categories = ["Diversified and Thematic", "Single Sector"] if scheme == "investment" else [None]
    for section, table, names, expected_category in zip(page.split("<table"), tables, NAMES[scheme], categories):
        category = None
        if scheme == "investment":
            headings = re.findall(r"<h4\b[^>]*>(.*?)</h4>", section, re.S)
            category = text(headings[-1]) if headings else None
            if category is not None and category != expected_category:
                raise ValueError("Unexpected investment category")
        header, *rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
        columns = [text(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
        if (columns != ["Fund Name", *periods] or len(rows) != len(names)
                or table.count("<tr") != len(rows) + 1):
            raise ValueError("Changed reporting periods or fund count")
        before = len(records)
        for row, name in zip(rows, names):
            label, *cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
            expected = name + (" Fund *" if name == "NZ Cash" else " Fund")
            if text(label) != expected:
                raise ValueError(f"Changed fund label for {name}")
            try:
                if len(cells) != len(periods) or row.count("<td") != len(cells) + 1:
                    raise ValueError("Unexpected period cells")
                values = [percentage(cell) for cell in cells]
                missing = values.index(None) if None in values else len(values)
                if not missing or any(v is not None for v in values[missing:]):
                    raise ValueError("Missing or interrupted fund history")
            except ValueError:
                skipped.append(expected)
                continue
            record = dict(name=expected, return_percent=dict(zip(periods, values)),
                          history_note=note if name == annotated else None, incomplete=missing < len(values))
            if category:
                record["category"] = category
            records.append(record)
        if len(records) == before:
            raise ValueError("No verifiable funds in table")
    if len(skipped) > 1 and any("<svg" in t for t in tables) and not any("svg-dash" in t for t in tables):
        raise ValueError("Unrecognised history markers across funds")
    return day.isoformat(), records, skipped


def matches(name, term):
    # A request for hedged exposure must not also select unhedged funds.
    label = plain(name)
    if term == "hedged" or term.startswith("hedged "):
        return label.startswith(term)
    return term in label


def lookup(argv):
    parser = ArgumentParser(description="Simplicity published fund returns", allow_abbrev=False)
    parser.add_argument("scheme", choices=SOURCES)
    parser.add_argument("--fund", help="case-insensitive part of fund name")
    parser.add_argument("--json", action="store_true")
    url = SOURCES.get(argv[0], SOURCE_URL) if argv else SOURCE_URL
    meta = provenance(url, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        term = plain(args.fund)
        if args.fund is not None and not any(c.isalnum() for c in term):
            raise InputError("Supply fund name text")
        term = " ".join(term.replace("&", " and ").split())
        url = SOURCES[args.scheme]
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        body, _, final = nzfetch.fetch_bytes(url, timeout=16, max_bytes=700_000, allowed_hosts={"simplicity.kiwi"})
        if final.partition("#")[0].rstrip("/") != url.rstrip("/"):
            raise ValueError("Redirect changed the requested page")
        page = body.decode("utf-8", "replace")
        meta = provenance(url, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        day, records, skipped = parse(page, args.scheme, today)
        basis = BASIS
        if args.scheme == "investment" and any("category" not in r for r in records):
            basis += " Some investment categories unavailable."
        if (today - datetime.strptime(day, "%Y-%m-%d").date()).days > 65:
            basis = "Reporting date over 65 days old. " + basis
        rows = [r for r in records if matches(r["name"], term)]
        if skipped:
            basis += f" Funds skipped ({len(skipped)}). " + ", ".join(skipped)
        if not rows and any(matches(name, term) for name in skipped):
            raise ValueError("Cannot verify requested returns. " + ", ".join(skipped))
        if not rows:
            raise InputError("No matching fund in selected scheme")
        meta.update(scheme=args.scheme, latest_data=day, timezone="Pacific/Auckland", basis=basis,
                    catalogue_total=len(records) + len(skipped), total=len(rows), returned=len(rows), paging_complete=True,
                    skipped_count=len(skipped), skipped=skipped, partial=bool(skipped) or any(r["incomplete"] for r in rows))
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check Simplicity returns: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {meta['scheme']} to {meta['latest_data']} NZ | "
              f"{meta['total']} of {meta['catalogue_total']} funds")
        print(meta["basis"])
        for row in data["results"]:
            print(row["name"] + (f' ({row["category"]})' if "category" in row else ""))
            for period, value in row["return_percent"].items():
                print(" ", period, "unknown" if value is None else f"{value:.2f}%")
            if row["history_note"]:
                print(row["history_note"])
        print(f"{meta['source_url']} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
