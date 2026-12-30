#!/usr/bin/env python3
"""Look up successful NSW On Demand trips by reporting month."""
import argparse
import csv
import html
import io
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "Transport for NSW"
HOST = "opendata.transport.nsw.gov.au"
URL = "https://opendata.transport.nsw.gov.au/data/dataset/f34892ca-3aa6-4536-94a7-f573e9ba4905/resource/8e9b4e2e-8427-4bfb-8852-2e31332ee28f/download/on-demand_patronage_statistics.csv"
MAPPING = "https://opendata.transport.nsw.gov.au/data/dataset/f34892ca-3aa6-4536-94a7-f573e9ba4905/resource/2fac4d1b-52fb-4ff1-9dc2-44c73a5b9dd8/download/contract-code-operator-and-contract-name-mapping_july2025.xlsx"
CATALOGUE = f"https://{HOST}/data/api/3/action/package_show?id=on-demand-patronage"
ZONE = "Australia/Sydney"
NOTE = ("Successful passenger trips only. Missing reports are unknown. Figures may be revised. "
        "Contract labels have no effective dates. Service coverage and capacity vary.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(value):
    return re.sub(r"(?:[^\w&]|_)+", " ", plain(value).replace("&", " & ")).strip()


def name_matches(query, label):
    label = fold(label)
    # Keep literal substring searches, but only equate & to a complete word.
    return query in label or re.sub(r"\band\b", "&", query) in re.sub(r"\band\b", "&", label)


def checked_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or actual.port not in (None, 443)
            or unquote(actual.path).rstrip("/") != unquote(expected.path).rstrip("/")
            or parse_qs(actual.query, keep_blank_values=True) != parse_qs(expected.query, keep_blank_values=True)):
        raise ValueError("Redirect changed the requested dataset or query")
    return body


def catalogue():
    raw = checked_bytes(CATALOGUE, timeout=12, max_bytes=500_000, allowed_hosts={HOST},
                        expect_json=True, accept="application/json,*/*")
    return json.loads(raw)


def download(resources, url, kind):
    record, = (r for r in resources if r["url"] == url)
    if record["format"] != kind or type(record["size"]) is not int:
        raise ValueError("Unexpected resource metadata")
    stamp = datetime.fromisoformat(record["last_modified"]).date()
    body = checked_bytes(url, timeout=15, max_bytes=500_000, allowed_hosts={HOST})
    if len(body) != record["size"]:
        raise ValueError(f"Incomplete or changed {kind}")
    return body, str(stamp)


def names(body, skipped=None):
    if skipped is None:
        skipped = []
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if sum(f.file_size for f in z.infolist()) > 2_000_000:
            raise ValueError("Unexpected mapping size")
        strings = ["".join(t.itertext()).strip() for t in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    labels = {}
    rows = sheet.findall(".//{*}row")
    seen = {}
    previous = 0
    for row in rows:
        number = int(row.get("r", previous + 1))
        if number <= previous or (not previous and number != 1):
            raise ValueError("Unexpected mapping row reference")
        previous = number
        values = {}
        malformed = False
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is None and len(cell) == 0:
                continue
            ref = cell.get("r", "")
            col = ref[:1]
            if (ref != f"{col}{number}" or col not in ("A", "B", "C") or col in values
                    or cell.get("t") != "s" or not raw or not raw.isdecimal()
                    or int(raw) >= len(strings) or cell.find("{*}f") is not None):
                malformed = True
                continue
            values[col] = strings[int(raw)]
        if number == 1:
            if malformed or values != {"A": "Contract Code", "B": "Operator & Contract Name",
                                       "C": "Updated Operator & Contract Name"}:
                raise ValueError("Changed mapping headings")
            continue
        code = values.get("A", "").upper()
        label = f"mapping row {number} ({code or 'missing code'})"
        if not code:
            skipped.append(label)
        elif code in seen:
            if code in labels:
                del labels[code]
                skipped.append(seen[code])
            skipped.append(label)
        else:
            seen[code] = label
            if malformed or not values.get("B"):
                skipped.append(label)
            else:
                labels[code] = (values["B"], values.get("C"))
    if not labels:
        raise ValueError("Empty contract mapping")
    return labels


def parse(body, labels, args, meta, skipped=None):
    if skipped is None:
        skipped = []
    if (b"\n" in body and not body.endswith(b"\n")):
        raise ValueError("Incomplete patronage CSV")
    reader = csv.reader(io.StringIO(body.decode("utf-8-sig")), strict=True)
    if next(reader, None) != ["CONTRACT_CODE", "REPORTING_PERIOD", "TOTAL_PATRONAGE"]:
        raise ValueError("Unexpected patronage columns")
    rows = {}
    seen = {}
    latest = ""
    for cells in reader:
        code, month = (cells + ["", ""])[:2]
        count = cells[2] if len(cells) == 3 else ""
        label = f"CSV line {reader.line_num} ({code} {month})"
        if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", month):
            skipped.append(label + " invalid month")
            continue
        latest = max(latest, month)
        key = (month, code.upper())
        if not re.fullmatch(r"[A-Za-z0-9]+", code) or code.upper() not in labels:
            skipped.append(label + " missing contract mapping")
            continue
        if key in seen:
            if key in rows:
                del rows[key]
                skipped.append(seen[key] + " duplicate")
            skipped.append(label + " duplicate")
            continue
        seen[key] = label
        original, updated = labels[code.upper()]
        trips = int(count) if re.fullmatch(r"[0-9]{1,18}", count) else None
        rows[key] = dict(contract=code, name=original, updated_name=updated, month=month,
                         successful_trips=trips)
    if not rows:
        raise ValueError("Patronage CSV has no data rows")
    if not any(r["successful_trips"] is not None for r in rows.values()):
        raise ValueError("No readable trip counts")
    warnings = [f"{r['contract']} {r['month']}: unreadable trip count omitted, trips unknown"
                for r in rows.values() if r["successful_trips"] is None]
    today = datetime.now(ZoneInfo(ZONE))
    end = datetime.strptime(latest, "%Y-%m")
    lag = (today.year - end.year) * 12 + today.month - end.month
    if lag < 1:
        raise ValueError("Current or future reporting period")
    target = None if getattr(args, "history", False) else args.month or latest
    available = [r for (month, code), r in rows.items() if target is None or month == target]
    query = fold(args.name)
    matches = [r for r in available if (not args.contract or r["contract"].upper() == args.contract.upper())
               and (not query or any(name_matches(query, r[k]) for k in ("name", "updated_name")))]
    if not matches:
        if skipped:
            raise ValueError(f"Cannot verify a match. Skipped {len(skipped)} records: " + ", ".join(skipped))
        raise InputError(f"No matching report for {target or 'any month'}. Trips unknown. Latest CSV month {latest}.")
    if target is None:
        matches.sort(key=lambda r: (r["month"], r["contract"].upper()))
    meta.update(latest_data=latest, month=target, timezone=ZONE, unit="successful passenger trips",
                csv_rows=len(rows), total=len(available), returned=len(matches), paging_complete=True,
                coverage="published rows only", possibly_stale=lag > 2, warning=NOTE)
    result = result_envelope(matches, meta)
    if warnings or skipped:
        meta.update(partial=True, unreadable_counts=len(warnings), skipped=len(skipped), skipped_records=skipped)
        result["warnings"] = warnings + [f"Skipped {item}" for item in skipped]
    return result


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    period = parser.add_mutually_exclusive_group()
    period.add_argument("--history", action="store_true", help="all published months, earliest first")
    period.add_argument("--month", help="YYYY-MM, default latest CSV month")
    parser.add_argument("--name", type=str.strip, help="part of either listed contract name")
    parser.add_argument("--contract", type=str.strip, help="exact contract code")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if (args.name is not None and not fold(args.name)) or args.contract == "":
            raise InputError("Provide non-empty contract or name")
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Expected YYYY-MM")
        data = catalogue()
        if data["success"] is not True or data["result"]["name"] != "on-demand-patronage":
            raise ValueError("Unexpected catalogue response")
        resources = data["result"]["resources"]
        body, modified = download(resources, URL, "CSV")
        mapping, mapped = download(resources, MAPPING, "XLSX")
        meta = provenance(URL, OWNER, licence="CC BY 4.0")
        meta.update(csv_modified=modified, mapping_url=MAPPING, mapping_modified=mapped)
        skipped = []
        return parse(body, names(mapping, skipped), args, meta, skipped)
    except InputError as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing NSW time zone data"
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, csv.Error, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError, OSError) as exc:
        code, message = 6, f"Cannot verify On Demand data: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | retrieved {meta['retrieved_at']} | {URL} ({meta['csv_modified']})")
        print(f"Name mapping {meta['mapping_modified']} | {MAPPING}")
        print(f"{meta['month'] or 'All published months'} | {meta['returned']} of {meta['total']} published records | {meta['warning']}")
        if meta["possibly_stale"]:
            print("Possibly stale. Last reported month", meta["latest_data"])
        if meta.get("skipped"):
            print("Skipped records", meta["skipped"])
        for warning in data.get("warnings", []):
            print(warning)
        for r in data["results"]:
            if meta["month"] is None:
                print(r["month"], end=" | ")
            print(r["contract"], r["name"], r["updated_name"] or "no updated label",
                  r["successful_trips"] if r["successful_trips"] is not None else "unknown", "successful trips", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
