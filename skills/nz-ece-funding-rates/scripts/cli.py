#!/usr/bin/env python3
"""Read ECE Funding Handbook Appendix 1 education and care and hospital tables."""
import argparse
from datetime import datetime
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.education.govt.nz"
ROOT = ("https://www.education.govt.nz/education-professionals/early-learning/"
        "funding-and-financials/ece-funding-handbook/appendix-1")
OWNER = "Ministry of Education"
LICENCE = "Crown copyright, CC BY-NC 4.0 with exclusions. Extracted and reformatted."
SCALES = ("base", "parity", "extended-parity", "full-parity")
SERVICES = ("all-day", "sessional")
BANDS = {"100": "100%", "80-99": "80% to 99%", "50-79": "50% to 79%",
         "25-49": "25% to 49%", "0-24": "0% to 24%"}
COLUMNS = [f"{kind} ({tax} GST)" for kind in ("Under 2", "2 and over", "20 Hours ECE")
           for tax in ("including", "excluding")]
NOTE = ("NZD per funded child hour. GST-inclusive amounts for comparison only. "
        "GST-exclusive rates before 1 July 2025 are rounded from six decimal places. "
        "Dates are New Zealand calendar dates. Historical or future schedules may appear. "
        "No determination of eligibility or actual payment.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def option(value):
    return plain(value).replace(" ", "-")


def band_code(value):
    # Keep separators so a negative percentage cannot become a positive band.
    value = unicodedata.normalize("NFKC", html.unescape(value))
    parts = re.split(r"[-\u2010-\u2015\u2212]", value)
    label = "-".join(plain(part) for part in parts).removesuffix(" certificated teachers")
    for code, description in BANDS.items():
        if label in (code, code + "%", description, description.replace(" to ", "-")):
            return code
    raise Invalid("Choose a published teacher band from " + ", ".join(BANDS.values()))


def heading(service, scale):
    rates = "rate" if (service, scale) == ("sessional", "parity") else "rates"
    return (f"{scale.replace('-', ' ').capitalize()} funding {rates} for {service} "
            "education and care services and hospital-based services")


def parse_table(table, stamp, issues):
    head, = re.findall(r"<thead>(.*?)</thead>", table, re.S)
    cols = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    if (cols != ["Percentage of certificated teachers funding band", *COLUMNS]
            or re.search(r"<td\b", head, re.I)
            or re.search(r"colspan\s*=", head, re.I) or re.search(r"rowspan\s*=", table, re.I)):
        raise ValueError(f"Unverified funding columns for {stamp}")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    items = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if len(items) != body.count("<tr") or len(items) != body.count("</tr>") or table.count("<tr") != len(items)+1:
        raise ValueError(f"Broken table for {stamp}")
    groups = {f"{band} certificated teachers": [] for band in BANDS.values()}
    for i, item in enumerate(items, 1):
        values = [clean(v) for v in re.findall(r"<td\b[^>]*>(.*?)</td>", item, re.S)]
        if not values or values[0] not in groups:
            label = values[0] if values else "unlabelled"
            issues.append(f"{stamp} unexpected row {i} ({label})")
            continue
        groups[values[0]].append((item, values))
    rows = []
    for key, (label, matches) in zip(BANDS, groups.items()):
        where = f"{stamp} {label}"
        if len(matches) != 1:
            issues.append(f"{where} repeated" if matches else f"{where} missing")
            continue
        item, values = matches[0]
        if (len(values) != 7 or item.count("<td") != 7 or item.count("</td>") != 7
                or re.search(r"<(?:th|del|s|strike)\b|line-through|colspan\s*=", item, re.I)):
            issues.append(f"{where} unreadable")
            continue
        rates = {}
        for column, value in zip(COLUMNS, values[1:]):
            if not re.fullmatch(r"\$\d+\.\d\d", value):
                issues.append(f"{where} {column} unknown")
                value = None
            rates[column] = value
        if any(rates.values()):
            rows.append(dict(effective_from=stamp, band=key, teacher_band=label, rates_nzd=rates))
    return rows


class PageLinks(HTMLParser):
    has_next = False

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "area", "link"}:
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    self.has_next = True


def has_next_page(page):
    links = PageLinks()
    try:
        links.feed(page)
        links.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration") from exc
    return links.has_next


def parse(page, title, today):
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S | re.I)
    if "</html>" not in page or has_next_page(page):
        raise ValueError("Incomplete or paged schedule")
    intro = clean(page.split("<table", 1)[0])
    if (title not in [clean(h) for h in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
            or "New Zealand dollars per funded child hour" not in intro
            or "GST inclusive rates in these tables are for comparison only" not in intro
            or "GST exclusive rates are 6 decimal points" not in intro):
        raise ValueError("Unexpected heading, units or GST basis")
    date, = re.findall(r"Last updated\s*: (\d+ [A-Za-z]+ \d{4})", intro)
    updated = datetime.strptime(date, "%d %B %Y").date()
    if updated > today:
        raise ValueError("Future page update")
    issues, dates, rows = [], [], []
    if (today - updated).days > 365:
        issues.append("Page update over a year old. Current rates unverified.")
    blocks = re.split(r'<h2 id="rates-from-[^"]+">', page)
    if (len(blocks) < 2 or page.count('href="#rates-from-') != 2*(len(blocks)-1)
            or page.count("<table") != len(blocks)-1 or page.count("</table>") != len(blocks)-1):
        raise ValueError("Unmatched funding periods and tables")
    for block in blocks[1:]:
        label, sep, rest = block.partition("</h2>")
        match = re.fullmatch(r"Rates from (\d+ [A-Za-z]+ \d{4}) #", clean(label))
        if not sep or not match:
            raise ValueError("Missing effective date")
        stamp = datetime.strptime(match[1], "%d %B %Y").date().isoformat()
        if stamp in dates:
            raise ValueError("Repeated effective date")
        dates.append(stamp)
        table, = re.findall(r"<table\b[^>]*>(.*?)</table>", rest, re.S)
        rows.extend(parse_table(table, stamp, issues))
    return rows, dates, updated.isoformat(), issues


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=1500000, expect_json=False)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("service", type=option, choices=SERVICES, metavar="SERVICE", help="all-day or sessional")
    parser.add_argument("scale", type=option, choices=SCALES, metavar="SCALE", help=", ".join(SCALES))
    parser.add_argument("--band", type=band_code, choices=BANDS)
    parser.add_argument("--effective", help="exact published start date YYYY-MM-DD")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        title = heading(args.service, args.scale)
        url = ROOT + "/" + title.lower().replace(" ", "-")
        page = fetch_page(url)
        rows, dates, updated, issues = parse(page, title, datetime.now(NZ).date())
        if args.effective is not None and args.effective not in dates:
            raise Invalid("Choose a published effective date from " + ", ".join(dates))
        matches = [r for r in rows if (not args.band or args.band == r["band"])
                   and (not args.effective or args.effective == r["effective_from"])]
        if not matches or not any(any(r["rates_nzd"].values()) for r in matches):
            raise ValueError("No verifiable rates for selected bands and dates")
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=updated)
        meta.update(title=title, effective_dates=dates, notice=NOTE, total=len(rows), returned=len(matches),
                    skipped_count=len(BANDS)*len(dates)-len(rows),
                    unexpected_count=sum(" unexpected row " in issue for issue in issues), paging_complete=True,
                    partial=bool(issues), issues=issues)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Pacific/Auckland time zone data", provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify ECE funding table ({exc})", provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["title"], "updated", m["latest_data"])
        print(m["returned"], "of", m["total"], "readable rows on one page.", NOTE)
        if m["partial"]:
            print("Partial. Skipped bands", m["skipped_count"], "Unexpected rows", m["unexpected_count"],
                  *m["issues"], sep=" | ")
        for row in data["results"]:
            print(row["effective_from"], row["teacher_band"])
            for name, value in row["rates_nzd"].items():
                print(name, value or "unknown")
        print(m["source_url"], "retrieved", m["retrieved_at"], LICENCE)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
