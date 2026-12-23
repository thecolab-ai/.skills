#!/usr/bin/env python3
"""Read monthly NSW Opal trip estimates by mode and card type."""
import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/c92c0418-8678-4e39-9c34-70be8c35f7ef/resource/c77b83d7-cdcd-4a0e-9b12-fcc159727589/download/all_modes.csv"
CATALOGUE = f"https://{HOST}/data/api/3/action/package_show?id=opal-trips-all-modes"
ZONE = "Australia/Sydney"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MODES = ("bus", "metro", "train", "light rail", "ferry", "unallocated")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download():
    data = nzfetch.fetch_json(CATALOGUE, timeout=12, max_bytes=500_000, allowed_hosts={HOST})
    if data["success"] is not True or data["result"]["name"] != "opal-trips-all-modes":
        raise ValueError("Unexpected catalogue response")
    resource, = [r for r in data["result"]["resources"] if r["url"] == URL]
    if resource["format"] != "CSV" or type(resource["size"]) is not int:
        raise ValueError("Changed file information")
    body, _, _ = nzfetch.fetch_bytes(URL, timeout=15, max_bytes=2_000_000, allowed_hosts={HOST})
    if len(body) != resource["size"] or not body.endswith(b"\n"):
        raise ValueError("Incomplete CSV or catalogue size mismatch")
    return body.decode("utf-8-sig"), resource["description"]


def select(text, args, today, meta):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    if next(reader, []) != ["Year_Month", "Card_type", "Travel_Mode", "Trip"]:
        raise ValueError("Changed Opal CSV columns")
    rows = {}
    periods = set()
    for label, card, mode, trips in reader:
        name, year = label.split("-")
        if not re.fullmatch("[0-9]{4}", year) or not card.strip() or mode.casefold() not in MODES:
            raise ValueError("Invalid reporting month, card or mode")
        n = MONTHS.index(name) + 1
        period = f"{year}-{n:02d}"
        periods.add(int(year) * 12 + n)
        key = (period, card.casefold(), mode.casefold())
        if key in rows or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", trips):
            raise ValueError("Duplicate or unreadable trip estimate")
        rows[key] = dict(month=period, card_type=card, travel_mode=mode, estimated_trips=trips)
    if not periods or max(periods) - min(periods) + 1 != len(periods):
        raise ValueError("Empty file or missing reporting month")
    age = today.year * 12 + today.month - max(periods)
    if age < 1:
        raise ValueError("Last reporting month incomplete or in the future")
    latest = max(rows)[0]
    target = args.month or latest
    available = [r for r in rows.values() if r["month"] == target]
    if not available:
        raise InputError(f"Month unavailable. Published range {min(rows)[0]} through {latest}")
    matches = [r for r in available if (not args.mode or args.mode == r["travel_mode"].casefold())
               and (not args.card or args.card.strip().casefold() == r["card_type"].casefold())]
    if not matches:
        raise InputError("No matching rows. Omit the filters to see available modes and card types.")
    warnings = ["Estimates only. Do not combine modes, operators or lines. Methods changed in 2024."]
    if target < "2024-04":
        warnings.append("Earlier than the catalogue's April 2024 start. Method comparability unknown.")
    if age > 2:
        warnings.append(f"Possibly stale. The last reported month is {latest}.")
    partial = target == "2024-12" and any(r["travel_mode"].casefold() == "light rail" for r in matches)
    if partial:
        warnings.append("December 2024 light rail is incomplete due to missing Parramatta data.")
    meta.update(latest_data=latest, month=target, timezone=ZONE, unit="estimated trips",
                total=len(available), returned=len(matches), paging_complete=True,
                known_incomplete=partial, warnings=warnings)
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, default latest published month")
    parser.add_argument("--mode", choices=MODES, type=str.casefold)
    parser.add_argument("--card", help="exact published card type ignoring case")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="CC BY 4.0")
    try:
        args = parser.parse_args(argv)
        if args.card is not None and not args.card.strip():
            raise InputError("Provide a card type or omit --card")
        if args.month is not None and not re.fullmatch("[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM")
        text, notes = download()
        if not isinstance(notes, str) or not notes.strip():
            raise ValueError("Missing publisher coverage notes")
        meta.update(catalogue_url=CATALOGUE, publisher_notes=notes,
                    retrieved_at=provenance(URL, OWNER)["retrieved_at"])
        return select(text, args, datetime.now(ZoneInfo(ZONE)).date(), meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Sydney time zone data", meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (csv.Error, ValueError, TypeError, KeyError) as exc:
        return error_envelope(6, f"Cannot verify Opal trip data: {exc}", meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {meta['month']} | {meta['returned']} of {meta['total']} rows")
        print(f"{URL} | retrieved {meta['retrieved_at']}")
        print(meta["publisher_notes"])
        for note in meta["warnings"]:
            print(note)
        for row in data["results"]:
            print("{travel_mode} | {card_type} | {estimated_trips} estimated trips".format(**row))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
