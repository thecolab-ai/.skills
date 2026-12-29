#!/usr/bin/env python3
"""Read survey respondents’ perceptions of safety from Table 6A.23."""
import argparse
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import unicodedata
from xml.etree import ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

URL = "https://www.pc.gov.au/ongoing/report-on-government-services/justice/police-services/"
OWNER = "Productivity Commission"
CREDIT = "Source: based on Productivity Commission data. CC BY 4.0 for Commission material."
OPTIONS = dict(timeout=20, max_bytes=4_000_000, allowed_hosts={"www.pc.gov.au", "assets.pc.gov.au"})
STATES = "NSW VIC QLD WA SA TAS ACT NT".split()
NOTE = ("National Survey of Community Satisfaction with Policing. Subject to sampling error. "
        "Do not compare across jurisdictions or years, or derive a national average. "
        "Survey perceptions only. The Commission flags incomplete data for this period.")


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


STATE_NAMES = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD",
    "western australia": "WA", "south australia": "SA", "tasmania": "TAS",
    "australian capital territory": "ACT", "northern territory": "NT",
}


def state_code(value):
    name = plain(value)
    return STATE_NAMES.get(name, name.upper())


def financial_year(value):
    match = re.fullmatch(r"(20[0-9]{2})[ /]([0-9]{2}|20[0-9]{2})", plain(value))
    if not match or not str(int(match[1]) + 1).endswith(match[2]):
        raise InputError("Use a financial year such as 2023-24")
    return f"{match[1]}-{match[2][-2:]}"


def download(url):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **OPTIONS)
    if final != url:
        raise ValueError("Unexpected report redirect")
    return body


def worksheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        def xml(path):
            if z.getinfo(path).file_size > 4_000_000:
                raise ValueError("Oversized workbook component")
            return ET.fromstring(z.read(path))

        book = xml("xl/workbook.xml")
        targets = {r.attrib["Id"]: r.attrib["Target"] for r in xml("xl/_rels/workbook.xml.rels")}
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t"))
                   for s in xml("xl/sharedStrings.xml")]
        sheet, = [s for s in book.findall(".//{*}sheet") if s.get("name") == "Table 6A.23"]
        rid, = [v for k, v in sheet.items() if k.endswith("}id")]
        rows = []
        for line in xml("xl/" + targets[rid]).findall(".//{*}row"):
            row = {}
            for cell in line.findall("{*}c"):
                value = cell.findtext("{*}v")
                if not value:  # Both an absent <v> and <v/> are blank cells.
                    continue
                column = re.fullmatch(r"([A-Z]+)\d+", cell.attrib["r"])[1]
                if cell.get("t") == "s" and value.isdecimal():
                    value = strings[int(value)]
                elif cell.get("t", "n") not in ("n", "e"):
                    raise ValueError("Unexpected response cell")
                if column in row:
                    raise ValueError("Duplicate column")
                row[column] = " ".join(value.split())
            if row:
                rows.append(row)
        return rows


def release(page, today):
    label, = re.findall(r"PART C, SECTION 6: (?:LATEST UPDATE|RELEASED ON) (\d{1,2} [A-Z]+ \d{4})</p>", page)
    released = datetime.strptime(label, "%d %B %Y").date()
    if released > today:
        raise ValueError("Future Report on Government Services")
    link, = set(re.findall(r'href="(https://assets\.pc\.gov\.au/\d{4}-\d{2}/rogs-'
                           rf'{released.year}(?:[0-9][0-9])?-partc-section6-police-services-data-tables(?:_\d+)?\.xlsx)[?"]', page))
    return released, link, (today - released).days > 550


PAIRS = ("M N", "O P", "Q R", "S T", "U V", "W X", "Y Z", "AA AB")
QUESTIONS = {
    ("At home alone", "During the night"),
    ("Walking alone in your neighbourhood", "During the day"),
    ("Walking alone in your neighbourhood", "During the night"),
    ("On public transport", "During the night"),
}
ANSWERS = ("Total safe", "Total unsafe", "Neither", "Not applicable")


def percent(value):
    if re.fullmatch(r"\d+(?:\.\d+)?", value):
        raw = float(value)
        if 0 <= raw <= 100 and abs(round(raw, 1) - raw) < 1e-8:
            return round(raw, 1)
    return None


def parse(rows, state, report_year, selected=None):
    title, header, period, *body = rows
    year = f"{report_year-2}-{(report_year-1)%100:02d}"
    if (title["A"] != "Table 6A.23" or not title["K"].startswith("Perceptions of safety")
            or header["L"] != "Unit" or period["A"] != year):
        raise ValueError("Unexpected safety survey table or period")
    columns = {header[k].upper(): (k, m) for k, m in (pair.split() for pair in PAIRS)}
    if set(columns) != set(STATES) or any(m in header for _, m in columns.values()):
        raise ValueError("Changed jurisdiction or confidence interval columns")
    col, margin = columns[state]
    notes = {row["A"]: row["C"] for row in body if re.fullmatch(r"\([a-e]\)", row.get("A", ""))}
    if (not body[-1].get("E", "").startswith("ANZPAA") or len(notes) != 5
            or "95%" not in notes["(e)"] or "not comparable" not in notes["(c)"]
            or not any("not complete for the current reporting period" in row.get("C", "") for row in body)):
        raise ValueError("Missing or changed survey notes")
    # Each year repeats all four questions. Never substitute another year's cells.
    sections = {year: []}
    for row in body:
        if row.get("C", "").startswith("na Not available"):
            break
        if "A" in row:
            start = report_year - 2 - len(sections)
            if row["A"] != f"{start}-{(start+1)%100:02d}":
                raise ValueError("Unexpected survey year")
            sections[row["A"]] = []
        else:
            sections[next(reversed(sections))].append(row)
    else:
        raise ValueError("Missing survey legend")
    if selected is not None:
        if selected not in sections:
            raise InputError("Choose financial year " + ", ".join(sections))
        year = selected
    blocks = {}
    setting = question = None
    for row in sections[year]:
        if "B" in row:
            setting, question = row["B"], None
        elif "C" in row:
            question = (setting, row["C"])
            if question not in QUESTIONS or question in blocks:
                raise ValueError("Unknown or repeated safety question")
            blocks[question] = {}
        elif row.get("L") != "Index":
            label = row["D"].split(" (")[0]
            unit = "no." if label == "Sample size" else "%"
            if row["L"] != unit or label in blocks[question]:
                raise ValueError("Changed units or repeated response category")
            blocks[question][label] = row
    if set(blocks) != QUESTIONS:
        raise ValueError("Missing survey questions")
    results = []
    for (setting, time), entries in blocks.items():
        if set(entries) != {*ANSWERS, "Sample size"}:
            raise ValueError("Changed response categories")
        sample = entries["Sample size"].get(col, "")
        for response in ANSWERS:
            unknown = {}
            n = int(sample) if re.fullmatch(r"[1-9][0-9]{0,8}", sample) else None
            if n is None:
                unknown["sample_size"] = sample or "missing"
            row = entries[response]
            raw = row.get(col, "")
            estimate = percent(raw)
            if estimate is None:
                unknown["percent"] = raw or "missing"
            ci = None
            if response != "Not applicable":
                raw = row.get(margin, "")
                ci = percent(raw)
                if ci is None:
                    unknown["margin_95_pp"] = raw or "missing"
            elif row.get(margin):
                raise ValueError("Changed interval coverage")
            results.append(dict(setting=setting, time=time, response=response, percent=estimate,
                                margin_95_pp=ci, sample_size=n, unknown=unknown))
    if not any(r["percent"] is not None for r in results):
        raise ValueError("No verifiable survey percentages")
    return year, results, notes


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("state", type=state_code, choices=STATES)
    parser.add_argument("--year", help="financial year YYYY-YY, default latest")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        selected = financial_year(args.year) if args.year is not None else None
        page = download(URL).decode("utf-8")
        release_date, link, old = release(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        rows = worksheet(download(link))
        year, results, notes = parse(rows, args.state, release_date.year, selected)
        skipped = []
        for r in results:
            for field in r["unknown"]:
                # The sample is one source cell shared by four response rows.
                label = "Sample size" if field == "sample_size" else f"{r['response']} {field}"
                name = f"{r['setting']} | {r['time']} | {label}"
                if name not in skipped:
                    skipped.append(name)
        meta = provenance(URL, OWNER, licence=CREDIT, latest_data=rows[2]["A"])
        meta.update(workbook=link, section_updated=release_date.isoformat(), state=args.state, table="6A.23",
                    notes=notes, warning=NOTE + (" Report over 550 days old." if old else ""), total=len(results), returned=len(results), paging_complete=True,
                    financial_year=year, skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), source_complete=False)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", provenance(URL, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            OverflowError, StopIteration, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError) as exc:
        return error_envelope(6, f"Cannot verify Report on Government Services safety survey: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(CREDIT, meta["workbook"], "section updated", meta["section_updated"], "retrieved", meta["retrieved_at"])
        print(meta["state"], meta["financial_year"], "Table 6A.23", meta["total"], "rows.", meta["warning"])
        if meta["partial"]:
            print("Skipped", meta["skipped_count"], "unknown cells", *meta["skipped"], sep=" | ")
        print("Setting | Time | Response | Percent | 95% margin (± percentage points) | Sample size")
        for r in data["results"]:
            print(r["setting"], r["time"], r["response"], r["percent"] if r["percent"] is not None else "unknown",
                  r["margin_95_pp"] if r["margin_95_pp"] is not None else "unreported", r["sample_size"] if r["sample_size"] is not None else "unknown",
                  sep=" | ")
        for label, note in meta["notes"].items():
            print(label, note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
