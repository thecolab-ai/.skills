#!/usr/bin/env python3
"""Canonical Python CLI for au-solar-products."""
from __future__ import annotations

import argparse
import html
import unicodedata
import json
import csv
import io
import re
import sys
from datetime import datetime
from urllib.parse import urlsplit
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://cer.gov.au/schemes/renewable-energy-target/small-scale-renewable-energy-scheme/small-scale-technology-certificates/create-small-scale-technology-certificates"
PUBLISHER = "Clean Energy Regulator"
LICENCE = "Clean Energy Regulator material CC BY 4.0 with exclusions. Third-party rights reserved."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


TYPES = {"panel": "pv-modules", "inverter": "inverters", "battery": "solar-batteries"}
HEADERS = {
    "panel": ["Licensee/Certificate Holder", "Model Number", "CEC Approved Date", "Expiry Date", "Fire Tested"],
    "inverter": ["Manufacturer", "Series", "Model Number", "AC Power (kW)", "Approval Date", "Expiry date"],
    "battery": ["Manufacturer/Certificate Holder Account", "Brand Name", "Series", "Model Number",
                "Nominal Battery Capacity (kWh)", "Usable Capacity (kWh)", "CEC Approved Date", "CEC Expiry Date"],
}
FETCH = dict(allowed_hosts={"cer.gov.au"}, timeout=15)
WARNING = ("REC Registry upload file only. Includes expired rows. Products can be suspended or delisted. "
           "Current approval, safety and STC eligibility unknown. See CER suspension information.")
SIZE = 25


def check_url(url, final):
    target = urlsplit(final)
    paths = {urlsplit(url).path}
    if (target.scheme != "https" or target.netloc.lower() not in ("cer.gov.au", "cer.gov.au:443")
            or target.path.removesuffix("/") not in paths or target.query):
        raise ValueError("Redirect changed the CER resource")


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    check_url(url, final)
    return body.decode("utf-8")


def today():
    return datetime.now(ZoneInfo("Australia/Sydney")).date()


def document(page, kind):
    stamp, = re.findall(r'<span class="date">Last updated ([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today():
        raise ValueError("Future CER document date")
    name = TYPES[kind]
    pattern = (rf'<a\s+download [^>]*href="(/document/cec-approved-{name}(?:-\d+)?)">'
               rf'[^<]*<svg [^>]*icon-file-csv".*?</svg>\s*CEC approved {name.replace("-", " ")} '
               r'\( ([0-9]+(?:\.[0-9]+)?) KB CSV \)</a>')
    (path, size), = re.findall(pattern, page, re.S | re.I)
    return updated, "https://cer.gov.au" + path, float(size)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    # Trim before folding separators so a dash at either end still constrains a fragment.
    return re.sub(r"[-\s\u2010-\u2015\u2212]+", " ", text.strip().casefold())


def parse(raw, kind, size):
    if abs(len(raw) / 1024 - size) > 0.0051 or not raw.endswith(b"\n"):
        raise ValueError("Incomplete CSV or size differs from CER document page")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    header = HEADERS[kind]
    if next(reader, None) != header:
        raise ValueError("Changed CER CSV header")
    date_column = len(header) - (3 if kind == "panel" else 2)
    model_column = header.index("Model Number")
    rows, skipped, seen = [], [], set()
    for number, row in enumerate(reader, 1):
        try:
            if len(row) != len(header) or not all(v.strip() for v in row):
                raise ValueError("Missing or unexpected product fields")
            if tuple(row) in seen:
                raise ValueError("Repeated product record")
            start, end = [datetime.strptime(v, "%d/%m/%Y").date() for v in row[date_column:date_column + 2]]
            if end < start:
                raise ValueError("Expiry precedes approval")
            if kind == "panel" and row[-1] not in ("Yes", "No"):
                raise ValueError("Unexpected Fire Tested entry")
            for value in row[model_column + 1:date_column]:
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
                    raise ValueError("Unexpected power or capacity")
        except ValueError as exc:
            name = row[model_column].strip() if len(row) > model_column else None
            skipped.append(dict(row=number, name=name or None, reason=str(exc)))
            continue
        seen.add(tuple(row))
        rows.append(dict(zip(header, row)))
    if skipped and not rows:
        raise ValueError("No readable product records")
    return rows, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description="Clean Energy Regulator REC Registry product lists", allow_abbrev=False)
    parser.add_argument("kind", choices=TYPES)
    parser.add_argument("model", help="part of the Model Number column")
    parser.add_argument("--exact", action="store_true", help="match the entire model including suffixes")
    parser.add_argument("--literal", action="store_true", help="ignore case only, preserving punctuation and spacing")
    parser.add_argument("--offset", type=int, default=0, help="first matching row, zero-based")
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-solar-products: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        term = plain(args.model)
        # A dash on its own used to find hyphenated models, not every space.
        literal = args.literal or term == " "
        if literal:
            term = args.model.strip().casefold()
        if not term or args.offset < 0:
            raise InputError("Supply a model number fragment and nonnegative offset")
        page_url = url = "https://cer.gov.au/document_page/cec-approved-" + TYPES[args.kind]
        page = fetch_text(url, max_bytes=300_000, **FETCH)
        updated, url, size = document(page, args.kind)
        raw, _, final = nzfetch.fetch_bytes(url, max_bytes=2_000_000, **FETCH)
        check_url(url, final)
        rows, skipped = parse(raw, args.kind, size)
        matches = []
        for record in rows:
            model = record["Model Number"].casefold() if literal else plain(record["Model Number"])
            if (term == model if args.exact else term in model):
                matches.append(record)
        if not matches and skipped:
            raise ValueError(f"Cannot verify matches with {len(skipped)} skipped products")
        if rows and not matches:
            raise InputError("No matching Model Number in this file. Current approval unknown.")
        if args.offset and args.offset >= len(matches):
            raise InputError(f"Offset outside {len(matches)} matches")
    except InputError as exc:
        return fail(2, str(exc))
    except ZoneInfoNotFoundError:
        return fail(3, "Missing Australia/Sydney time zone data")
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, csv.Error) as exc:
        return fail(6, f"Cannot verify CER file: {exc}")

    selected = matches[args.offset:args.offset + SIZE]
    after = args.offset + len(selected)
    cursor = after if after < len(matches) else None
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated.isoformat())
    warning = WARNING + (" Document over 45 days old." if (today() - updated).days > 45 else "")
    if skipped:
        warning += f" Partial results. Skipped {len(skipped)} product records."
    if not rows:
        warning += " None listed in this size-checked file. Current approval unknown."
    meta.update(document_url=page_url, suspension_information=SOURCE_URL, warning=warning,
                date_format="day/month/year", file_rows=len(rows) + len(skipped),
                skipped=len(skipped), skipped_rows=skipped, total=len(matches), returned=len(selected),
                offset=args.offset, next_offset=cursor, paging_finished=cursor is None, partial=bool(skipped) or len(selected) < len(matches))
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print(f"{PUBLISHER} | document updated {updated} | {page_url}")
        print(f"{warning} {SOURCE_URL}")
        print(f"{len(selected)} of {len(matches)} matches at offset {args.offset}, {meta['file_rows']} file rows")
        for item in skipped:
            print(f"Skipped record {item['row']} | {item['name'] or 'unknown model'} | {item['reason']}")
        print("Dates are day/month/year")
        print(" | ".join(HEADERS[args.kind]))
        for row in selected:
            print(" | ".join(row.values()))
        if cursor:
            print(f"More matches with --offset {cursor}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
