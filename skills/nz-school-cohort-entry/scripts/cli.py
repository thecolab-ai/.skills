#!/usr/bin/env python3
"""Read the Ministry's new entrant cohort entry table for a school year."""
import argparse
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.education.govt.nz"
ASSETS = "web-assets.education.govt.nz"
URL = ("https://www.education.govt.nz/education-professionals/schools-year-0-13/"
       "enrolment/how-change-cohort-entry-new-entrants-primary-school")
OWNER = "Ministry of Education"
RIGHTS = "Crown copyright, CC BY-NC 4.0. Dates extracted and reformatted."
NOTE = ("For schools using cohort entry only. Term 1 begins on the school's opening day within the range. "
        "School policy and individual start dates unknown. NZ calendar dates (Pacific/Auckland).")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
HEAD = ["Term", "Start of term date", "Mid-term start date", "End of term date"]


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.links = []
        self.href = None

    def handle_starttag(self, tag, attrs):
        if tag in "area base br col embed hr img input link meta param source track wbr".split():
            return
        attrs = dict(attrs)
        hidden = (tag in {"s", "strike", "del", "noscript"} or "hidden" in attrs
                  or (attrs.get("aria-hidden") or "").lower() == "true"
                  or re.search(r"line-through|display\s*:\s*none|visibility\s*:\s*hidden",
                               attrs.get("style") or "", re.I))
        self.stack.append((tag, bool(hidden)))
        if tag == "a":
            self.href = attrs.get("href") or ""
            self.parts = []
            self.hidden = False

    def handle_data(self, data):
        if self.href is not None:
            self.parts.append(data)
            if data.strip() and any(hidden for _, hidden in self.stack):
                self.hidden = True

    def handle_endtag(self, tag):
        if tag == "a" and self.href is not None:
            self.links.append((self.href, " ".join("".join(self.parts).split()), self.hidden))
            self.href = None
        for i in reversed(range(len(self.stack))):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def download(page, year, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    require("</html>" in page and not re.search(r"""rel=['"]next""", page), "Incomplete index")
    stamp, = re.findall(r"Last updated:\s*</span>([^<]+)</span>", page)
    modified = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    require(modified <= today, "Future index date")
    files = {}
    links = Links()
    links.feed(page)
    links.close()
    for href, title, hidden in links.links:
        if "cohort entry dates" not in title.lower():
            continue
        period = re.fullmatch(r"Terms, holidays and cohort entry dates (\d{4})[-–](\d{4})", title)
        require(period and int(period[2]) == int(period[1]) + 1 and
                re.fullmatch(r"https://web-assets\.education\.govt\.nz/s3fs-public/[\w%./-]+\.docx"
                             r"(?:\?VersionId=[\w.-]+)?", href) and
                not hidden,
                "Unexpected cohort entry link")
        for value in map(int, period.groups()):
            require(value not in files, "Ambiguous cohort entry link")
            files[value] = href
    require(files, "Missing cohort entry documents")
    if year not in files:
        raise Invalid("No document listed for this year. Listed years: " + ", ".join(map(str, sorted(files))))
    return files[year], modified.isoformat()


def text(node):
    parts = []
    for element in node.iter():
        if element.tag == W + "t":
            parts.append(element.text or "")
        elif element.tag in {W + "p", W + "br", W + "tab", W + "cr"}:
            parts.append(" ")
    return " ".join("".join(parts).split())


def withdrawn(node):
    return any(t.tag in {W + name for name in ("del", "delText", "vanish", "strike", "dstrike", "vMerge",
                                               "gridSpan", "moveFrom", "webHidden")} for t in node.iter())


def read_xml(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        part, = [f for f in archive.infolist() if f.filename == "word/document.xml"]
        require(0 < part.file_size <= 1000000 and part.compress_type in (0, 8)
                and not (part.flag_bits & 1), "Unsupported Word document")
        raw = archive.read(part)
    require(b"<!DOCTYPE" not in raw and b"\0" not in raw, "Unexpected XML")
    return ET.fromstring(raw)


def dates(cells, year, term):
    _, start, mid, end = cells

    def day(value, optional=False):
        if optional and re.fullmatch(r"\d{1,2} [A-Za-z]+", value):
            value += f" {year}"
        d = datetime.strptime(value, "%d %B %Y").date()
        require(d.year == year and d.weekday() < 5, "Invalid school date")
        return d

    if term == 1:
        require(start.startswith("Between "), "Expected Term 1 opening range")
        left, right = start.removeprefix("Between ").split(" and ")
        first, last = day(left, True), day(right, True)
    else:
        first = last = day(start)
    middle = day(mid)
    finish = day(end.removeprefix("No later than "))
    require(first <= last < middle < finish, "Inconsistent date order")
    return dict(year=year, term=term, start_of_term=start, mid_term_start=mid,
                start_earliest=first.isoformat(), start_latest=last.isoformat(), mid_term_date=middle.isoformat())


def schedule(data, year):
    body, = read_xml(data).findall(W + "body")
    blocks = [b for b in body if b.tag != W + "p" or text(b)]
    index, = [i for i, b in enumerate(blocks) if b.tag == W + "p" and text(b) == f"{year} Cohort Entry Dates"]
    require(index + 1 < len(blocks) and not withdrawn(blocks[index]), "Missing cohort entry table")
    table = blocks[index + 1]
    require(table.tag == W + "tbl", "Expected a cohort entry table")
    entries = table.findall(W + "tr")
    require(entries and [text(c) for c in entries[0].findall(W + "tc")] == HEAD
            and not withdrawn(entries[0]), "Changed cohort entry columns")
    records = [(row, [text(c) for c in row.findall(W + "tc")]) for row in entries[1:]]
    counts = Counter(c[0] for _, c in records if c)
    rows, skipped = [], []
    for pos, (row, cells) in enumerate(records, 1):
        try:
            require(len(cells) == 4 and cells[0] in ("1", "2", "3", "4")
                    and counts[cells[0]] == 1 and not withdrawn(row), "Unverified term")
            rows.append(dates(cells, year, int(cells[0])))
        except (ValueError, OverflowError):
            skipped.append(f"row {pos}, term {(cells and cells[0]) or 'unknown'}")
    if len(records) < 4:
        skipped.extend(f"missing term {t}" for t in "1234" if t not in counts)
    require(rows, "No verified entry dates")
    return rows, skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("year", type=int)
    parser.add_argument("--term", type=int, choices=range(1, 5))
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if not 2000 <= args.year <= 2100:
            raise Invalid("Use a four-digit school year")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=700000)
        today = datetime.now(NZ).date()
        url, modified = download(page, args.year, today)
        data, _, _ = nzfetch.fetch_bytes(url, allowed_hosts=[ASSETS], timeout=15, max_bytes=500000)
        rows, skipped = schedule(data, args.year)
        results = [r for r in rows if not args.term or r["term"] == args.term]
        require(results, "Requested term unknown. Skipped " + ", ".join(skipped))
        m = provenance(url, OWNER, licence=RIGHTS)
        m.update(index_url=URL, index_updated=modified, document_updated=None, school_year=args.year,
                 timezone="Pacific/Auckland", total=len(rows) + len(skipped), returned=len(results),
                 skipped=skipped, skipped_count=len(skipped), partial=bool(skipped), paging_complete=True,
                 note=NOTE + (" Historical school year." if args.year < today.year else ""))
        return result_envelope(results, m)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError, zipfile.BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        return error_envelope(6, f"Cannot verify cohort dates ({exc})", provenance(url, OWNER))


def main(argv):
    d = run(argv)
    m = d["meta"]
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False))
    elif "error" in d:
        print(d["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, RIGHTS, m["note"])
        print(m["returned"], "of", m["total"], "terms for", m["school_year"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in d["results"]:
            print("Term", r["term"], "| Start", r["start_of_term"], "| Mid-term", r["mid_term_start"])
        print(m["index_url"], "updated", m["index_updated"], "| Document update unknown")
        print(m["source_url"], "retrieved", m["retrieved_at"])
    return d.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
