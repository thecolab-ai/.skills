#!/usr/bin/env python3
"""Read NSW Housing Register counts by zone or historical median waits by district."""
import html
import unicodedata
import argparse
from datetime import datetime, timezone
from calendar import monthrange
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from html import unescape
import io
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "dcj.nsw.gov.au"
PAGE = "https://dcj.nsw.gov.au/about-us/families-and-communities-statistics/social-housing-waiting-list-data.html"
OWNER = "NSW Department of Communities and Justice"
LICENCE = "CC BY 4.0"
CREDIT = ("© State of New South Wales (Department of Communities and Justice). "
          "HOMES/EDW. Fields selected and reformatted. "
          "https://dcj.nsw.gov.au/statements/copyright-and-disclaimer.html")
ZONES = "zones"
MEDIANS = "medians"
LABELS = {ZONES: "Social housing applicant households on the NSW Housing Register by Allocation Zone as at ",
          MEDIANS: "Median waiting time by district"}
NOTICE = {ZONES: ("Waiting households. Suspended applications excluded. <5 is suppressed, NP not provided, "
                  "blank unknown. Full table has a separate NSW row."),
          MEDIANS: ("Months waited by households housed in the previous 12 months. "
                    "Historical medians only. No forecast. Full table has a separate NSW row.")}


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


def clean(text):
    return " ".join(text.split())


def locate(html, mode, period=None):
    if re.search(r"""<(?:a|link)\b[^>]*\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?:\s|["'])|next(?=[\s>]))""", html, re.I):
        raise ValueError("Unexpected pagination in source page")
    if not html.rstrip().lower().endswith("</html>"):
        raise ValueError("Incomplete housing catalogue")
    candidates = []
    archived = []
    if period:
        month = datetime.strptime(period, "%Y-%m")
        end = month.replace(day=monthrange(month.year, month.month)[1])
        wanted = end.strftime("%d %B %Y" if mode == ZONES else "%B %Y")
    for path, text in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.S):
        label = clean(unescape(re.sub(r"<[^>]*>", "", text)))
        if label.startswith(LABELS[mode]):
            candidates.append((path, label[len(LABELS[mode]):].lstrip("- ")))
        elif period and path.endswith(".xlsx"):
            # Older zone and district archives share month-only link text.
            filename = path.rsplit("/", 1)[-1].lower()
            zone_file = "by-allocation-zone" in filename
            if mode == ZONES and zone_file and label == end.strftime("%B %Y"):
                archived.append((path, wanted))
            elif label == wanted and not (mode == MEDIANS and zone_file):
                archived.append((path, label))
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous latest workbook link")
    if period and candidates[0][1] != wanted:
        if len(archived) != 1:
            raise ValueError("Cannot verify a unique workbook for the requested period")
        candidates = archived
    path, label = candidates[0]
    if not re.fullmatch(r"/content/dam/dcj/[\w./-]+\.xlsx", path) or ".." in path:
        raise ValueError("Changed workbook location")
    return urljoin(PAGE, path), label


def worksheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as book:
        if len(set(book.namelist())) != len(book.namelist()) or sum(
                part.file_size for part in book.infolist()) > 3000000:
            raise ValueError("Duplicate or oversized workbook parts")
        workbook = ET.fromstring(book.read("xl/workbook.xml"))
        if len(workbook.findall(".//{*}sheet")) != 1:
            raise ValueError("Unexpected worksheet count")
        shared = ET.fromstring(book.read("xl/sharedStrings.xml"))
        strings = [clean("".join(si.itertext())) for si in shared.findall("{*}si")]
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    rows = {}
    for row in sheet.findall(".//{*}row"):
        index = int(row.attrib["r"])
        if index in rows or not 1 <= index <= 1_048_576:
            raise ValueError("Invalid row index")
        cells = {}
        for cell in row.findall("{*}c"):
            col = cell.attrib["r"].removesuffix(str(index))
            if not re.fullmatch("[A-E]", col) or col in cells or cell.find("{*}f") is not None:
                cells["invalid"] = col
                continue
            value = cell.findtext("{*}v")
            if cell.get("t") == "s" and value and value.isdecimal():
                if len(value) > 9 or int(value) >= len(strings):
                    cells["invalid"] = col
                    continue
                value = strings[int(value)]
            elif cell.get("t", "n") != "n":
                cells["invalid"] = col
                continue
            if value:
                cells[col] = value
        rows[index] = cells
    return {i: rows[i] for i in sorted(rows) if rows[i]}


def count(value):
    if value in ("<5", None):
        return value
    if not value or not value.isdecimal():
        raise ValueError("Unexpected household count")
    return int(value)


def zones(rows, date_label, skipped):
    if rows[1] != {"A": LABELS[ZONES] + date_label} or rows[2] != dict(
            zip("ABCDE", ("AZ", "Allocation Zone", "Priority", "General", "TOTAL"))):
        raise ValueError("Unexpected zone heading or date")
    notes = rows.pop(max(rows))
    text = notes["A"].lower()
    if "invalid" in notes or not all(word in text for word in ("excludes suspended", "less than 5", "np = not provided")):
        raise ValueError("Changed suppression or coverage notes")
    output = {}
    last = max(rows)
    if rows[last].get("A") != "NSW":
        raise ValueError("Missing statewide row")
    codes = Counter(row.get("A") for i, row in rows.items() if 2 < i < last)
    previous = 2
    for i, row in rows.items():
        if i <= 2:
            continue
        if i != previous + 1:
            raise ValueError("Gap in allocation zone rows")
        previous = i
        code = row.get("A", "")
        name = "NSW" if code == "NSW" else row.get("B")
        try:
            if ("invalid" in row or not name or codes[code] > 1
                    or (i != last and not re.fullmatch("[A-Z]+[0-9]+", code))):
                raise ValueError("Invalid zone")
            priority, general = count(row.get("C")), count(row.get("D"))
            total = "NP" if row.get("E") == "NP" else count(row.get("E"))
            # Older zone tables include blank rows with a code and name,
            # and can suppress the total itself. Never derive a hidden count.
            if (priority is None and general is None) != (total is None) or (i == last and total is None):
                raise ValueError("Missing categories or total")
            if "<5" in (priority, general) and total not in ("NP", "<5"):
                raise ValueError("Changed suppression pattern")
            if total == "<5" and ("<5" not in (priority, general)
                                  or any(isinstance(v, int) and v >= 5 for v in (priority, general))):
                raise ValueError("Conflicting suppressed total")
            if all(isinstance(n, int) for n in (priority, general, total)) and priority + general != total:
                raise ValueError("Conflicting household counts")
        except ValueError:
            skipped.append(f"row {i} {code} {name or 'unknown'}")
            continue
        output[code] = dict(code=code, zone=name, priority=priority, general=general, total=total)
    return list(output.values())


def medians(rows, date_label, skipped):
    if rows.pop(1) != {"A": "Median waiting time by DCJ district (rolling 12 months)"}:
        raise ValueError("Unexpected median period")
    groups = {}
    active = None
    for i, row in rows.items():
        name, raw = row.get("A", ""), row.get("B", "")
        title = re.fullmatch(r"Median time - (priority|general) applicants", name)
        if title:
            active = title[1]
            if active in groups or raw != "as at " + date_label or set(row) != {"A", "B"}:
                raise ValueError("Repeated category or mismatched quarter")
            groups[active] = {}
            previous = i
            continue
        if active is None or "NSW" in groups[active]:
            raise ValueError("Missing median heading or misplaced statewide row")
        if i != previous + 1:
            raise ValueError("Gap in district rows")
        previous = i
        values = groups[active]
        if name in values:
            values[name] = None
            continue
        if not name:
            skipped.append(f"row {i} {active} {name or 'unknown'}")
            continue
        values[name] = None
        if set(row) == {"A", "B"} and re.fullmatch(r"\d{1,6}(?:\.\d+)?", raw):
            # Earlier workbooks store more digits than their one-decimal Excel display.
            values[name] = float(Decimal(raw).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
    priority, general = groups["priority"], groups["general"]
    if "NSW" not in priority or "NSW" not in general:
        raise ValueError("Incomplete district coverage")
    output = []
    for name in priority | general:
        if priority.get(name) is None or general.get(name) is None:
            skipped.append(name)
        else:
            output.append(dict(district=name, priority=priority[name], general=general[name]))
    return output


def parse(body, mode, label, skipped=None):
    if skipped is None:
        skipped = []
    rows = worksheet(body)
    footer_row = rows.pop(max(rows))
    if set(footer_row) != {"A"}:
        raise ValueError("Changed report footer")
    footer = footer_row["A"]
    match = re.fullmatch(r"Data Source: HOMES/EDW as at (.+)\.", footer)
    if not match:
        raise ValueError("Missing report date footer")
    date_label = match[1]
    period = datetime.strptime(date_label, "%d %B %Y").date()
    if period.day != monthrange(period.year, period.month)[1] or (mode == MEDIANS and period.month % 3):
        raise ValueError("Unexpected reporting period end")
    if label != (date_label if mode == ZONES else period.strftime("%B %Y")):
        raise ValueError("Page and worksheet dates disagree")
    records = (zones if mode == ZONES else medians)(rows, date_label, skipped)
    if not any(r.get("code", r.get("district")) != "NSW" for r in records):
        raise ValueError("Report lacks regional records")
    return records, period


def search_text(text):
    return re.sub(r"\s*/\s*", "/", plain(text)).replace(" & ", " and ")


def lookup(args, meta):
    term = search_text(args.match)
    if args.period is not None and not re.fullmatch(r"[1-9]\d{3}-(?:0[1-9]|1[0-2])", args.period):
        raise InputError("Supply the reporting month as YYYY-MM")
    if args.match is not None and not term:
        raise InputError("Supply a nonblank search term")
    mode = args.report
    body, _, final = nzfetch.fetch_bytes(PAGE, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
    if final != PAGE:
        raise ValueError("Unexpected housing catalogue redirect")
    page = body.decode("utf-8")
    url, label = locate(page, mode, args.period)
    meta.update(source_url=url, catalogue_url=PAGE)
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=500000)
    canonical = url.replace(f"https://{HOST}/content/dam/dcj/dcj-website/documents/",
                            f"https://{HOST}/documents/", 1)
    if final not in (url, canonical):
        raise ValueError("Unexpected housing workbook redirect")
    now = datetime.now(ZoneInfo("Australia/Sydney"))
    skipped = []
    try:
        rows, period = parse(body, mode, label, skipped)
    finally:
        if skipped:
            meta.update(skipped=len(skipped), skipped_records=skipped, paging_complete=False)
    age = (now.date() - period).days
    if age < 0:
        raise ValueError("Future report")
    stale = age > (75 if mode == ZONES else 150)
    selected = []
    for row in rows:
        name = search_text(row.get("zone") or row.get("district"))
        if (term in name or term in name.replace("/", " ")
                or (mode == ZONES and plain(row["code"]) == term.replace(" ", ""))):
            selected.append(row)
    meta.update(report=mode, units="households" if mode == ZONES else "months",
                as_at=period.isoformat(), retrieved_at=now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                timezone=now.tzinfo.key, matched=len(selected), total=len(rows) + len(skipped), paging_complete=not skipped,
                credit=CREDIT, stale=stale, notice=("Older snapshot. " if stale else "") + NOTICE[mode])
    if skipped:
        meta["notice"] += f" Skipped {len(skipped)} records: " + ", ".join(skipped)
        if not selected:
            raise ValueError("Cannot verify the selection in an incomplete report")
    if not selected:
        raise InputError("No matching allocation zone or district in this report")
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("report", choices=LABELS)
    parser.add_argument("--period", help="reporting month YYYY-MM, default latest")
    parser.add_argument("--match", help="zone or district name fragment, or exact zone code")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        payload = lookup(parser.parse_args(argv), meta)
    except InputError as exc:
        payload = error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        payload = error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        payload = error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError) as exc:
        payload = error_envelope(6, f"Cannot verify housing workbook: {exc}", meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(meta["notice"], "As at", meta["as_at"])
        print(f"{meta['matched']}/{meta['total']} rows | {meta['units']}")
        print(CREDIT, LICENCE)
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
        for r in payload["results"]:
            print(" | ".join(f"{k} {v if v is not None else 'unknown'}" for k, v in r.items()))
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
