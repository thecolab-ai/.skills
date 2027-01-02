#!/usr/bin/env python3
"""Read New Zealand's two consumer confidence series from the OECD data service."""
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
from provenance import error_envelope, provenance, result_envelope  # noqa: E402

SOURCE_URL = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@"
              "DF_CS,/NZL.Q.CCICP.PB._Z.Y._Z._Z.N")
PUBLISHER = "OECD"
LICENCE = "OECD terms allow copying and reuse, including commercial use, with credit. Third-party limits may apply."
HOSTS = {"sdmx.oecd.org"}
MAX_PERIODS = 200
SERIES = {
    "national-quarterly": {
        "url": SOURCE_URL, "name": "National consumer survey, quarterly", "period": r"\d{4}-Q[1-4]",
        "expected": {"REF_AREA": "NZL", "FREQ": "Q", "MEASURE": "CCICP", "UNIT_MEASURE": "PB", "ADJUSTMENT": "Y",
                     "ACTIVITY": "_Z", "TRANSFORMATION": "_Z", "TIME_HORIZ": "_Z",
                     "METHODOLOGY": "N", "UNIT_MULT": "0"},
        "reading": "The source labels the unit a percentage balance. It is not the share of people who are confident."},
    "harmonised-monthly": {
        "url": ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@"
                "DF_CLI,/NZL.M.CCICP.IX._Z.AA.IX._Z.H"),
        "name": "OECD-harmonised consumer confidence index, monthly", "period": r"\d{4}-(?:0[1-9]|1[0-2])",
        "expected": {"REF_AREA": "NZL", "FREQ": "M", "MEASURE": "CCICP", "UNIT_MEASURE": "IX", "ADJUSTMENT": "AA",
                     "ACTIVITY": "_Z", "TRANSFORMATION": "IX", "TIME_HORIZ": "_Z",
                     "METHODOLOGY": "H", "UNIT_MULT": "0"},
        "reading": "An amplitude-adjusted index the OECD makes comparable between countries. Check its latest period separately."},
}
NOTE = "The two series use different scales and methods. Compare a figure only with earlier figures of the same series."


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
    missing = {"TIME_PERIOD", "OBS_VALUE", "OBS_STATUS", *wanted} - set(reader.fieldnames or [])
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


def periods(text: str) -> int:
    if not text.isdecimal() or not 1 <= int(text) <= MAX_PERIODS:
        raise argparse.ArgumentTypeError(f"give a whole number from 1 to {MAX_PERIODS}")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(description="New Zealand consumer confidence from the OECD", allow_abbrev=False)
    parser.add_argument("--series", choices=list(SERIES), help="omit for both")
    parser.add_argument("--periods", type=periods, default=8, help="latest quarters or months to show (default 8)")
    parser.add_argument("--json", action="store_true", help="print JSON")
    return parser


def read_series(name: str, count: int) -> tuple[dict, list[str]]:
    series = SERIES[name]
    url = f"{series['url']}?lastNObservations={count}&format=csvfilewithlabels"
    rows = read_rows(url, series["expected"])
    readings, odd = {}, []
    for row in rows:
        period, value = (row["TIME_PERIOD"] or "").strip(), number(row["OBS_VALUE"])
        if not re.fullmatch(series["period"], period) or value is None:
            odd.append(f"{name}: no figure for {period or 'an unnamed period'}")
        elif period in readings:
            raise SourceChanged(f"{period} appears twice")
        else:
            readings[period] = {"period": period, "value": value, "status": status(row)}
    if not readings:
        raise SourceChanged(f"no readable figures in {name}")
    if len(rows) < count:
        odd.append(f"{name}: the source sent {len(rows)} of the {count} periods asked for")
    newest = sorted(readings, reverse=True)
    label = rows[0]
    return {
        "series": name, "name": series["name"], "latest_period": newest[0],
        "unit_as_published": label.get("Unit of measure"), "adjustment_as_published": label.get("Adjustment"),
        "how_to_read": series["reading"], "readings": [readings[period] for period in newest],
        "source_url": url}, odd


def lookup(args: argparse.Namespace) -> tuple[list[dict], dict]:
    wanted = [args.series] if args.series else list(SERIES)
    found, odd, failed = [], [], None
    for name in wanted:
        try:
            one, trouble = read_series(name, args.periods)
        except (nzfetch.FetchError, ValueError) as exc:
            failed = failed or exc
            odd.append(f"{name}: not available, {exc}")
            continue
        found.append(one)
        odd += trouble
    if not found:
        raise failed
    return found, {
        "source_url": found[0]["source_url"], "returned": len(found), "total": len(wanted), "counted": "series asked for",
        "partial": bool(odd), "warnings": odd, "note": NOTE, "licence": LICENCE,
        "latest_data": "; ".join(f"{one['series']} {one['latest_period']}" for one in found),
        "latest_data_means": "newest period of each series"}


def line(one: dict) -> str:
    unit = f"{one['unit_as_published']}, {one['adjustment_as_published']}".lower()
    rows = [f"  {row['period']}: {row['value']:g}" + (f" ({row['status']})" if row["status"] else "") for row in one["readings"]]
    return "\n".join([f"{one['name']} ({unit})", *rows, f"  {one['how_to_read']}", f"  {one['source_url']}"])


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
