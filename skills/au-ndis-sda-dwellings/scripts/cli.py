#!/usr/bin/env python3
"""Read the latest NDIA SDA dwelling counts, one snapshot at a time."""
import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta
import html
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "dataresearch.ndis.gov.au"
ROOT = "https://" + HOST
PAGE = ROOT + "/reports-and-analyses/specialist-disability-accommodation-sda-data"
OWNER = "National Disability Insurance Agency"
LICENCE = "© National Disability Insurance Scheme Agency 2013. Grouped extract, CC BY 4.0 with exceptions."
BASE = "RprtDt State SA4Rgn SA3Rgn RmtnsDsc DsnCtgry BldngTyp MxRsdnts".split()
HEADERS = {
    "enrolled": BASE + "SDATyp DwlgnAgeBnd EnrlmntYr EnrldLastQtr DwellingCnt".split(),
    "pipeline": BASE + "EntrdPplnYear NewLastQtr Dwellings".split(),
}
FILTERS = {"state": 1, "sa4": 2, "sa3": 3, "design": 5, "building": 6}
NOTE = ("Dwellings, not residents or vacancies. SA3 and SA4 use 2016 boundaries. "
        "Building labels can disagree with maximum residents. Do not infer capacity. "
        "Provider-reported pipeline can be incomplete, overlap enrolments or never proceed. "
        "Never add these releases. No independent source total.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message="Changed SDA data"):
    if not ok:
        raise ValueError(message)


def read(url, limit):
    body, _, final = nzfetch.fetch_bytes(url, timeout=30, max_bytes=limit, allowed_hosts={HOST})
    require(final.startswith(ROOT + "/"))
    return body


def quarter(day):
    return (day.month, day.day) in {(3, 31), (6, 30), (9, 30), (12, 31)}


def release(page, kind, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and not re.search(r'rel=["\x27]next', page))
    _, tail = page.split('<h3 id="dwelling-datasets">SDA Dwellings</h3>')
    section = " ".join(html.unescape(tail.split("</ul>", 1)[0]).split())
    stamp, = re.findall(r"Data current as at ([^<]+)</p>", section)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    require(quarter(day) and 0 <= (today-day).days <= 183, "Invalid or stale report date")
    name = "Enrolled" if kind == "enrolled" else "Future"
    (path, size, unit), = re.findall(r'<a href="(/media/\d+/download\?attachment)"[^>]*>' + name +
                                    r' SDA dwellings data</a> \((?:CSV|XLSX) ([0-9.]+) ?(KB|MB)\)', section)
    return day, ROOT + path, float(size) * (1024 if unit == "KB" else 1048576)


def workbook(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(len(z.namelist()) == len(set(z.namelist())) < 100 and
                sum(f.file_size for f in z.infolist()) < 30000000)

        def xml(path):
            return ET.fromstring(z.read("xl/" + path + ".xml"))

        book = xml("workbook")
        sheet, = book.findall("{*}sheets/{*}sheet")
        require(sheet.get("state", "visible") == "visible" and
                book.find("{*}workbookPr").get("date1904", "0") in ("0", "false"))
        rel = sheet.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]
        target, = [v.get("Target") for v in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
                   if v.get("Id") == rel]
        require(target == "worksheets/sheet1.xml")
        strings = ["".join(el.itertext()) for el in xml("sharedStrings")]
        grid = xml("worksheets/sheet1")
        rows = grid.findall("{*}sheetData/{*}row")
        require(grid.find("{*}dimension").get("ref") == f"A1:K{len(rows)}")
        require(not any(c.get("hidden") in ("1", "true") for c in grid.findall("{*}cols/{*}col")))
        for n, row in enumerate(rows, 1):
            values = []
            require(row.get("r") == str(n))
            try:
                require(row.get("hidden", "0") in ("0", "false"))
                for c in row.findall("{*}c"):
                    require(c.get("r") == f"{chr(65+len(values))}{n}" and c.find("{*}f") is None)
                    value = c.findtext("{*}v", "")
                    if c.get("t") == "s":
                        require(value.isdecimal())
                        value = strings[int(value)]
                    else:
                        require(c.get("t", "n") == "n")
                        if not values:
                            value = (date(1899, 12, 30) + timedelta(days=int(value))).strftime("%d%b%Y")
                    values.append(value)
            except (ValueError, IndexError, OverflowError):
                values = []
            yield values


def extract(raw, kind, day, filters):
    if raw.startswith(b"PK"):
        records = workbook(raw)
    else:
        require(raw.endswith(b"\n"), "Unterminated CSV")
        records = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    require(next(records, None) == HEADERS[kind], "Changed dwelling columns")
    stamp = day.strftime("%d%b%Y")
    valid, skipped = [], []
    total = 0
    older = False
    for line, row in enumerate(records, 2):
        if not row or row[0] != stamp:
            try:
                observed = datetime.strptime(row[0], "%d%b%Y").date()
            except (ValueError, IndexError):
                skipped.append(line)
                continue
            require(quarter(observed) and observed < day)
            older = True
            continue
        require(not older, "Non-contiguous snapshot")
        total += 1
        if (len(row) != len(HEADERS[kind]) or not all(v.strip() and v.isprintable() and "\ufffd" not in v
                                                     for v in row[1:7])
                or any(v.casefold() in {"total", "all", "grand total"} for v in row[1:7])
                or not re.fullmatch(r"[1-9][0-9]{0,8}", row[-1])):
            skipped.append(line)
            continue
        valid.append((line, row))
    # Earlier quarters following this one mark the end of the current snapshot.
    require(older and valid, "Incomplete multi-quarter release")
    counts = Counter(tuple(row[:-1]) for _, row in valid)
    groups = Counter()
    matched = 0
    for line, row in valid:
        if counts[tuple(row[:-1])] > 1:
            skipped.append(line)
            continue
        if all(row[FILTERS[k]].strip().casefold() == v.casefold() for k, v in filters.items()):
            groups[(row[1], row[5], row[6])] += int(row[-1])
            matched += 1
    require(any(n == 1 for n in counts.values()), "No verifiable records")
    results = [dict(state=s, design=d, building=b, dwellings=count) for (s, d, b), count in sorted(groups.items())]
    return results, dict(total=total, dwellings=sum(groups.values()), returned=len(results), matched_rows=matched,
                         partial=bool(skipped), skipped_count=len(skipped), first_skipped_rows=sorted(skipped)[:20],
                         paging_complete=True)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", metavar="enrolled|pipeline", choices=HEADERS)
    for k in FILTERS:
        parser.add_argument("--" + k, help="Exact published label")
    parser.add_argument("--json", action="store_true")
    meta = provenance(PAGE, OWNER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        filters = {k: getattr(args, k).strip() for k in FILTERS if getattr(args, k) is not None}
        if any(not v or not v.isprintable() for v in filters.values()):
            raise Invalid("Enter nonempty SDA labels")
        today = datetime.now(ZoneInfo("Australia/Sydney")).date()
        day, url, size = release(read(PAGE, 2000000).decode(), args.kind, today)
        meta.update(source_url=url, latest_data=day.isoformat())
        raw = read(url, 16000000)
        require(abs(len(raw)-size) <= size * 0.03, "Unexpected file size")
        rows, info = extract(raw, args.kind, day, filters)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(info, kind=args.kind, filters=filters, index_url=PAGE, note=NOTE)
        if not rows:
            meta["dwellings"] = None
            return error_envelope(2, "No readable group matches these labels. Count unknown.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, csv.Error, ET.ParseError,
            zipfile.BadZipFile, zlib.error, RuntimeError, EOFError):
        return error_envelope(6, "Stale, incomplete or changed SDA release", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], m["source_url"], m.get("first_skipped_rows", []), file=sys.stderr)
    else:
        print(m["licence"], m["source_url"], "Report", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["note"])
        print(m["filters"], m["dwellings"], m["kind"], "dwellings from", m["matched_rows"], "of", m["total"], "rows",
              "in", m["returned"], "groups")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], "first row numbers", m["first_skipped_rows"])
        for r in doc["results"]:
            print(*r.values(), sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
