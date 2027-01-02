#!/usr/bin/env python3
"""Read New Zealand's annual farm-gate producer prices from the OECD data service."""
from __future__ import annotations

import argparse
import json
import re
import sys
import csv
import io
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SOURCE_URL = ("https://sdmx.oecd.org/public/rest/data/OECD.TAD.ARP,DSD_AGR_POLIND"
              "@DF_MONEVA,/NZL.A.PP..XDC_T?format=csvfilewithlabels")
PUBLISHER = "OECD"
LICENCE = "OECD terms allow copying and reuse, including commercial use, with credit. Third-party limits may apply."
HOSTS = {"sdmx.oecd.org"}
EXPECTED = {"REF_AREA": "NZL", "FREQ": "A", "MEASURE": "PP", "UNIT_MEASURE": "XDC_T", "CURRENCY": "NZD"}
# Everyday words for the source's commodity names.
WORDS = {"CPC_0112": "corn", "CPC_EX_BV": "cattle", "CPC_EX_SH": "sheep lamb mutton", "CPC_022": "dairy", "CPC_EX_PT": "chicken",
         "CPC_EX_PK": "pork pig", "CPC_EX_EG": "egg"}
NOTE = ("Yearly national averages in NZ dollars per tonne at the farm gate, not adjusted for inflation. Sheepmeat is lamb and "
        "mutton together, raw milk is per tonne of milk and not of milk solids, and wool is degreased.")


class InputError(ValueError):
    """A bad argument or an unknown filter value (exit 2)."""


class SourceChanged(ValueError):
    """The source no longer has the form this parser knows (exit 6)."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def read_rows(url: str, wanted: dict[str, str]) -> list[dict[str, str]]:
    """The observations at *url*, refused unless every one is the series that was asked for."""
    text = nzfetch.fetch_text(url, timeout=30, allowed_hosts=HOSTS)
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    missing = {"TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", "UNIT_MULT", "Commodity", "COMMODITY", *wanted} - set(reader.fieldnames or [])
    if missing:
        raise SourceChanged(f"the reply is not the expected CSV, without {', '.join(sorted(missing))}")
    rows = list(reader)
    if not rows:
        raise SourceChanged("the series has no observations")
    for name, value in wanted.items():
        other = {row[name] for row in rows} - {value}
        if other:
            raise SourceChanged(f"{name} is {', '.join(sorted(map(str, other)))}, not {value}")
    return rows


def number(text: str | None) -> float | None:
    """A published figure, or None when it is blank or not a number. Never a zero in its place."""
    try:
        value = float(text or "")
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def status(row: dict[str, str]) -> str | None:
    """The source's remark on a figure, unless it is an ordinary one."""
    code = (row["OBS_STATUS"] or "").strip()
    return None if code in ("", "A") else (row.get("Observation status") or code).strip()


def last(text: str) -> int:
    if not text.isdecimal() or not 1 <= int(text) <= 100:
        raise argparse.ArgumentTypeError("give a whole number of years from 1 to 100")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description="Annual New Zealand farm-gate prices from the OECD", allow_abbrev=False)
    parser.add_argument("commodity", nargs="?", help="for example wheat, beef, lamb, wool or milk; omit for all")
    when = parser.add_mutually_exclusive_group()
    when.add_argument("--year", help="one year, for example 2019")
    when.add_argument("--last", type=last, default=1, help="how many of the newest years (default 1)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    return parser


def records(rows: list[dict[str, str]]) -> tuple[list[dict], list[str]]:
    """Every published price, newest year first, and what could not be read."""
    priced = {row["COMMODITY"] for row in rows if number(row["OBS_VALUE"]) is not None}
    found, odd, seen = [], [], set()
    for row in rows:
        code, year, price = row["COMMODITY"], (row["TIME_PERIOD"] or "").strip(), number(row["OBS_VALUE"])
        if code == "CPC_EX_XE" and code not in priced:
            continue  # a heading the source never gives a price for
        name = (row["Commodity"] or code).strip()
        if not re.fullmatch(r"\d{4}", year) or price is None or price <= 0:
            odd.append(f"{name}: no price published for {year or 'an unnamed year'}")
            continue
        if (code, year) in seen:
            raise SourceChanged(f"{name} {year} appears twice")
        seen.add((code, year))
        found.append({"commodity": name, "commodity_code": code, "year": int(year), "price": price,
                      "unit": "NZD per tonne", "status": status(row)})
    if not found:
        raise SourceChanged("no readable prices")
    found.sort(key=lambda one: (one["commodity"].casefold(), -one["year"]))
    return found, odd


def lookup(args: argparse.Namespace) -> tuple[list[dict], dict]:
    if args.year is not None and not re.fullmatch(r"\d{4}", args.year):
        raise InputError("--year needs four digits, for example 2019")
    rows = read_rows(SOURCE_URL, EXPECTED)
    found, odd = records(rows)
    names = {one["commodity_code"]: one["commodity"] for one in found}
    for row in rows:
        code = row["COMMODITY"]
        if code and code != "CPC_EX_XE":
            names.setdefault(code, (row["Commodity"] or code).strip())
    years = sorted({one["year"] for one in found})
    chosen = set(names)
    if args.commodity is not None:
        asked = re.findall(r"\w+", args.commodity.lower())
        chosen = {code for code, name in names.items() if asked and all(
            any(word.startswith(part) for word in re.findall(r"\w+", f"{name} {WORDS.get(code, '')}".lower())) for part in asked)}
        if not chosen:
            raise InputError(f"unknown commodity {args.commodity!r}. Use one of: {', '.join(sorted(names.values()))}")
    shown = [one for one in found if one["commodity_code"] in chosen]
    if args.year is not None:
        if int(args.year) not in years:
            raise InputError(f"no prices for {args.year}. The source has {years[0]} to {years[-1]}")
        shown = [one for one in shown if one["year"] == int(args.year)]
        wanted = [int(args.year)]
    else:
        wanted = years[-args.last:]
        shown = [one for one in shown if one["year"] in wanted]
    # A commodity without one of the years asked for is named, never left out in silence.
    have = {(one["commodity_code"], one["year"]) for one in shown}
    gaps = [f"{names[code]}: no price for {year}" for code in sorted(chosen) for year in wanted if (code, year) not in have]
    scales = {row.get("Unit multiplier") or row["UNIT_MULT"] for row in rows if row.get("UNIT_MULT") not in ("0", "", None)}
    return shown, {
        "returned": len(shown), "total": len(found), "counted": "yearly prices held by the source",
        "years_available": f"{years[0]} to {years[-1]}", "partial": bool(gaps or odd), "warnings": [*gaps, *(
            one for one in odd if not any(one.split(": no price")[0] == gap.split(": no price")[0] for gap in gaps))],
        "unit_conflict_at_source": (f"The source also tags these prices {' and '.join(sorted(map(str, scales)))!r}, which does not "
                                    "fit a price per tonne. The figures are shown exactly as published and not multiplied.")
        if scales else None,
        "note": NOTE, "licence": LICENCE, "latest_data": str(years[-1]), "latest_data_means": "newest year with a price"}


def footer(meta: dict) -> None:
    if meta.get("unit_conflict_at_source"):
        print(f"Unit: {meta['unit_conflict_at_source']}")


def line(one: dict) -> str:
    return f"{one['commodity']}, {one['year']}: NZ${one['price']:,.2f} per tonne" + (f" ({one['status']})" if one["status"] else "")


def run(argv: list[str]) -> dict:
    """The JSON envelope for one command line."""
    meta = provenance(SOURCE_URL, PUBLISHER)
    try:
        args = build_parser().parse_args(argv)
        results, extra = lookup(args)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.Blocked as exc:
        return error_envelope(4, f"network error: blocked: {exc}", meta, retry_after=exc.retry_after)
    except nzfetch.FetchError as exc:
        if exc.status in (404, 410):
            return error_envelope(6, f"source schema changed: page is gone: {exc}", meta)
        return error_envelope(5, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"source schema changed: {exc}", meta)
    meta = provenance(SOURCE_URL, PUBLISHER)
    meta.update({key: value for key, value in extra.items() if value is not None})
    return result_envelope(results, meta)


def print_text(payload: dict) -> None:
    meta = payload["meta"]
    if "error" in payload:
        print(f"error: {payload['error']['message']}", file=sys.stderr)
        return
    for record in payload["results"]:
        print(line(record))
    if not payload["results"]:
        print("Nothing matched.")
    print(f"\nShown: {meta['returned']} of {meta['total']} {meta['counted']}")
    footer(meta)
    for warning in meta["warnings"]:
        print(f"{'PARTIAL' if meta['partial'] else 'Note'}: {warning}")
    print(f"Note: {meta['note']}")
    if meta.get("latest_data"):
        print(f"Latest data: {meta['latest_data']} ({meta['latest_data_means']})")
    print(f"Source: {meta['source_url']} ({meta['publisher']}), retrieved {meta['retrieved_at']}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    payload = run(argv)
    if "--json" in argv:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print_text(payload)
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
