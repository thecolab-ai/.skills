#!/usr/bin/env python3
"""Read the ACT Legislative Assembly's published Bills List."""
import argparse
from datetime import datetime
import html
import io
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.parliament.act.gov.au"
URL = "https://" + HOST + "/parliamentary-business/in-the-chamber/bills/bills_list"
ZONE = "Australia/Sydney"
OWNER = "ACT Legislative Assembly"
LICENCE = "© ACT Legislative Assembly. CC BY-NC-ND 4.0 for covered content."
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
COLUMNS = {
    "Before the Assembly": ["PMB*++", "Introduced"],
    "Bills Passed": ["PMB*++", "Introduced", "Passed", "Act No", "LR"],
    "Inquired into by Committee": ["PMB*", "Introduced", "Date of Referral", "Report Presented"],
    "Agreement in Principle Negatived": ["PMB*++", "Introduced", "Date Negatived"],
    "Discharged/Withdrawn": ["PMB*++", "Introduced", "Date Discharged/ Withdrawn"],
}


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def source(page, today):
    if (page.count("</html>") != 1 or "Bills List&mdash;Eleventh Assembly</h1>" not in page
            or page.count("<table") != 1 or re.search(r"""rel=['"]next""", page)):
        raise ValueError("Unexpected Assembly page")
    table, = re.findall(r"<table\b.*?</table>", page, re.S)
    if re.search(r"<(?:s|strike|del|template)\b|hidden|display\s*:\s*none|line-through|<!--", table, re.I):
        raise ValueError("Unverified Bills List link")
    (number, printed), = re.findall(r"Bills List ([0-9]+)—([0-9]{1,2} [A-Za-z]+ [0-9]{4})<", html.unescape(table))
    stamp = datetime.strptime(printed, "%d %B %Y").date()
    link, = re.findall(r'href="([^"]+\.docx)"', table)
    stem = f"Report-Bills-List-{number}-{printed.replace(' ', '-')}"
    if stamp > today or not re.fullmatch(r"https://www\.parliament\.act\.gov\.au/__data/assets/word_doc/"
                                         r"[0-9]+/[0-9]+/" + re.escape(stem) + r"\.docx", link):
        raise ValueError("Conflicting Bills List date or link")
    return number, stamp, link


UNSAFE = {W + k for k in ("del", "delText", "ins", "strike", "dstrike", "vanish", "moveFrom")}


def text(node):
    if any(n.tag in UNSAFE
           for n in node.iter()):
        raise ValueError("Hidden or revised text")
    return " ".join("".join(n.text or "" for n in node.iter(W + "t")).split())


def record(row, section, notes, today):
    values = [text(c) for c in row.findall(W + "tc")]
    fields = COLUMNS[section]
    if len(values) != len(fields) + 1 or not re.search(r"\bBill\b", values[0]):
        raise ValueError("Unrecognised bill title or column count")
    title, markers, *dates = values
    if not re.fullmatch(r"(?:PMB|AB)?(?:\+\+)?\*?", markers):
        raise ValueError("Unexpected bill markers")
    references = [notes[n.get(W + "id")] for n in row.iter(W + "footnoteReference")]
    if not all(references):
        raise ValueError("Missing footnote")
    previous, info = None, {}
    for key, raw in zip(fields[1:], dates):
        if not raw and key in ("Report Presented", "Act No", "LR"):
            info[key] = None
        elif key == "Act No":
            if not re.fullmatch(r"A20[0-9]{2}-[0-9]+", raw):
                raise ValueError("Unknown Act number")
            info[key] = raw
        else:
            if not re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{2}", raw):
                raise ValueError("Unreadable date")
            day = datetime.strptime(raw, "%d-%m-%y").date()
            if day.year < 2024 or day > today or (previous and day < previous):
                raise ValueError("Inconsistent bill dates")
            info[key] = day.isoformat()
            previous = day
    return dict(section=section, title=title, markers=markers, fields=info, footnotes=references)


def parse(raw, number, stamp, today):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if sum(f.file_size for f in archive.infolist()) > 10_000_000 or len(set(archive.namelist())) != len(archive.namelist()):
            raise ValueError("Oversized or ambiguous document")
        header = text(ET.fromstring(archive.read("word/header2.xml")))
        report = f"BILLS LIST NO {number}—{stamp.strftime('%A')}, {stamp.day} {stamp.strftime('%B %Y')}"
        if not header.startswith(report) or "11th Assembly (2024-2028)" not in header:
            raise ValueError("Bills List document and index disagree")
        notes = {}
        if "word/footnotes.xml" in archive.namelist():
            notes = {n.get(W + "id"): text(n) for n in ET.fromstring(archive.read("word/footnotes.xml"))}
        doc = ET.fromstring(archive.read("word/document.xml"))
    tables = list(doc.iter(W + "tbl"))
    if len(tables) != len(COLUMNS):
        raise ValueError("Missing or unexpected Bills List tables")
    records, skipped, totals = [], [], {}
    for table, section in zip(tables, COLUMNS):
        rows = table.findall(W + "tr")
        if (len(rows) < 2 or [text(c) for c in rows[0].findall(W + "tc")] != [section, *COLUMNS[section]]
                or len(rows) != len(list(table.iter(W + "tr")))):
            raise ValueError("Changed bill headers or missing rows")
        totals[section] = len(rows) - 1
        for pos, row in enumerate(rows[1:], 1):
            try:
                records.append(record(row, section, notes, today))
            except (ValueError, KeyError) as exc:
                skipped.append(dict(section=section, row=pos, reason=str(exc)))
    if not records:
        raise ValueError("No verifiable bill rows")
    return records, skipped, totals


def listing(query):
    today = datetime.now(ZoneInfo(ZONE)).date()
    page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=700_000)
    number, stamp, link = source(page, today)
    time.sleep(20)  # Assembly robots.txt crawl delay.
    raw, _, final = nzfetch.fetch_bytes(link, allowed_hosts={HOST}, timeout=25, max_bytes=2_000_000)
    if final != link:
        raise ValueError("Unexpected report redirect")
    rows, skipped, totals = parse(raw, number, stamp, today)
    matches = [r for r in rows if query.casefold() in r["title"].casefold()]
    warnings = []
    if (today - stamp).days > 90:
        warnings.append("Report is over 90 days old. Current position unknown.")
    for r in rows:
        later = [k for k, v in r["fields"].items() if v and k != "Act No" and v > stamp.isoformat()]
        if later:
            warnings.append(f"{r['title']} has dates after the report date: {', '.join(later)}")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(report_number=number, document_url=link, time_zone=ZONE, query=query,
                total_rows=sum(totals.values()), by_section=totals, matches=len(matches),
                skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True,
                warnings=warnings, scope="Snapshot only. Bills can appear in several sections. Blank values are unknown.")
    if not matches:
        return error_envelope(6 if skipped else 2, "No readable title match in this report.", meta)
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="bill title substring")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not args.search.strip():
            raise InvalidInput("Enter a non-empty search term")
        return listing((args.search or "").strip())
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Canberra time zone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        code, message = 6, f"Cannot verify Bills List ({exc})"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(LICENCE, URL, "retrieved", m["retrieved_at"])
        print("Bills List", m["report_number"], m["latest_data"], m["document_url"])
        print(m["matches"], "matches of", m["total_rows"], "rows.", m["scope"])
        for warning in m["warnings"]:
            print("Warning:", warning)
        for skip in m["skipped"]:
            print("Partial, skipped", skip)
        for r in data["results"]:
            print(r["section"], r["title"], r["markers"], sep=" | ")
            print(" | ".join(f"{k}: {v or 'unknown'}" for k, v in r["fields"].items()))
            for note in r["footnotes"]:
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
