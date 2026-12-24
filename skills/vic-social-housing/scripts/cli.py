#!/usr/bin/env python3
"""Read the latest Victorian Housing Register counts for limited research use."""
import unicodedata
import argparse
import html
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Homes Victoria, State of Victoria"
HOST = "www.homes.vic.gov.au"
URL = "https://www.homes.vic.gov.au/applications-victorian-housing-register-vhr"
LICENCE = "State of Victoria copyright. Limited copying under the Copyright Act 1968 only."
NETWORK = dict(allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
PREFERENCE_NOTE = ("New applications only. Up to five unranked location preferences per application. "
                   "Do not compare these counts with application numbers. < 5 means suppressed (0–4). "
                   "Keep any printed area asterisks, their meaning is unknown.")
BEDROOMS = ["1 bedroom", "2 bedrooms", "3 bedrooms", "4+ bedrooms"]


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def number(value):
    if not re.fullmatch(r"[1-9]\d{0,2}(?:,\d{3})*|0|[1-9]\d*", value):
        raise ValueError("unrecognised application count")
    return int(value.replace(",", ""))


def applications(page):
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("incomplete register page")
    empty_page.no_next_page(page)
    results = []
    stamp = None
    for kind in ("new", "transfer"):
        title = f"<h3>Applications by type — {kind} applications only</h3>"
        _, tail = page.split(title)
        table = re.match(r"\s*<table\b[^>]*>(.*?)</table>", tail, re.S)
        if not table or table[1].count("<tr") != 4 or table[1].count("</tr>") != 4:
            raise ValueError("missing application table")
        rows = []
        for row in re.findall(r"<tr>(.*?)</tr>", table[1], re.S):
            cells = [clean(x) for x in re.findall(r"<td>(.*?)</td>", row, re.S)]
            if len(cells) != row.count("<td") or " ".join(" ".join(cells).split()) != clean(row):
                raise ValueError("application columns changed")
            rows.append(cells)
        if ([r[0] for r in rows] != ["", "Priority", "Register of interest", "Total"]
                or len(rows[0]) < 2 or any(len(r) != len(rows[0]) for r in rows)):
            raise ValueError("application labels or row widths changed")
        dates = [datetime.strptime(s, "%b-%y").date() for s in rows[0][1:]]
        if dates != sorted(set(dates)) or any(d.month % 3 for d in dates) or stamp and dates[-1] != stamp:
            raise ValueError("missing or inconsistent quarters")
        stamp = dates[-1]
        a, b, total = [number(r[-1]) for r in rows[1:]]
        if a + b != total:
            raise ValueError("application breakdown disagrees with total")
        results.append(dict(application_type=kind, priority_access=a, register_of_interest=b, total=total))
    return stamp, results


def workbook_url(page):
    urls = [x or y or z for x, y, z in re.findall(
        r'''<a\b[^>]*?\shref=(?:"([^"]+)"|'([^']+)'|([^\s>]+))''', page, re.I)
        if (x or y or z).lower().endswith(".xlsx")]
    link, = urls
    if not re.fullmatch(r"/sites/default/files/20\d\d-\d\d/VHR%20location%20preferences[\w.%+-]*\.xlsx", link):
        raise ValueError("unrecognised location preferences file")
    return urljoin(URL, link)


def sheet(body):
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if len(set(z.namelist())) != len(z.namelist()) or sum(m.file_size for m in z.infolist()) > 10_000_000:
            raise ValueError("unexpected workbook size or members")
        if [x for x in z.namelist() if re.fullmatch(r"xl/worksheets/[^/]+\.xml", x)] != ["xl/worksheets/sheet1.xml"]:
            raise ValueError("expected one preferences worksheet")
        strings = ["".join(t.text or "" for t in s.findall(".//{*}t")).strip()
                   for s in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        rows = {}
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(".//{*}row"):
            i = int(row.attrib["r"])
            if i in rows:
                raise ValueError("duplicate worksheet row")
            cells = {}
            for c in row.findall("{*}c"):
                value = c.findtext("{*}v")
                if value is None and not len(c):
                    continue
                ref = c.attrib["r"]
                if (not value or not re.fullmatch(f"[A-N]{i}", ref) or ref[0] in cells
                        or c.get("t", "n") not in {"s", "n"} or c.find("{*}f") is not None):
                    raise ValueError("missing, duplicate or unrecognised preference cell")
                if c.get("t") == "s":
                    value = strings[number(value)]
                cells[ref[0]] = value
            if cells:
                rows[i] = cells
    return rows


def check_total(values, total):
    """Check possible bounds without replacing suppressed values."""
    low = sum(v for v in values if isinstance(v, int))
    high = low + values.count("< 5") * 4
    if (total == "< 5" and low > 4) or (isinstance(total, int) and not low <= total <= high):
        raise ValueError("inconsistent preference counts")


def preferences(rows, stamp):
    title = rows[1]["A"]
    if (not title.startswith("VHR location preferences") or not title.endswith(stamp.strftime(" at %B %Y"))
            or rows[6]["A"] != "New applications only. Does not include transfer applications."
            or "< 5" not in rows[4]["A"] or "0-4" not in rows[4]["A"]):
        raise ValueError("location period, application type or suppression changed")
    headers = {"C": "VHR Waiting List Areas", "D": "Priority Access Applicant Location Preferences",
               "I": "Register of Interest Applicant Location Preferences", "N": "Total Applicant Location Preferences"}
    headers.update(H="Total " + headers["D"], M="Total " + headers["I"])
    labels = dict(zip("ABCDEFGIJKL", ["Division", "Area", "Broadband"] + BEDROOMS * 2, strict=True))
    if any(rows[8][k] != v for k, v in headers.items()) or rows[9] != labels:
        raise ValueError("location or bedroom columns changed")
    last = max(rows)
    if last < 11 or rows[last].get("A") != "Total" or "C" in rows[last] or last != len(rows) + 1 or 7 in rows:
        raise ValueError("missing location records or footer")
    out = {}
    columns = {key: [] for key in "DEFGHIJKLMN"}
    for i in range(10, last + 1):
        row = rows[i]
        counts = {k: row[k] if row[k] == "< 5" else number(row[k]) for k in columns}
        for keys, total in (("DEFG", "H"), ("IJKL", "M"), ("HM", "N")):
            check_total([counts[k] for k in keys], counts[total])
        if i == last:
            for k, values in columns.items():
                check_total(values, counts[k])
            break
        for k in columns:
            columns[k].append(counts[k])
        label = row["C"]
        key = label.rstrip("*").strip().casefold()
        if not key or key in out:
            raise ValueError("missing or duplicate waiting list area")
        item = dict(waiting_list_area=label, total=counts["N"])
        for category, cols in (("priority_access", "DEFGH"), ("register_of_interest", "IJKLM")):
            item[category] = dict(zip(BEDROOMS + ["total"], [counts[k] for k in cols], strict=True))
        out[key] = item
    return out


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--area", help="exact preferred waiting list area, omit trailing asterisks")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        if args.area is not None and not plain(args.area):
            raise InvalidInput("supply a waiting list area name")
        today = datetime.now(ZoneInfo("Australia/Melbourne")).date()
        page = nzfetch.fetch_text(URL, **NETWORK, same_page=True)
        stamp, rows = applications(page)
        period = stamp.strftime("%Y-%m")
        months = (today.year - stamp.year) * 12 + today.month - stamp.month
        if months < 1:
            raise ValueError("unfinished application quarter")
        meta.update(latest_data=period, unit="applications on the register", geography="Victoria",
                    warning="Snapshot of approved applications. Neither wait times nor new lodgements in the quarter.")
        if args.area:
            url = workbook_url(page)
            body, _, final = nzfetch.fetch_bytes(url, **NETWORK, same_page=True)
            if final != url:
                raise ValueError("unexpected workbook redirect")
            meta = provenance(url, OWNER, licence=LICENCE, latest_data=period)
            areas = preferences(sheet(body), stamp)
            key = plain(args.area)
            rows = [item for name, item in areas.items() if plain(name) == key]
            if not rows:
                raise InvalidInput("unknown waiting list area, use its exact workbook name without asterisks")
            meta.update(page_url=URL, unit="location preferences", application_type="new",
                        areas_checked=len(areas), warning=PREFERENCE_NOTE)
        meta.update(stale=months > 4, total=len(rows), returned=len(rows), paging_complete=True)
        if meta["stale"]:
            meta["warning"] = "Older quarterly snapshot. " + meta["warning"]
        return result_envelope(rows, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "missing Australia/Melbourne zone data", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, zipfile.BadZipFile,
            RuntimeError, EOFError, zlib.error, ET.ParseError) as exc:
        return error_envelope(6, f"Cannot verify housing figures: {exc}", meta)


def main(argv):
    data = lookup(argv)
    print(json.dumps(data, ensure_ascii=False))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
