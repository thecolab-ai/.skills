#!/usr/bin/env python3
"""Read the latest AEMO NEM medium-term generator availability from NEMWeb."""
import argparse
import html
import unicodedata
import csv
import io
import json
from functools import lru_cache
import re
import sys
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://nemweb.com.au/Reports/Current/MTPASA_DUIDAvailability/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=18, allowed_hosts={"nemweb.com.au"}, max_bytes=7_000_000)
REPORT = re.compile(r"/Reports/CURRENT/MTPASA_DUIDAvailability/PUBLIC_MTPASADUIDAVAILABILITY_(\d{12})_(\d{16})\.zip", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def region_id(value):
    states = {"new south wales": "NSW1", "queensland": "QLD1", "south australia": "SA1",
              "tasmania": "TAS1", "victoria": "VIC1"}
    key = plain(value)
    code = states.get(key, key.replace(" ", "").upper())
    return code + "1" if code + "1" in REGIONS else code


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, **FETCH)
    target = urlsplit(final)
    if (target.scheme != "https" or target.netloc.lower().removesuffix(":443") != "nemweb.com.au"
            or unquote(target.path).lower().removesuffix("/") != urlsplit(url).path.lower().removesuffix("/")):
        raise ValueError("Unexpected AEMO redirect")
    if target.query:
        raise ValueError("Unexpected query in source redirect")
    return body


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete MT PASA directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    if len(links) != len(re.findall(r"<a\b", html, re.I)) or re.search(
            r"<link\b[^>]*\brel\s*=\s*['\"]?(?:next|prev|previous)\b", html, re.I):
        raise ValueError("Unrecognised link or pagination in AEMO directory")
    reports = []
    for path in links:
        if path.upper() == "/REPORTS/CURRENT":
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in MT PASA directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO MT PASA reports listed")
    stamp, serial, path = max(reports)
    end = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=AEST)
    return "https://nemweb.com.au" + path, end, serial


FORMAT = "%Y/%m/%d %H:%M:%S"
HEADER = ("I,MTPASA,DUIDAVAILABILITY,3,PUBLISH_DATETIME,DAY,REGIONID,DUID,PASAAVAILABILITY,"
          "PASAUNITSTATE,PASARECALLTIME,LATEST_OFFER_DATETIME,LASTCHANGED,CARRYOVERSTATUS").split(",")
WARNING = ("MT PASA offers only. Check offer times and carryover. Energy limits are excluded. "
           "These figures cannot confirm dispatch or outages. Dates and times use AEST (UTC+10).")


@lru_cache(maxsize=4096)
def timestamp(value):
    return datetime.strptime(value, FORMAT).replace(tzinfo=AEST)


def offer(row, issued):
    try:
        submitted = timestamp(row[11])
        offered = submitted.isoformat() if submitted <= issued else None
    except ValueError:
        offered = None
    mw = int(row[8]) if re.fullmatch(r"[0-9]{1,6}", row[8]) else None
    state = row[9].strip() or None
    recall = int(row[10]) if re.fullmatch(r"[0-9]{1,6}", row[10]) else None
    carry = int(row[13]) if row[13] in ("0", "1") else None
    return dict(region=row[6], duid=row[7], availability_mw=mw, unit_state=state,
                latest_offer=offered, carryover_status=carry, recall_days=recall,
                partial=None in (mw, state, offered, carry) or (row[10] != "" and recall is None))


def parse(stream, run, serial, requested):
    reader = csv.reader(stream, strict=True)
    head = next(reader, [])
    if (len(head) < 8 or head[:5] != ["C", "SETP.WORLD", "MTPASADUIDAVAILABILITY", "AEMO", "PUBLIC"]
            or head[7] != serial or next(reader, []) != HEADER):
        raise ValueError("Unexpected report, serial or availability columns")
    issued = timestamp(head[5] + " " + head[6])
    if not run <= issued < run + timedelta(hours=3):
        raise ValueError("Issue time inconsistent with run")
    stamp = run.strftime(FORMAT)
    days, units, selected, duplicates = set(), {}, {}, set()
    invalid, conflicts, invalid_offers = [], set(), set()
    target = requested
    for count, row in enumerate(reader, 3):
        if row == ["C", "END OF REPORT", str(count)]:
            if next(reader, None) is not None:
                raise ValueError("Trailing report data")
            break
        if row[:5] != ["D", "MTPASA", "DUIDAVAILABILITY", "3", stamp]:
            raise ValueError(f"Wrong run, table or footer on line {count}")
        duid = row[7].strip() if len(row) > 7 else ""
        try:
            if len(row) <= 5 or not row[5].endswith(" 00:00:00"):
                raise ValueError
            day = timestamp(row[5]).date()
        except ValueError:
            invalid.append(f"line {count} ({duid or 'unknown DUID'})")
            continue
        if len(row) != len(HEADER) or row[6] not in REGIONS or not duid:
            invalid.append(f"line {count} ({duid or 'unknown DUID'})")
            if duid:
                invalid_offers.add((day, duid))
            continue
        region = row[6]
        if units.setdefault(duid, region) != region:
            conflicts.add(duid)
            invalid.append(f"line {count} ({duid}, conflicting regions)")
        days.add(day)
        if requested is None and (target is None or day < target):
            target = day
            selected.clear()
            duplicates.clear()
        if day == target:
            if duid in selected:
                duplicates.add(duid)
            row[7] = duid
            selected[duid] = offer(row, issued)
    else:
        raise ValueError("Missing or incorrect report row count")

    if count == 3:
        return issued, {}, {}, dict(first_date=None, last_date=None, date=None,
                                   report_rows=0, total_units=0, run=run.isoformat(), invalid_rows=[])
    if (len(days) < 1080 or (max(days) - min(days)).days + 1 != len(days)
            or abs((min(days) - run.date()).days) > 8 or set(units.values()) != set(REGIONS)):
        raise ValueError("Incomplete or unexpected MT PASA horizon or regions")
    if target not in days:
        raise InputError(f"Choose a date in the published range {min(days)} to {max(days)}")
    # Even a short row can identify a second offer for the same unit-day.
    duplicates.update(duid for day, duid in invalid_offers if day == target)
    for duid in duplicates | conflicts:
        selected.pop(duid, None)
    info = dict(first_date=str(min(days)), last_date=str(max(days)), date=str(target),
                report_rows=count - 3, total_units=len(units), run=run.isoformat(), invalid_rows=invalid)
    return issued, units, selected, info


def read_zip(body, url, run, serial, requested):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 80_000_000:
            raise ValueError("Expected one matching availability CSV up to 80 MB")
        with io.TextIOWrapper(archive.open(files[0]), encoding="utf-8-sig", newline="") as stream:
            return parse(stream, run, serial, requested)


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--region", type=region_id, choices=REGIONS)
    group.add_argument("--duid", type=lambda s: s.strip().upper(), help="Exact dispatchable unit ID")
    parser.add_argument("--date", type=date.fromisoformat, help="YYYY-MM-DD (default first published day)")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-generator-availability: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.duid is not None and not plain(args.duid):
            raise InputError("Supply a DUID")
        url, run, serial = latest(download(INDEX).decode("utf-8-sig"))
        body = download(url)
        issued, units, records, info = read_zip(body, url, run, serial, args.date)
        age = now() - issued
        if age < -timedelta(minutes=5):
            return fail(5, f"Future report issued {issued.isoformat()}")
        if units and args.duid and args.duid not in units:
            key = plain(args.duid.replace("_", " "))
            matches = [u for u in units if plain(u.replace("_", " ")) == key]
            if len(matches) != 1:
                raise InputError("Ambiguous DUID, use the exact ID" if matches else "Unknown DUID in this report")
            args.duid = matches[0]
        expected = {key for key, region in units.items() if
                    (not args.region or args.region == region) and (not args.duid or args.duid == key)}
        skipped = sorted(expected - records.keys())
        results = [records[key] for key in sorted(expected & records.keys())]
        if units and not results:
            raise ValueError(f"Missing or duplicate unit data for {info['date']}: {skipped}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=issued.isoformat())
    meta.update(**info, returned=len(results), skipped=len(skipped), missing_or_duplicate=skipped,
                invalid_count=len(info["invalid_rows"]),
                partial=not units or bool(skipped or info["invalid_rows"]) or any(r["partial"] for r in results),
                paging_complete=True, warning=WARNING)
    if not units:
        meta["warning"] += " No offers listed. Generator availability unknown."
    if age > timedelta(hours=42):
        meta["warning"] = "Stale report, over 42 hours old. Current conditions unknown. " + meta.get("warning", "")
    if args.json:
        print(json.dumps(result_envelope(results, meta)))
    else:
        heading = f"AEMO offers for {info['date']}" if units else "AEMO offers"
        print(heading, "| issued", issued.isoformat(), "| run", info["run"])
        if units:
            print(len(results), "returned from", len(units), "units |", info["report_rows"], "rows covering",
                  info["first_date"], "to", info["last_date"])
        print(meta["warning"])
        if units and meta["partial"]:
            print(f"Partial data. Missing or duplicate units ({len(skipped)}):", ", ".join(skipped) or "none")
            if meta["invalid_count"]:
                print(f"Skipped report rows ({meta['invalid_count']}):", ", ".join(meta["invalid_rows"]))
        print("Region | DUID | MW | Unit state | Latest offer | Carryover status | Recall days")
        for r in results:
            print(*("unknown" if r[k] is None else r[k] for k in
                    ("region", "duid", "availability_mw", "unit_state", "latest_offer", "carryover_status",
                     "recall_days")), sep=" | ")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
