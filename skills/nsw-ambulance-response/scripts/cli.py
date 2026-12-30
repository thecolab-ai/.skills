#!/usr/bin/env python3
"""Read the latest quarter of BHI ambulance measures by priority."""
import html
import unicodedata
import argparse
import io
import json
import math
import re
import sys
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Bureau of Health Information"
HOST = "www.bhi.nsw.gov.au"
INDEX = "https://www.bhi.nsw.gov.au/downloadable-data"
OPTIONS = dict(timeout=30, allowed_hosts={HOST})
COLUMNS = ("reporting_period reporting_level entity_id entity_longname entity_shortname geographical_area "
           "measure_name reporting_category subcategory metric measure_value note_symbol note_text "
           "system_change_note additional_notes").split()
QUARTERS = {"Jan-Mar": 3, "Apr-Jun": 6, "Jul-Sep": 9, "Oct-Dec": 12}
MEASURES = {"Ambulance responses": "Number", "Median response time": "Minutes",
            "90th percentile response time": "Minutes"}
OVERALL = {"Ambulance responses": "Number", "Incidents per 1,000 people": "Number",
           "Responses within 10 minutes (CAT 1)": "%"}
WARNING = ("Historical quarterly results only. CAT 1 medians marked ** are for groups of SA3s. "
           "Read the notes before comparing. No live wait estimates.")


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


def link(page):
    links = re.findall(r'href="(https://www\.bhi\.nsw\.gov\.au/__data/assets/excel_doc/\d+/\d+/'
                       r'BHI_DATA_HQ_AMB_[A-Za-z0-9]+\.xlsx)">\s*<span class="title">Ambulance</span>', page)
    if len(links) != 1:
        raise ValueError("Missing or repeated quarterly ambulance workbook")
    return links[0]


def rows(archive, strings, number, period=None):
    path = f"xl/worksheets/sheet{number}.xml"
    if archive.getinfo(path).file_size > 55_000_000:
        raise ValueError("Oversized BHI worksheet")

    def read(cell):
        value = cell.findtext("{*}v")
        if cell.get("t") == "s" and value and value.isdecimal():
            return strings[int(value)].strip()
        if period and cell.get("t") == "e" and cell.get("r", "").startswith("K"):
            return None
        if cell.get("t", "n") != "n":
            raise ValueError("Unexpected worksheet cell type")
        return value

    with archive.open(path) as stream:
        last, index = 0, "0"
        for _, row in ET.iterparse(stream):
            if row.tag.endswith("}dimension"):
                last = int(re.search(r"\d+$", row.attrib["ref"])[0])
            if not row.tag.endswith("}row"):
                continue
            index = row.attrib["r"]
            if period and index != "1":
                if not len(row) or row[0].get("r") != "A" + index:
                    raise ValueError("Missing quarter column")
                if read(row[0]) != period:
                    row.clear()
                    continue
            values = {}
            for cell in row:
                address = cell.attrib["r"]
                if address[1:] != index or address[0] in values:
                    raise ValueError("Invalid column address")
                values[address[0]] = read(cell)
            yield values
            row.clear()
        if period and (not last or str(last) != index):
            raise ValueError("Truncated priority table")


def metadata(lines, today):
    if lines[1]["B"] != "Ambulance" or lines[0]["B"] != "Healthcare Quarterly":
        raise ValueError("Unexpected dataset")
    period = lines[2]["B"].split(" to ")[-1].replace("–", "-")
    quarter, year = period.split()
    published = datetime.strptime(lines[4]["E"], "Publication date: %d %B %Y").date()
    attrs = {row.get("D"): row.get("E") for row in lines if row.get("E")}
    stamp = datetime.strptime(attrs["Source"].split("as at ")[-1], "%d %B %Y").date()
    if (published > today or stamp > published
            or not 1 <= (stamp.year - int(year)) * 12 + stamp.month - QUARTERS[quarter] <= 3
            or attrs["Licence"] != "CC BY 4.0 (Bureau of Health Information)"):
        raise ValueError("Inconsistent or changed release")
    return dict(latest_data=period, published=published.isoformat(), source_as_at=attrs["Source"],
                licence=attrs["Licence"], warning=WARNING + (
                    " Old publication or extract. Current figures unknown."
                    if (today - published).days > 125 or (published - stamp).days > 100 else ""))


def extract(blob, today):
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        def xml(path):
            if archive.getinfo(path).file_size > 2_000_000:
                raise ValueError("Oversized workbook metadata")
            return ET.fromstring(archive.read(path))

        sheets = xml("xl/workbook.xml").findall("./{*}sheets/{*}sheet")
        if [sheets[i].get("name") for i in (0, 2, 5)] != ["Metadata", "Overall results", "Results by priority"]:
            raise ValueError("Unexpected workbook layout")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        info = metadata(list(rows(archive, strings, 1)), today)
        records = rows(archive, strings, 6, info["latest_data"])
        header = next(records, {})
        if list(header.values()) != COLUMNS or "".join(header) != "ABCDEFGHIJKLMNO":
            raise ValueError("Unexpected priority columns")
        overall = rows(archive, strings, 3, info["latest_data"])
        if list(next(overall, {}).values()) != COLUMNS:
            raise ValueError("Unexpected overall results columns")
        return collect(records, info["latest_data"], overall), info


def measurement(row, unit, *, decimal=False):
    if "".join(row) != "ABCDEFGHIJKLMNO" or row["J"] != unit:
        raise ValueError("Incomplete record or changed unit")
    value, symbol, note = row["K"], row["L"], row["M"]
    if value == "" and symbol and note:
        number = None
    elif (value and not symbol and not note
          and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?" if decimal else r"[0-9]+", value)):
        number = float(value) if decimal else int(value)
        if decimal and (not math.isfinite(number) or (unit == "%" and number > 100)):
            raise ValueError("Invalid overall measure")
    else:
        raise ValueError("Missing value or suppression reason")
    return dict(measure=row["G"], unit=unit, value=number, note_symbol=symbol or None,
                note_text=note or None, system_change=row["N"] or None, additional_notes=row["O"] or None)


def collect(records, period, overall=None):
    areas = {}
    seen = {}
    for row in records:
        if row["A"] != period:
            raise ValueError("Unexpected priority table")
        level, code, name = row["B"], row["C"], row["D"]
        identity = dict(area=name, id=code, level=level, region=row["F"])
        if (level not in ("NSW", "SA3") or not all(identity.values())
                or (level == "NSW") != (code == "NSW")):
            raise ValueError("Unexpected reporting area")
        stored, results = areas.setdefault(code, (dict(identity, skipped=[], overall=[]), []))
        if any(stored[k] != v for k, v in identity.items()):
            raise ValueError("Inconsistent reporting area")
        measure = row.get("G") or "unknown measure"
        priority = row.get("I") or "unknown category"
        match = re.fullmatch(r"CAT (1|2|3|4|5-9): (.+)", priority)
        # Count identifiable rows even if their values or notes are unreadable.
        if match and measure in MEASURES:
            keys = seen.setdefault(code, set())
            key = (measure, match[1])
            if key in keys:
                raise ValueError(f"Repeated measure for {code}")
            keys.add(key)
        try:
            if not match or measure not in MEASURES or row.get("H") != "Priority":
                raise ValueError("Changed category or measure")
            cat = match[1]
            grouped = level == "SA3" and cat == "1" and measure == "Median response time"
            if grouped != priority.endswith("**") or (grouped and not row.get("O")):
                raise ValueError("Missing or unexpected grouped result note")
            results.append(dict(priority=priority, grouped=grouped, **measurement(row, MEASURES[measure])))
        except ValueError:
            stored["skipped"].append(f"{name} | {priority} | {measure}")
    if "NSW" not in areas or len(areas) < 2:
        raise ValueError("Missing statewide or SA3 records")
    if not any(r["grouped"] for _, results in areas.values() for r in results):
        raise ValueError("No verifiable grouped CAT 1 medians")
    for code, (area, results) in areas.items():
        expected = {(m, c) for m in MEASURES for c in ("1", "2", "3", "4")}
        expected.add(("Ambulance responses", "5-9"))
        if code != "NSW":
            expected.remove(("90th percentile response time", "1"))
        keys = seen.get(code, set())
        if (not keys <= expected
                or len(results) + len(area["skipped"]) != len(expected)):
            raise ValueError(f"Incomplete or repeated measures for {code}")
        area["total"] = len(expected)
    if overall is not None:
        add_overall(areas, overall, period)
    return areas


def add_overall(areas, records, period):
    seen = set()
    for row in records:
        code, measure = row["C"], row["G"]
        if (row["A"] != period or row["H"] != "Total" or row["I"] or code not in areas
                or measure not in OVERALL or (code != "NSW" and OVERALL[measure] == "%")
                or (code, measure) in seen):
            raise ValueError("Unexpected overall results")
        seen.add((code, measure))
        area, _ = areas[code]
        if (row["B"], row["D"], row["F"]) != (area["level"], area["area"], area["region"]):
            raise ValueError("Inconsistent overall area")
        try:
            area["overall"].append(measurement(row, OVERALL[measure], decimal=measure != "Ambulance responses"))
        except ValueError:
            area["skipped"].append(f"{area['area']} | Overall | {measure}")
    if len(seen) != 2 * len(areas) + 1 or not any(a["overall"] for a, _ in areas.values()):
        raise ValueError("Incomplete overall results")


def download(url, limit):
    body, _, final = nzfetch.fetch_bytes(url, max_bytes=limit, **OPTIONS)
    if final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the BHI download")
    return body


def lookup(argv):
    url = INDEX
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        mode = parser.add_mutually_exclusive_group(required=True)
        mode.add_argument("--areas", action="store_true", help="list reporting areas")
        mode.add_argument("--area", help="NSW or exact SA3 name, ID or numeric code")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.area is not None and not plain(args.area):
            raise InputError("Supply a reporting name or ID from --areas")
        url = link(download(url, 1_000_000).decode("utf-8"))
        blob = download(url, 13_000_000)
        areas, info = extract(blob, datetime.now(ZoneInfo("Australia/Sydney")).date())
        meta = provenance(url, OWNER)
        meta.update(info, source_page=INDEX, paging_complete=True)
        if args.areas:
            results = [{k: a[k] for k in ("area", "id", "level", "region")} for a, _ in areas.values()]
        else:
            term = plain(args.area)
            matches = [(a, rows) for a, rows in areas.values()
                       if term in (plain(a["area"]), plain(a["id"]), plain(a["id"].removeprefix("SA3_")))]
            if len(matches) != 1:
                raise InputError("Choose one reporting name or ID from --areas")
            area, results = matches[0]
            if not results:
                raise ValueError("No readable priority measures for " + area["area"])
            meta.update(area, partial=bool(area["skipped"]), skipped_count=len(area["skipped"]))
        meta.setdefault("total", len(results))
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc),
                              provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ET.ParseError, OSError,
            RuntimeError, zlib.error, zipfile.BadZipFile) as exc:
        return error_envelope(6, f"Cannot verify BHI ambulance data: {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        print(OWNER, "| Healthcare Quarterly, Ambulance |", m["latest_data"], "| published", m["published"])
        print(m["source_as_at"], "|", m.get("area", "Areas"), "|", m["returned"], "rows")
        print(m["warning"])
        notes = {}
        if m.get("partial"):
            print("Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for r in m.get("overall", []) + data["results"]:
            if "area" in r:
                print(r["id"], r["area"], "|", r["region"])
                continue
            value = r["value"] if r["value"] is not None else f"{r['note_symbol']} {r['note_text']}"
            print(r.get("priority", "Overall"), "|", r["measure"], f"({r['unit']})", value)
            for key in ("system_change", "additional_notes"):
                if r[key]:
                    notes[r[key]] = None
        for note in notes:
            print(note)
        print(m["source_url"], "| retrieved", m["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
