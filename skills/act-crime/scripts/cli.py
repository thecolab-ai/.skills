#!/usr/bin/env python3
"""Read one report month from ACT Policing's offence statistics workbook."""
import argparse
import html
import unicodedata
import io
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://police.act.gov.au/crime-statistics"
OWNER = "ACT Policing"
OPTIONS = dict(timeout=15, max_bytes=1_000_000, allowed_hosts={"police.act.gov.au"})
NOTE = ("Counts by date reported. The published total includes other activities such as "
        "traffic infringement notices and road fatalities. It is not a crime total.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def download(page):
    links = re.findall(r'<a\b[^>]*href="(https://police\.act\.gov\.au/__data/assets/'
                       r'excel_doc/[\w./%-]+\.xlsx)"[^>]*>\s*Download monthly data\s*</a>', page, re.I)
    if len(links) != 1:
        raise ValueError("Expected one monthly spreadsheet link")
    return links[0]


def sheet(blob):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            if archive.getinfo(path).file_size > 3_000_000:
                raise ValueError("Oversized worksheet")
            return ET.fromstring(archive.read(path))

        first = xml("xl/workbook.xml").find("./{*}sheets/{*}sheet")
        if first is None or first.get("name") != "Offence Statistics":
            raise ValueError("Unexpected first worksheet")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        rows = []
        for row in xml("xl/worksheets/sheet1.xml").findall(".//{*}row"):
            values = {}
            for c in row.findall("{*}c"):
                value = c.findtext("{*}v")
                if value is None:
                    continue
                pos = re.fullmatch(r"([A-Z]+)(\d+)", c.attrib["r"])
                if not pos or pos[2] != row.attrib["r"] or pos[1] in values:
                    raise ValueError("Unexpected cell address")
                if c.get("t") == "s" and value.isdecimal():
                    value = strings[int(value)]
                elif c.get("t") == "e":
                    value = ""  # An Excel error is not a reported zero.
                elif c.get("t", "n") != "n":
                    raise ValueError("Unexpected cell type")
                values[pos[1]] = value.strip()
            if values:
                rows.append(values)
    return rows


def parse(rows, today, area, month):
    tables = {}
    dates = set()
    periods = None
    labels = None
    skipped = []
    i = 0
    while i < len(rows):
        heading = re.fullmatch(r"Table (\d+): (.+) - Offences and other activities", rows[i]["A"])
        if not heading or int(heading[1]) != len(tables) + 1 or heading[2].casefold() in tables:
            raise ValueError("Missing or repeated area table")
        name = heading[2]
        stamp = datetime.strptime(rows[i+1]["A"].split(" as at ")[-1], "%d %B %Y").date()
        dates.add(stamp)
        if rows[i+2]["B"] != "Date reported":
            raise ValueError("Expected report months")
        months = {col: datetime.strptime(v, "%b%y").strftime("%Y-%m") for col, v in rows[i+3].items()}
        if not months or "A" in months or len(set(months.values())) != len(months):
            raise ValueError("Invalid month labels")
        ordered = sorted(months.values())
        if periods is None:
            periods = ordered
            start, end = [datetime.strptime(v, "%Y-%m") for v in (periods[0], periods[-1])]
            if (end.year - start.year) * 12 + end.month - start.month + 1 != len(periods):
                raise ValueError("Gap in monthly series")
        if periods != ordered:
            raise ValueError("Inconsistent month coverage")
        target = month or periods[-1]
        if target not in periods:
            raise InputError(f"Month unavailable. Use YYYY-MM from {periods[0]} to {periods[-1]}.")
        column = next(k for k, v in months.items() if v == target)
        i += 4
        counts = {}
        seen = set()
        while i < len(rows) and rows[i]["A"] != "Total":
            label = rows[i]["A"]
            if not label or label in seen or set(rows[i]) - {"A", *months}:
                raise ValueError("Unexpected or duplicate offence row")
            seen.add(label)
            value = rows[i].get(column, "")
            if value.isdecimal():
                counts[label] = int(value)
            else:
                skipped.append(f"{name} | {target} | {label}")
            i += 1
        if labels is None:
            labels = seen
        if labels != seen or not {"Assault", "Burglary", "Traffic infringement notices",
                                  "Road Fatality"} <= labels:
            raise ValueError("Inconsistent activity labels")
        if not counts or not rows[i][column].isdecimal():
            raise ValueError("Missing counts or published total")
        total = int(rows[i][column])
        subtotal = sum(counts.values())
        if subtotal > total or (len(counts) == len(labels) and subtotal != total):
            raise ValueError("Counts differ from published total")
        tables[name.casefold()] = dict(area=name, counts=counts, published_total=total)
        i += 1
    if len(dates) != 1 or not {"act", "other areas"} <= tables.keys():
        raise ValueError("Inconsistent release dates or missing reporting areas")
    stamp = dates.pop()
    end = datetime.strptime(periods[-1], "%Y-%m")
    if (stamp > today or
            not 1 <= (stamp.year - end.year) * 12 + stamp.month - end.month <= 2):
        raise ValueError("Future or inconsistent ACT release")
    districts = [v for k, v in tables.items() if k != "act"]
    if sum(v["published_total"] for v in districts) != tables["act"]["published_total"]:
        raise ValueError("Area totals differ from ACT total")
    # A missing district cell can account for at most that district's
    # unverified remainder. Never add an inferred count to the results.
    act = tables["act"]
    groups = [({label}, count) for label, count in act["counts"].items()]
    missing = labels - act["counts"].keys()
    if missing:
        # Check the combined remainder without assigning it to any activity.
        groups.append((missing, act["published_total"] - sum(act["counts"].values())))
    for activities, total in groups:
        known = sum(v["counts"][label] for v in districts for label in activities if label in v["counts"])
        capacity = sum(v["published_total"] - sum(v["counts"].values())
                       for v in districts if not activities.issubset(v["counts"]))
        if not known <= total <= known + capacity:
            raise ValueError("Area breakdown differs from ACT totals")
    names = [entry["area"] for entry in tables.values()]
    matches = [row for row in tables.values() if plain(row["area"]) == plain(area)]
    if not matches:
        raise InputError("Choose an area from " + ", ".join(names))
    note = NOTE + (" Release is over 62 days old." if (today - stamp).days > 62 else "")
    if skipped:
        note += " Some counts could not be verified. Published totals include omitted categories."
    return matches, dict(areas=names, as_at=stamp.isoformat(), month=target, latest_data=periods[-1],
                          first_month=periods[0], note=note, partial=bool(skipped),
                          skipped_count=len(skipped), skipped=skipped)


def lookup(argv):
    url = INDEX
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("--area", default="ACT", help="published district name (default ACT)")
        parser.add_argument("--month", help="YYYY-MM (default latest)")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.month is not None:
            args.month = re.sub(r"[\u2010-\u2015\u2212]", "-", args.month)
        if not plain(args.area) or (args.month is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args.month)):
            raise InputError("Supply a non-empty area and a month in YYYY-MM format")
        url = download(nzfetch.fetch_text(url, **OPTIONS))
        blob, _, final = nzfetch.fetch_bytes(url, **OPTIONS)
        if urlsplit(final).path.rstrip("/") != urlsplit(url).path:
            raise ValueError("Redirect changed the linked monthly workbook")
        rows, info = parse(sheet(blob), datetime.now(ZoneInfo("Australia/Sydney")).date(),
                          args.area.strip(), args.month)
        meta = provenance(url, OWNER)
        meta.update(info, source_page=INDEX, total=len(rows), returned=len(rows), categories=len(rows[0]["counts"]),
                    paging_complete=True)
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, IndexError, ET.ParseError, OSError, RuntimeError,
            zlib.error, zipfile.BadZipFile) as exc:
        return error_envelope(6, f"Cannot verify ACT monthly data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        for row in data["results"]:
            print(f"{OWNER} | {row['area']} | {m['month']} | as at {m['as_at']} | {m['categories']} categories")
            for label, count in row["counts"].items():
                print(f"{label}: {count}")
            print("Published total:", row["published_total"], "|", m["note"])
        if m["partial"]:
            print("Skipped", m["skipped_count"], *m["skipped"])
        print("Areas:", ", ".join(m["areas"]))
        print(m["source_url"], "| retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
