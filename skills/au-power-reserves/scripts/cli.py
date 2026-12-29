#!/usr/bin/env python3
"""Read the latest AEMO NEM short-term PASA forecast from NEMWeb."""
import argparse
import csv
import html
import io
import json
import math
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

INDEX = "https://nemweb.com.au/Reports/Current/Short_Term_PASA_Reports/"
PUBLISHER = "Australian Energy Market Operator (AEMO)"
LICENCE = "AEMO Material may be used for any purpose with accurate attribution to AEMO and the material."
REGIONS = ("NSW1", "QLD1", "SA1", "TAS1", "VIC1")
AEST = timezone(timedelta(hours=10))
FETCH = dict(timeout=18, allowed_hosts={"nemweb.com.au"}, max_bytes=3_000_000)
REPORT = re.compile(r"/Reports/CURRENT/Short_Term_PASA_Reports/PUBLIC_STPASA_(\d{12})_(\d{16})\.zip", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def region_id(text):
    name = plain(text).replace(" ", "").upper()
    aliases = {"NEWSOUTHWALES": "NSW1", "ACT": "NSW1", "AUSTRALIANCAPITALTERRITORY": "NSW1",
               "QUEENSLAND": "QLD1", "SOUTHAUSTRALIA": "SA1", "TASMANIA": "TAS1", "VICTORIA": "VIC1"}
    return aliases.get(name, name + "1" if name + "1" in REGIONS else name)


def number(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("Non-finite measurement")
    return result


def optional_number(record, field, invalid):
    if not record.get(field):
        return None
    try:
        return number(record[field])
    except ValueError:
        invalid[field] = invalid.get(field, 0) + 1
        return None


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
        raise ValueError("Incomplete short-term PASA directory")
    links = re.findall(r'<a\s+href="([^"]+)"', html, re.I)
    if len(links) != len(re.findall(r"<a\b", html, re.I)) or re.search(
            r"""<link\b[^>]*\brel\s*=\s*(?:["'][^"'<>]*?)?\b(?:next|prev|previous)\b""", html, re.I):
        raise ValueError("Unrecognised link or pagination in AEMO directory")
    reports = []
    for path in links:
        if path.upper() in ("/REPORTS/CURRENT", "/REPORTS/CURRENT/SHORT_TERM_PASA_REPORTS/DUPLICATE"):
            continue
        match = REPORT.fullmatch(path)
        if not match:
            raise ValueError("Unexpected link or pagination in short-term PASA directory")
        reports.append((*match.groups(), path))
    if not reports:
        raise ValueError("No AEMO short-term PASA reports listed")
    stamp, serial, path = max(reports)
    end = datetime.strptime(stamp, "%Y%m%d%H%M").replace(tzinfo=AEST)
    if end.minute:
        raise ValueError("Invalid run timestamp")
    return "https://nemweb.com.au" + path, end, serial


def unpack(body, url):
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files = archive.infolist()
        name = url.rsplit("/", 1)[1][:-4] + ".CSV"
        if len(files) != 1 or files[0].filename != name or files[0].file_size > 20_000_000:
            raise ValueError("Expected one matching ST PASA CSV up to 20 MB")
        return archive.read(files[0]).decode("utf-8-sig")


STEP = timedelta(minutes=30)
WARNING = ("ST PASA forecast only. A modelled LOR condition is not a declaration or an outage. "
           "Coverage starts after the near-term pre-dispatch period. All intervals end in fixed AEST.")
FORMAT = "%Y/%m/%d %H:%M:%S"


def parse(text, run, serial, skipped, invalid):
    reader = csv.reader(io.StringIO(text), strict=True)
    head = next(reader, [])
    if head[:5] != ["C", "NEMP.WORLD", "STPASA", "AEMO", "PUBLIC"] or len(head) < 8 or head[7] != serial:
        raise ValueError("Wrong PASA report or serial")
    issued = datetime.strptime(head[5] + " " + head[6], FORMAT).replace(tzinfo=AEST)
    if not run <= issued < run + timedelta(hours=1):
        raise ValueError("Wrong issue time")
    header, rows = None, {}
    unkeyed = 0
    required = {"INTERVAL_DATETIME", "REGIONID", "RUN_DATETIME", "RUNTYPE", "LORCONDITION",
                "SURPLUSRESERVE", "CALCULATEDLOR1LEVEL", "CALCULATEDLOR2LEVEL"}
    for count, row in enumerate(reader, 2):
        if row == ["C", "END OF REPORT", str(count)]:
            if next(reader, None) is not None:
                raise ValueError("Trailing report data")
            break
        if len(row) < 4 or row[0] not in ("D", "I") or row[1] != "STPASA":
            raise ValueError("Malformed PASA record")
        if row[2] != "REGIONSOLUTION":
            continue
        if row[3] != "7":
            raise ValueError("Check region report version")
        if row[0] == "I":
            if header is not None or len(row[4:]) != len(set(row[4:])):
                raise ValueError("Duplicate header or column")
            header = row[4:]
            if not required.issubset(header):
                raise ValueError("Missing region columns")
            continue
        if not header:
            raise ValueError("No region header")
        rec = dict(zip(header, row[4:]))
        if len(header) == len(row) - 4 and (rec["RUN_DATETIME"] != run.strftime(FORMAT) or rec["RUNTYPE"] != "LOR"):
            raise ValueError("Mixed run or run type")
        region = rec.get("REGIONID")
        stamp = rec.get("INTERVAL_DATETIME", "")
        try:
            end = datetime.strptime(stamp, FORMAT).replace(tzinfo=AEST)
            if region not in REGIONS:
                raise ValueError("Unknown region")
        except ValueError:
            skipped.append(f"{region or 'unknown region'} {stamp} (row {count})")
            unkeyed += 1
            continue
        if (end, region) in rows:
            raise ValueError("Duplicate region interval")
        try:
            if len(header) != len(row) - 4 or rec["LORCONDITION"] not in ("0", "1", "2", "3"):
                raise ValueError("Wrong column count or unknown code")
            reserve, level1, level2 = (number(rec[k]) for k in (
                "SURPLUSRESERVE", "CALCULATEDLOR1LEVEL", "CALCULATEDLOR2LEVEL"))
            if min(level1, level2) < 0:
                raise ValueError("Invalid LOR level")
            demand = {f"demand_poe{n}_mw": optional_number(rec, f"DEMAND{n}", invalid)
                      for n in (10, 50, 90)}
        except ValueError:
            # Keep the slot so a bad measurement cannot shift trading days.
            rows[end, region] = None
            skipped.append(f"{region} {end.isoformat()} (row {count})")
            continue
        rows[end, region] = dict(region=region, interval_end=end.isoformat(), surplus_reserve_mw=reserve,
                                 lor_condition=int(rec["LORCONDITION"]), calculated_lor1_mw=level1,
                                 calculated_lor2_mw=level2, **demand)
    else:
        raise ValueError("Missing or incorrect footer count")
    if count == 3 and header:
        return issued, []
    if not rows or len(rows) + unkeyed != 6 * 48 * len(REGIONS):
        raise ValueError("Expected six trading days across five regions")
    first = min(rows)[0]
    if (first.hour, first.minute, first.second) != (4, 30, 0) or not run < first < run + timedelta(days=2):
        raise ValueError("Check PASA horizon")
    ordered = []
    for i in range(6 * 48):
        for region in REGIONS:
            key = first + i * STEP, region
            if key not in rows:
                unkeyed -= 1
                if unkeyed < 0:
                    raise ValueError("Incomplete coverage")
            elif rows[key] is not None:
                ordered.append(dict(rows[key], day=i // 48 + 1))
    return issued, ordered


def select(records, args):
    matches = [r for r in records if (args.region is None or r["region"] == args.region)
               and (args.day is None or r["day"] == args.day)]
    if args.day is not None:
        return matches
    groups = {}
    for row in matches:
        groups.setdefault((row["day"], row["region"]), []).append(row)
    summary = []
    for group in groups.values():
        low = min(group, key=lambda row: row["surplus_reserve_mw"])
        flagged = sum(row["lor_condition"] != 0 for row in group)
        summary.append(dict(low, nonzero_lor_intervals_in_day=flagged, valid_intervals_in_day=len(group)))
    return summary


def now():
    return datetime.now(AEST)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", type=region_id, choices=REGIONS,
                        help="NEM ID, state name or abbreviation (default all)")
    parser.add_argument("--day", type=int, choices=range(1, 7), help="All intervals for trading day 1 to 6")
    parser.add_argument("--json", action="store_true")
    url = INDEX

    def fail(code, message, retry=None):
        if "--json" in argv:
            meta = provenance(url, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
        else:
            print(f"au-power-reserves: {message} ({url})", file=sys.stderr)
        return code

    try:
        args = parser.parse_args(argv)
        url, run, serial = latest(download(INDEX).decode("utf-8-sig"))
        skipped, invalid = [], {}
        body = download(url)
        issued, records = parse(unpack(body, url), run, serial, skipped, invalid)
        age = now() - issued
        if age < -timedelta(minutes=5):
            return fail(5, f"Future ST PASA forecast issued {issued.isoformat()}")
    except InputError as exc:
        return fail(2, str(exc))
    except nzfetch.Blocked as exc:
        return fail(4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        return fail(5, f"network error: {exc}", exc.retry_after)
    except (ValueError, OverflowError, KeyError, csv.Error, zipfile.BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        return fail(6, f"Invalid AEMO report: {exc}")

    meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=issued.isoformat())
    selected = select(records, args)
    mode = "all intervals for selected day" if args.day else "daily minimum reserve per region"
    meta.update(first_end=records[0]["interval_end"] if records else None,
                last_end=records[-1]["interval_end"] if records else None,
                run=run.isoformat(), total=len(records), returned=len(selected), mode=mode,
                complete=bool(records) and not skipped, paging_complete=True, warning=WARNING)
    if invalid:
        meta.update(complete=False, invalid_fields=invalid)
        counts = ", ".join(f"{key} ({n})" for key, n in invalid.items())
        meta["warning"] += f" Invalid optional values shown as unknown: {counts}."
    if skipped:
        if not selected:
            return fail(6, "No usable intervals for this selection. " + ", ".join(skipped))
        if not args.day:
            meta["warning"] += " Daily minima and LOR counts cover valid intervals only."
        meta.update(skipped_count=len(skipped), skipped=skipped)
        meta["warning"] += f" Partial coverage. Skipped {len(skipped)} records: " + ", ".join(skipped)
    if not records:
        meta["warning"] += " No intervals listed. Reserve levels unknown."
    if age > timedelta(minutes=90):
        meta["warning"] = "Stale report, over 90 minutes old. Current conditions unknown. " + meta.get("warning", "")
    if args.json:
        print(json.dumps(result_envelope(selected, meta), ensure_ascii=False))
    else:
        print("AEMO ST PASA issued", issued.isoformat(), "| run", meta["run"], "|", mode)
        if records:
            print(len(selected), "rows from", len(records), "region intervals", meta["first_end"], "to", meta["last_end"])
        print(meta["warning"])
        print("Day | End | Region | Reserve MW | LOR code | LOR1 MW | LOR2 MW | Demand POE 10/50/90% MW" +
              ("" if args.day else " | Day intervals with nonzero LOR | Valid intervals"))
        for r in selected:
            extra = [] if args.day else [r["nonzero_lor_intervals_in_day"], r["valid_intervals_in_day"]]
            demand = [r[f"demand_poe{n}_mw"] for n in (10, 50, 90)]
            print(r["day"], r["interval_end"], r["region"], r["surplus_reserve_mw"],
                  r["lor_condition"], r["calculated_lor1_mw"], r["calculated_lor2_mw"],
                  "/".join("unknown" if v is None else str(v) for v in demand), *extra, sep=" | ")
        print(f"Retrieved {meta['retrieved_at']} from {url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
