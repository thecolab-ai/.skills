#!/usr/bin/env python3
"""Read regional New Zealand Schools Attendance Survey term data from Figure.NZ."""
import argparse
from collections import Counter
import csv
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import time
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

URL = "https://figure.nz/table/aA9sVAqNXF9YCW5j"
OWNER = "Ministry of Education via Figure.NZ"
LICENCE = "CC BY 4.0 (filtered and grouped)"
NOTE = ("Participating schools only. Regular attendance means over 90% of the term. Half-day percentages "
        "measure time. Coverage changes and figures can round. Area Outside Region is labelled Chatham "
        "Islands by Figure.NZ. Use the region code for scope. More recent releases may exist.")
HEADER = "Year,Term,Region,Region Code,Measure,Unit,Value,Value Unit,Value Label,Null Reason".split(",")
BANDS = ["Students Attending " + level for level in (
    "more than 90%", "more than 80% up to 90%", "more than 70% up to 80%", "70% or less")]
HALVES = ["Present Half-Days", "Justified Absence Half-Days", "Unjustified Absence Half-Days"]
METRICS = {(s, "Number"): "Number of students" for s in ["Total Students", *BANDS]}
METRICS.update({(s, "Percentage"): "% of students" for s in BANDS})
METRICS.update({(s, "Percentage"): "% of student half-days" for s in HALVES})


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(s):
    return "".join(c for c in plain(s) if c.isalnum())


def region_names(region, code):
    names = {fold(region), fold(code)}
    if region == "New Zealand":
        names.add("nz")
    elif code.endswith(" Region") and code != "Area Outside Region":
        names.update((fold(region + " Region"), fold(code.removesuffix(" Region"))))
    return names


def release(page, today):
    if ('data-csv="/table/aA9sVAqNXF9YCW5j/download"' not in page or "</html>" not in page
            or '"slug": "cc-by-4.0"' not in page
            or "<li>Sheet: Regional Council</li>" not in page):
        raise ValueError("Unrecognised regional dataset")
    (year, term), = re.findall(r"<p>New Zealand Schools Attendance Survey: Regular attendance (20\d\d) \(Term ([1-4]) update\)</p>", page)
    count, = re.findall(r"<li>Provided: ([0-9,]+) data points</li>", page)
    label, = re.findall(r"Dataset originally released on:</h4>\s*<p>\s*([A-Za-z]+ 20\d\d)\s*</p>", page)
    published = datetime.strptime(label, "%B %Y").date()
    if published > today or int(year) > published.year:
        raise ValueError("Future release")
    return published.strftime("%Y-%m"), (int(year), int(term)), int(count.replace(",", ""))


def table(body, latest, count, skipped=None):
    if skipped is None:
        skipped = []
    reader = csv.reader(io.StringIO(body.lstrip("\ufeff")), strict=True)
    if next(reader, None) != HEADER:
        raise ValueError("Unexpected columns or encoding")
    try:
        rows = list(reader)
    except csv.Error:
        # A stray quote can swallow later rows. Recover only if the release
        # count independently confirms one record per physical line.
        lines = body.splitlines()[1:]
        if len(lines) != count:
            raise
        rows = []
        for line in lines:
            try:
                rows.append(next(csv.reader([line], strict=True)))
            except csv.Error:
                rows.append([])
    if len(rows) != count or (rows and len(rows[-1]) < len(HEADER) and not body.endswith(("\n", "\r"))):
        raise ValueError("Incomplete download")
    if not rows:
        return {}, {}
    # Each region/code pair repeats for every metric. A single typo must
    # neither create a new region nor determine the code for the whole file.
    pairs = Counter((r[2], r[3]) for r in rows if len(r) == len(HEADER))
    periods, codes, lines = {}, {}, {}
    duplicates = 0
    for line, row in enumerate(rows, 2):
        if len(row) != len(HEADER) or any("�" in field for field in row):
            skipped.append(dict(row=line, reason="Damaged CSV record"))
            continue
        y, t, region, code, measure, unit, value, kind, label, reason = row
        if not re.fullmatch("20[0-9]{2}", y) or t not in ("1", "2", "3", "4"):
            skipped.append(dict(row=line, reason="Invalid school term"))
            continue
        if not fold(region) or not fold(code) or pairs[region, code] == 1:
            skipped.append(dict(row=line, reason="Unverified region or code"))
            continue
        if codes.setdefault(region, code) != code:
            raise ValueError("Inconsistent region code")
        period = int(y), int(t)
        series = periods.setdefault(period, {}).setdefault(region, {})
        key = measure, unit
        if METRICS.get(key) != label or kind != unit.lower():
            skipped.append(dict(row=line, reason="Unrecognised measure or units"))
            continue
        identity = period, region, key
        if identity in lines:
            duplicates += 1
            if key in series:
                skipped.append(dict(row=lines[identity], reason="Duplicate observation"))
                del series[key]
            skipped.append(dict(row=line, reason="Duplicate observation"))
            continue
        lines[identity] = line
        amount = None
        if not reason:
            if unit == "Number" and re.fullmatch("[0-9]{1,9}", value):
                amount = int(value)
            if unit == "Percentage" and re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]+)?", value) and float(value) <= 100:
                amount = float(value)
        series[key] = dict(measure=measure, unit=label, value=amount,
                           unknown_reason=reason or ("unreadable value" if amount is None else None))
    if (not periods or max(periods) != latest or codes.get("New Zealand") != "Total New Zealand"
            or len(codes) != len(set(codes.values()))):
        raise ValueError("Incomplete download or term mismatch")
    if len(periods) != (latest[0] - min(periods)[0]) * 4 + latest[1] - min(periods)[1] + 1:
        raise ValueError("Missing school term")
    # A bad observation may leave a hole in the grid, but only confirmed
    # duplicate identities can account for extra records beyond the grid.
    expected = len(periods) * len(codes) * len(METRICS)
    if not count - duplicates <= expected <= count or {k for _, _, k in lines} != METRICS.keys():
        raise ValueError("Changed regional coverage or measure set")
    for groups in periods.values():
        if groups.keys() != codes.keys():
            raise ValueError("Incomplete regional measures")
        for series in groups.values():
            for key in METRICS.keys() - series.keys():
                series[key] = dict(measure=key[0], unit=METRICS[key], value=None,
                                   unknown_reason="Missing or invalid observation")
    return periods, codes


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--region", help="full region name or code, default all")
    parser.add_argument("--year", type=int)
    parser.add_argument("--term", type=int, choices=range(1, 5))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if (args.year is None) != (args.term is None) or args.region is not None and not fold(args.region):
            raise Invalid("Supply year and term together and a non-empty region if filtering")
        opts = dict(allowed_hosts=["figure.nz"], timeout=15, max_bytes=2000000)
        body, _, final = nzfetch.fetch_bytes(URL, **opts)
        if final != URL:
            raise ValueError("Unexpected attendance table redirect")
        page = body.decode("utf-8")
        stamp, latest, count = release(page, datetime.now(NZ).date())
        time.sleep(5)  # Figure.NZ robots.txt crawl delay
        download = URL + "/download"
        body, _, final = nzfetch.fetch_bytes(download, **opts)
        if final != download:
            raise ValueError("Unexpected attendance CSV redirect")
        skipped = []
        periods, codes = table(body.decode("utf-8", errors="replace"), latest, count, skipped)
        selected = latest if args.year is None else (args.year, args.term)
        if not periods and selected != latest:
            raise ValueError("Empty release cannot verify the requested term")
        if periods and selected not in periods:
            raise Invalid(f"Unavailable term. Dataset spans {min(periods)} through {latest} (year, term).")
        rows, unknown = [], []
        for region, code in codes.items():
            if args.region and fold(args.region) not in region_names(region, code):
                continue
            values = [periods[selected][region][k] for k in METRICS]
            unknown.extend(f"{region}: {r['measure']} ({r['unit']})" for r in values if r["value"] is None)
            rows.append(dict(region=region, region_code=code, measures=values))
        if periods and not rows:
            if skipped:
                raise ValueError("Cannot verify region in incomplete release")
            raise Invalid("Unknown region. Choose from " + ", ".join(codes))
        if rows and len(unknown) == len(rows) * len(METRICS):
            raise ValueError("No verifiable measurements for selection")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(year=selected[0], term=selected[1], latest_year=latest[0], latest_term=latest[1],
                    latest_data_kind="dataset release month", timezone="Pacific/Auckland", download=download,
                    total=len(codes), returned=len(rows), source_points=count, paging_complete=True,
                    unknown=unknown, unknown_count=len(unknown), partial=bool(unknown or skipped), notice=NOTE,
                    skipped=skipped, skipped_count=len(skipped))
        if not periods:
            meta.update(partial=True, notice=NOTE + " No attendance measures listed. Attendance unknown.")
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, csv.Error) as exc:
        return error_envelope(6, f"Could not verify attendance data ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, meta["year"], "term", meta["term"], "|", meta["returned"], "of", meta["total"], "areas")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial. Unknown observations:", meta["unknown_count"])
            if meta["skipped"]:
                print("Skipped CSV rows", meta["skipped_count"], [s["row"] for s in meta["skipped"]])
        for row in data["results"]:
            print(row["region"], "|", row["region_code"])
            for r in row["measures"]:
                print(" ", r["measure"], r["unit"], r["value"] if r["value"] is not None else r["unknown_reason"])
        print(URL, "released", meta["latest_data"], "retrieved", meta["retrieved_at"])
        print(LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
