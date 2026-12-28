#!/usr/bin/env python3
"""Look up monthly AEC federal enrolment counts, latest by default."""
import argparse
import csv
from html.parser import HTMLParser
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import json
import re
import sys
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.aec.gov.au"
URL = ROOT + "/Enrolling_to_vote/Enrolment_stats/gazetted/index.htm"
OWNER = "Australian Electoral Commission"
LICENCE = "© Commonwealth of Australia 2017, CC BY 4.0 with exceptions."
HOSTS = {"www.aec.gov.au"}


import html, re, unicodedata


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


STATES = ("NSW", "VIC", "QLD", "WA", "SA", "TAS", "ACT", "NT")
STATE_NAMES = {
    "new south wales": "NSW", "victoria": "VIC", "queensland": "QLD",
    "western australia": "WA", "south australia": "SA", "tasmania": "TAS",
    "australian capital territory": "ACT", "northern territory": "NT",
}


def state_code(value):
    key = plain(value).replace(".", "")
    return STATE_NAMES.get(key, key.upper())


def download(url, limit):
    try:
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, timeout=15,
                                            max_bytes=limit, expect_json=False)
    except nzfetch.UnexpectedReply as exc:
        if url == URL and exc.status == 404:
            raise nzfetch.Blocked("AEC index returned HTTP 404. Check access or a moved index") from exc
        raise
    if final != url:
        raise ValueError("Unexpected enrolment download destination")
    return body.decode("utf-8", "replace")


def page(url):
    body = download(url, 900_000)
    relations = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", body, re.I)
    if ("</html>" not in body
            or any("next" in html.unescape(rel.strip("'\"")).casefold().split() for rel in relations)):
        raise ValueError("Incomplete enrolment page")
    return re.sub(r"<!--.*?-->", "", body, flags=re.S)


class MonthlyLinks(HTMLParser):
    def __init__(self, year=None):
        super().__init__()
        self.year = year
        self.archives = set()
        self.links = []
        self.hrefs = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            if self.hrefs is not None:
                raise ValueError("Unclosed enrolment index link")
            self.hrefs = [v or "" for k, v in attrs if k == "href"]
            self.text = []

    def handle_data(self, data):
        if self.hrefs is not None:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag != "a" or self.hrefs is None:
            return
        text = " ".join("".join(self.text).split())
        prefix = "Enrolment statistics as at "
        if re.fullmatch("[0-9]{4}", text) and self.hrefs == [text + "/index.htm"]:
            self.archives.add(text)
        pattern = r"[0-9]{2}\.htm" if self.year else r"[0-9]{4}/[0-9]{2}\.htm"
        if text.startswith(prefix) or any(re.fullmatch(pattern, h) for h in self.hrefs):
            path, = self.hrefs
            if not text.startswith(prefix) or not re.fullmatch(pattern, path):
                raise ValueError("Unverified enrolment month")
            if self.year:
                path = self.year + "/" + path
            self.links.append((path, text[len(prefix):]))
        self.hrefs = None


def months(url, year=None):
    index = page(url)
    headings = {"Monthly enrolment statistics by state and division"}
    if year:
        headings.add(f"Monthly Enrolment Statistics State/Division {year}")
    heading, = re.findall(r"<h1>([^<]+)</h1>", index)
    if heading not in headings:
        raise ValueError("Unexpected enrolment index")
    parser = MonthlyLinks(year)
    parser.feed(index)
    parser.close()
    if parser.hrefs is not None or not parser.links:
        raise ValueError("Incomplete enrolment index")
    return parser


def release(today, month=None):
    index = months(URL)
    base = URL.removesuffix("index.htm")
    if month:
        year = month[:4]
        if year in index.archives:
            index = months(base + year + "/index.htm", year)
        target = month.replace("-", "/") + ".htm"
        selected = [link for link in index.links if link[0] == target]
        if not selected:
            raise InvalidInput(f"Month {month} is not linked in the AEC index")
        (path, label), = selected
    else:
        path, label = max(index.links)
    stamp = datetime.strptime(label.strip() + " " + path[:4], "%d %B %Y").date()
    if stamp.strftime("%Y/%m.htm") != path or stamp > today:
        raise ValueError("Future or mismatched enrolment month")
    url = base + path
    report = page(url)
    date, = re.findall(r"<h1>Gazetted enrolment \(([^<]+)\)</h1>", report)
    updated, = re.findall(r'<div id="lastupdate"><strong>Updated:</strong>\s*([^<]+)</div>', report)
    modified = datetime.strptime(updated, "%d %B %Y").date()
    csv_path, = re.findall(r'parseData\("([^"]+)", buildTable(?:,\s*)?\)', report)
    expected = stamp.strftime("/Enrolling_to_vote/Enrolment_stats/gazetted/%Y/files/%m-build.csv")
    if (datetime.strptime(date, "%d %B %Y").date() != stamp or not stamp <= modified <= today
            or csv_path != expected):
        raise ValueError("Unexpected gazette title, date or file link")
    return stamp, modified, url, ROOT + csv_path


def normal(text):
    return plain(text)


def figures(text, stamp):
    lines = text.lstrip("\ufeff").splitlines()
    if next(csv.reader(lines[:1], strict=True), None) != ["state", "division", "enrolment", "percent", "date"]:
        raise ValueError("Unknown CSV headings")
    # No field in this format spans lines. Isolate a broken quote to its own record.
    rows = []
    for pos, line in enumerate(lines[1:], 2):
        if not line.strip():
            continue
        try:
            row = next(csv.reader([line], strict=True))
        except csv.Error:
            row = line.split(",")[:2]
        rows.append((pos, row))
    counts = Counter(tuple(r[:2]) for _, r in rows if len(r) == 5)
    summaries, divisions, skipped, gaps = {}, [], [], []
    for pos, row in rows:
        try:
            state, name, number, percent, date = row
            if (state not in STATES and (state, name) != ("National", "Total")
                    or counts[state, name] != 1 or date != stamp.strftime("%d-%b-%y")
                    or not re.fullmatch("[0-9]{1,9}", number)):
                raise ValueError
            if name in ("Total", "Average"):
                if percent:
                    raise ValueError
                summaries[state, name] = int(number)
            else:
                if (not re.fullmatch(r"[A-Z][A-Z .’'-]*", name)
                        or not re.fullmatch(r"-?[0-9]{1,3}(?:\.[0-9]{1,2})?", percent)):
                    raise ValueError
                divisions.append(dict(state=state, division=name, electors=int(number),
                                      deviation_from_average_percent=float(percent)))
        except ValueError:
            skipped.append(dict(csv_row=pos, label=" ".join(row[:2])[:100], reason="Unverified or duplicate row"))
    national = summaries.get(("National", "Total"))
    totals = {}
    for state in STATES:
        total = summaries.get((state, "Total"))
        average = summaries.get((state, "Average"))
        values = [d["electors"] for d in divisions if d["state"] == state]
        if total is None or average is None or not values or sum(values) != total:
            gaps.append(f"{state} summaries missing or division coverage inconsistent")
        totals[state] = dict(electors=total, average_per_division=average)
    if national is None or sum(d["electors"] for d in divisions) != national:
        gaps.append("National total missing or division coverage inconsistent")
    return divisions, national, totals, skipped, gaps, len(rows)


def listing(state, query, month=None):
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    stamp, updated, url, file_url = release(today, month)
    text = download(file_url, 300_000)
    divisions, national, totals, skipped, gaps, count = figures(text, stamp)
    matches = [r for r in divisions if (not state or r["state"] == state)
               and normal(query) in normal(r["division"])]
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp.isoformat())
    meta.update(file_url=file_url, page_updated=updated.isoformat(), csv_rows=count, paging_complete=True,
                national_electors=national, state_summaries=totals, readable_divisions=len(divisions),
                matches=len(matches), state=state, query=query, partial=bool(skipped or gaps),
                skipped=skipped, skipped_count=len(skipped), warnings=list(gaps))
    if month is None and (today - stamp).days > 90:
        meta["warnings"].append("Enrolment snapshot is over 90 days old.")
    if not matches:
        if meta["partial"]:
            return error_envelope(6, "No verified division match in partial gazette", meta)
        return error_envelope(2, "No matching division in the gazette", meta)
    return result_envelope(matches, meta)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="division name substring")
    parser.add_argument("--state", choices=STATES, type=state_code, help="state or territory name or code")
    parser.add_argument("--month", metavar="YYYY-MM", help="select a linked AEC gazette month")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not normal(args.search):
            raise InvalidInput("Enter a non-empty search term")
        if args.month is not None and not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", args.month):
            raise InvalidInput("Enter a month as YYYY-MM")
        return listing(args.state, (args.search or "").strip(), args.month)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc) + ". If cloud access fails try a home connection.", provenance(URL, OWNER), retry_after=exc.retry_after)
    except (csv.Error, ValueError, KeyError, TypeError, RecursionError, OverflowError) as exc:
        code, message = 6, f"Unexpected AEC enrolment data ({exc})"
    return error_envelope(code, message, provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" not in argv and m.get("skipped_count"):
        print("Skipped", m["skipped_count"], "of", m["csv_rows"], "gazette rows", file=sys.stderr)
        for issue in m["skipped"]:
            print(issue, file=sys.stderr)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, LICENCE, m["source_url"], "retrieved", m["retrieved_at"])
        print("As at", m["latest_data"], "updated", m["page_updated"], "national electors", m["national_electors"])
        print(m["matches"], "matches of", m["readable_divisions"], "readable divisions in one CSV")
        for issue in m["warnings"]:
            print("Warning", issue)
        for state in sorted({r["state"] for r in data["results"]}):
            summary = m["state_summaries"][state]
            print(state, "electors", summary["electors"], "average per division", summary["average_per_division"])
            for r in data["results"]:
                if r["state"] == state:
                    print("{division} | {electors} electors | {deviation_from_average_percent:+.2f}% from average".format(**r))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
