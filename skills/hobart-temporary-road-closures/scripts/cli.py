#!/usr/bin/env python3
"""Read Hobart council's advertised temporary road closures."""
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import provenance, error_envelope, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

HOST = "www.hobartcity.com.au"
URL = "https://" + HOST + "/Services/Parking-and-transport/Roads-and-public-infrastructure/Temporary-road-closures"
OWNER = "City of Hobart"
WATERFRONT = URL + "/Hobart-Waterfront-summer-road-closures"
ZONE = "Australia/Hobart"
WARNING = ("Notices may be stale or inconsistent. No update date given. "
           "Actual closures and reopening times unknown. Keep all date warnings.")
DAY = r"Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
DATE = re.compile(rf"\b(?:({DAY}) )?(\d{{1,2}} (?:{MONTH}))(?: (\d{{4}}))?\b")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


class PagingCheck(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in ("a", "link", "area") and any(
                k == "rel" and "next" in (v or "").casefold().split() for k, v in attrs):
            raise ValueError("Paged council source")


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                         expect_json=False)
    if final != url:
        raise ValueError("Unexpected council page redirect")
    page = body.decode("utf-8")
    if "</html>" not in page or "\ufffd" in page or "page-numbers" in page:
        raise ValueError("Incomplete or paged page")
    parser = PagingCheck()
    parser.feed(page)
    parser.close()
    return page


def warnings(details, today):
    dates, issues = [], []
    for weekday, text, year in DATE.findall(details):
        if not year:
            issues.append("Year omitted for " + text)
            continue
        printed = text + " " + year
        try:
            day = datetime.strptime(printed, "%d %B %Y").date()
        except ValueError:
            issues.append("Invalid date " + printed)
            continue
        if weekday and day.strftime("%A") != weekday:
            issues.append(f"{weekday} disagrees with {printed}")
        dates.append(day)
    if dates != sorted(dates):
        issues.append("Dates out of order")
    if dates and max(dates) < today:
        issues.append("All fully dated references have passed")
    if not dates:
        issues.append("No complete calendar dates")
    return issues


def parts(cell):
    values = [clean(x) for x in re.findall(r"<li\b[^>]*>(.*?)</li>", cell, re.S)]
    if not clean(cell) or not all(values) or len(values) != cell.count("<li") or len(values) != cell.count("</li>"):
        raise ValueError("Incomplete closure text")
    return clean(re.sub(r"</li>\s*<li[^>]*>", " | ", cell))


def parse(page, today, skipped):
    if page.count("<table") != 1:
        raise ValueError("Missing or unexpected closure tables")
    table, = re.findall(r"<h2>Current and upcoming road closures</h2>\s*<table\b[^>]*>(.*?)</table>", page, re.S)
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (not records or len(records) != table.count("<tr") or "rowspan" in table or "colspan" in table
            or table.count("<td") != sum(row.count("<td") for row in records[1:])):
        raise ValueError("Incomplete closure table")
    if [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", records[0], re.S)] != ["Location", "Details"]:
        raise ValueError("Changed table headers")
    if len(records) == 1:
        raise ValueError("No verifiable closure rows in the council table")
    rows = []
    for pos, record in enumerate(records[1:], 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)
        try:
            if len(cells) != 2 or record.count("<td") != 2 or record.count("</td>") != 2:
                raise ValueError("Missing location or details")
            location, details = map(parts, cells)
        except ValueError as exc:
            skipped.append(dict(position=pos, location=clean(cells[0]) if cells else None, reason=str(exc)))
            continue
        rows.append(dict(location=location, details=details, issues=warnings(details, today)))
    if not rows:
        raise ValueError("No verifiable closure notices")
    return rows


def summary(page, rows):
    period, = re.findall(r"Hobart Waterfront summer road closures</h1>\s*<h2>(.*?)</h2>", page, re.S)
    eve, = re.findall(r"<h2>New Years Eve</h2>\s*<p><strong>(.*?)</strong>", page, re.S)
    eve = clean(eve)
    if not clean(period) or not eve:
        raise ValueError("Missing waterfront schedule")
    for row in rows:
        if re.search(r"New Year.?s Eve", row["details"], re.I):
            times = re.findall(r"\b\d{1,2}(?:[.:]\d{2})?\s*[ap]m\b", row["details"], re.I)
            other = re.findall(r"\b\d{1,2}(?:[.:]\d{2})?\s*[ap]m\b", eve, re.I)
            if times != other or len(times) != 2:
                row["issues"].append("Times differ or cannot be reconciled with waterfront page")
    maps = []
    # Only link the image immediately following a schedule, never the legend icons.
    for label, src in re.findall(
            r'<p><strong>([^<]+)</strong></p>\s*<p><img [^>]*?src="(/files/assets/[a-zA-Z0-9_/-]+\.png)"',
            page):
        maps.append(dict(label=clean(label), url="https://" + HOST + src))
    return dict(url=WATERFRONT, period_text=clean(period), new_years_eve_text=eve, maps=maps)


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="fragment of location or details")
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Enter nonempty search text")
        page = fetch(url)
        skipped = []
        rows = parse(page, datetime.now(ZoneInfo(ZONE)).date(), skipped)
        extra = None
        if "Hobart-Waterfront-summer-road-closures" in page:
            url = WATERFRONT
            extra = summary(fetch(url), rows)
        url = URL
        term = plain(args.search)
        selected = [r for r in rows if term in plain(r["location"]) or term in plain(r["details"])
                    or (term == "nye" and "new years eve" in plain(r["details"]))]
        if not selected and skipped:
            raise ValueError("Cannot verify a match in an incomplete closure table")
        if not selected:
            raise Invalid("No matching council notice. Conditions unknown.")
        meta = provenance(URL, OWNER, licence="City of Hobart. Personal use only.")
        meta.update(timezone=ZONE, latest_data=None, warning=WARNING, waterfront_page=extra,
                    listed=len(rows) + len(skipped), partial=bool(skipped), skipped=skipped,
                    skipped_count=len(skipped), returned=len(selected), paging_complete=True)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        return error_envelope(6, f"Cannot verify source data: {exc}", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["listed"], ZONE, m["warning"])
        if m["partial"]:
            print("Skipped notices", m["skipped_count"])
        for skip in m["skipped"]:
            print("Skipped notice", skip["position"], skip["location"] or "(unnamed)", skip["reason"])
        if m["waterfront_page"]:
            page = m["waterfront_page"]
            print("Separate waterfront page", page["url"], page["period_text"], "New Year's Eve",
                  page["new_years_eve_text"], sep=" | ")
            for link in page["maps"]:
                print("Waterfront map", link["label"], link["url"], sep=" | ")
        for r in data["results"]:
            print(r["location"], r["details"], *r["issues"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
