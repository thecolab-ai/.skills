#!/usr/bin/env python3
"""Read NEM unit power at dispatch start and group by AEMO energy source."""
import argparse
import csv
import html
import io
import json
from decimal import Decimal
import re
import sys
import unicodedata
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://nemweb.com.au/Reports/Current/Dispatch_SCADA/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=10, allowed_hosts={"nemweb.com.au"}, max_bytes=1_000_000)
REPORT = re.compile(r"/Reports/CURRENT/Dispatch_SCADA/PUBLIC_DISPATCHSCADA_(\d{12})_(\d{16})\.zip", re.I)


def plain(text, dash=" "):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", dash, text).casefold().split())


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
    if target.query or target.fragment:
        raise ValueError("Unexpected AEMO redirect parameters")
    return body


def latest(html):
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete dispatch directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    if len(links) != len(re.findall(r"<a\b", html, re.I)) or re.search(
            r"""<link\b[^>]*\brel\s*=\s*(?:["'][^"'<>]*?)?\b(?:next|prev|previous)\b""", html, re.I):
        raise ValueError("Unrecognised link or pagination in AEMO directory")
    reports = []
    for path in links:
        if path.upper() in ("/REPORTS/CURRENT", "/REPORTS/CURRENT/DISPATCH_SCADA/DUPLICATE"):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in dispatch directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO dispatch reports listed")
    stamp, serial, path = max(reports)
    end = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=AEST)
    if end.minute % 5:
        raise ValueError("Invalid dispatch interval")
    return "https://nemweb.com.au" + path, end, serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 4_000_000:
            raise ValueError("Expected one matching dispatch CSV up to 4 MB")
        return archive.read(files[0]).decode("utf-8-sig")


GENERATORS = "https://nemweb.com.au/Reports/Current/CDEII/CO2EII_AVAILABLE_GENERATORS.CSV"
SCADA = ["I", "DISPATCH", "UNIT_SCADA", "1", "SETTLEMENTDATE", "DUID", "SCADAVALUE", "LASTCHANGED"]
MAPPING = ["I", "CO2EII", "PUBLISHING", "1", "STATIONNAME", "DUID", "GENSETID", "REGIONID",
           "CO2E_EMISSIONS_FACTOR", "CO2E_ENERGY_SOURCE", "CO2E_DATA_SOURCE"]
NOTICE = ("Signed instantaneous MW at interval start. Partial coverage of generation. "
          "SCADA can include loads and storage. Unmapped and ambiguous units are separate.")


def report(text, header, source):
    rows = list(csv.reader(io.StringIO(text), strict=True))
    if (len(rows) < 4 or rows[0][:5] != ["C", *source, "AEMO", "PUBLIC"] or rows[1] != header
            or rows[-1] != ["C", "END OF REPORT", str(len(rows))]):
        raise ValueError(f"Incorrect or incomplete {source[1]} report")
    if any(row[:4] != ["D", *header[1:4]] for row in rows[2:-1]):
        raise ValueError(f"Unexpected {source[1]} record type")
    return rows[0], rows[2:-1]


def unit_id(row):
    if len(row) > 5 and re.fullmatch(r"[A-Z0-9_#/-]+", row[5]):
        return row[5]
    return None


def readings(text, end, serial, skipped):
    head, rows = report(text, SCADA, ("NEMP.WORLD", "DISPATCHSCADA"))
    if head[7:8] != [serial]:
        raise ValueError("Wrong SCADA report serial")
    values = {}
    seen = set()
    for index, row in enumerate(rows, 3):
        duid = unit_id(row)
        if duid and duid in seen:
            raise ValueError("Duplicate SCADA unit")
        seen.add(duid)
        if (not duid or len(row) != len(SCADA) or row[4] != end.strftime("%Y/%m/%d %H:%M:%S")
                or not re.fullmatch(r"-?\d{1,10}(?:\.\d{1,6})?", row[6])):
            skipped.append(f"SCADA {duid or 'unknown unit'} (row {index})")
            continue
        values[duid] = Decimal(row[6])
    if not values:
        raise ValueError("No usable SCADA readings")
    return values, seen - values.keys()


def generators(text, skipped):
    head, rows = report(text, MAPPING, ("SETP.WORLD", "CO2EII_AVAILABLE_GENERATORS_WEB"))
    stamp = datetime.strptime(" ".join(head[5:7]), "%Y/%m/%d %H:%M:%S").replace(tzinfo=AEST)
    units = {}
    incomplete = set()
    for index, row in enumerate(rows, 3):
        duid = unit_id(row)
        if (not duid or len(row) != len(MAPPING) or row[7] not in REGIONS
                or not row[4].strip() or not row[9].strip() or "\ufffd" in row[4] + row[9]):
            # Only use a repaired ID to withhold classification, never to assign a fuel.
            if not duid:
                duid = row[5].strip().upper() if len(row) > 5 else ""
                if not re.fullmatch(r"[A-Z0-9_#/-]+", duid):
                    raise ValueError(f"Unidentifiable generator list DUID (row {index})")
            skipped.append(f"generator list {duid} (row {index})")
            incomplete.add(duid)
            continue
        units.setdefault(duid, set()).add((row[4], row[7], row[9]))
    if not units:
        raise ValueError("No usable generator identities")
    return stamp, units, incomplete


def select(values, units, incomplete, requested, station):
    groups, unresolved = {}, {"unmapped": [], "ambiguous": []}
    missing = []
    if station:
        ids = {duid for duid, labels in units.items() if any(station in plain(name) for name, _, _ in labels)}
        if not ids:
            if incomplete:
                raise ValueError("Cannot verify station name against an incomplete generator list")
            raise InputError("Station name absent from this generator list. Power unknown.")
        missing = sorted(ids - values.keys())
        if len(missing) == len(ids):
            raise ValueError("No usable SCADA readings for " + ", ".join(missing))
    elif requested:
        if requested not in values:
            raise InputError("DUID absent from this SCADA report. Power unknown.")
        ids = {requested}
    else:
        ids = None

    rows = []
    for duid, mw in values.items():
        labels = units.get(duid, set())
        # A corrupt second fuel row must never turn a hybrid into a single-fuel unit.
        if len(labels) == 1 and duid not in incomplete:
            kind, fuel = "matched", next(iter(labels))[2]
        else:
            kind, fuel = "ambiguous" if labels else "unmapped", None
            unresolved[kind].append(duid)
        if ids is None:
            groups.setdefault((kind, fuel), []).append(mw)
        elif duid in ids:
            rows.append(dict(duid=duid, signed_mw=str(mw), mapping=kind,
                             candidates=[dict(station=name, region=region, energy_source=source)
                                         for name, region, source in sorted(labels)]))
    if ids is None:
        rows = [dict(mapping=kind, energy_source=fuel, unit_count=len(amounts),
                     signed_mw=str(sum(amounts))) for (kind, fuel), amounts in sorted(groups.items())]
    return rows, unresolved, missing


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    lookup = parser.add_mutually_exclusive_group()
    lookup.add_argument("--duid", help="exact dispatch unit ID instead of fuel totals")
    lookup.add_argument("--station", type=plain, help="part of a station name from the generator list")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-power-generation: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        if args.station == "":
            raise InputError("Supply a station name")
        if args.duid is not None:
            # Preserve hyphens in identifiers, including pasted typographic variants.
            args.duid = plain(args.duid, dash="-").upper()
            if not re.fullmatch(r"[A-Z0-9_#/-]{1,20}", args.duid):
                raise InputError("Supply a single NEM dispatch unit ID")
        url, end, serial = latest(download(INDEX).decode("utf-8-sig"))
        body = download(url)
        skipped = []
        values, invalid = readings(unpack(body, url), end, serial, skipped)
        if args.duid and args.duid in invalid:
            raise ValueError(f"Invalid SCADA reading for {args.duid}")
        report_url, url = url, GENERATORS
        stamp, units, incomplete = generators(download(url).decode("utf-8-sig"), skipped)
        clock = now()
        age = clock - end
        if stamp > clock:
            return fail(5, f"Future generator list dated {stamp.isoformat()}")
        url = report_url
        if age < -timedelta(minutes=5):
            return fail(5, f"Future dispatch interval ending {end.isoformat()}")
        rows, unresolved, missing = select(values, units, incomplete, args.duid, args.station)
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", exc.retry_after)
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    start = end - timedelta(minutes=5)
    matched = len(values) - sum(map(len, unresolved.values()))
    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=start.isoformat())
    meta.update(interval_end=end.isoformat(), generator_list_url=GENERATORS, generator_list_at=stamp.isoformat(),
                scada_units=len(values), matched_units=matched, unresolved_duids=unresolved,
                returned=len(rows), paging_complete=True, partial=True, warning=NOTICE)
    if skipped:
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta["warning"] += f" Skipped {len(skipped)} records: " + ", ".join(skipped)
    if args.station:
        meta["station_duids_without_readings"] = missing
        if missing:
            meta["warning"] += " Station IDs without usable readings: " + ", ".join(missing)
    if age > timedelta(minutes=10):
        meta["warning"] = "Stale report, over 10 minutes old. Current conditions unknown. " + meta.get("warning", "")
    if clock - stamp > timedelta(days=9):
        meta["warning"] += " Generator list over nine days old. Classification may be outdated."
    if args.json:
        print(json.dumps(result_envelope(rows, meta), indent=2))
    else:
        print(f"AEMO NEM {start.isoformat()} (AEST), {matched}/{len(values)} valid readings matched")
        print(meta["warning"])
        if args.duid or args.station:
            for unit in rows:
                print(f"{unit['duid']} | {unit['signed_mw']} MW | {unit['mapping']}")
                for item in unit["candidates"]:
                    print(f"  {item['station']} | {item['region']} | {item['energy_source']}")
        else:
            print("Energy source | Units | Signed MW")
            for r in rows:
                print(f"{r['energy_source'] or r['mapping']} | {r['unit_count']} | {r['signed_mw']}")
            for key, ids in unresolved.items():
                if ids:
                    print(f"{key} IDs: {', '.join(ids)}")
        print(f"Generator list {stamp.isoformat()} from {GENERATORS}")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
