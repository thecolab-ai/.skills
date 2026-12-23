#!/usr/bin/env python3
"""Find NSW Cabinet Office ministers' diary disclosure links by quarter."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.nsw.gov.au"
PATH = "/departments-and-agencies/cabinet-office/access-to-information/ministers-diary-disclosures"
INDEX = ROOT + PATH
OWNER = "The Cabinet Office, NSW Government"
TERMS = "© State of New South Wales. For current information go to www.nsw.gov.au. CC BY 4.0 with exceptions."
PERIODS = ("January to March", "April to June", "July to September", "October to December")
SCOPE = ("Index listings only. One PDF may appear under several quarters. "
         "Meeting details, actual date coverage and file availability are unverified.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fetch(url):
    page = nzfetch.fetch_text(url, allowed_hosts={"www.nsw.gov.au"}, timeout=12, max_bytes=600_000)
    if "</html>" not in page or "\ufffd" in page or re.search(r'rel=["\']next["\']', page):
        raise ValueError("Incomplete or paginated Cabinet Office page")
    return page


def years(page):
    block = re.search(r"<h2>Ministers' diary disclosures by year</h2>.*?<ul>(.*?)</ul>", page, re.S)
    if not block:
        raise ValueError("Missing Cabinet Office year list")
    result = {}
    items = re.findall(r"<li>(.*?)</li>", block[1], re.S)
    if not items or re.sub(r"<li>.*?</li>", "", block[1], flags=re.S).strip():
        raise ValueError("Unexpected diary year entries")
    for item in items:
        link = re.fullmatch(r'<a href="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
        if not link:
            raise ValueError("Malformed diary year link")
        url = urljoin(ROOT, html.unescape(link[1]))
        match = re.fullmatch(re.escape(INDEX) + r"/(\d{4})(?:-ministers-diary-disclosures)?", url)
        if not match or clean(link[2]) != f"{match[1]} ministers' diary disclosures" or int(match[1]) in result:
            raise ValueError("Unknown, inconsistent or duplicate diary year link")
        result[int(match[1])] = url
    return result


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def parse(page, year):
    if f"<h1>{year} ministers' diary disclosures</h1>" not in html.unescape(page):
        raise ValueError("Wrong year or disclosure heading")
    sections = re.findall(r'<div class="nsw-accordion__title is-excluded">([^<]+)</div>'
                          r'<div class="nsw-accordion__content"><div class="nsw-wysiwyg-content">'
                          r'<ul>(.*?)</ul>', page, re.S)
    if not sections or len(sections) != page.count('class="nsw-accordion__content"'):
        raise ValueError("Missing or changed quarterly list")
    rows, seen = [], set()
    for period, body in sections:
        if period not in [f"{p} {year}" for p in PERIODS] or period in seen:
            raise ValueError("Unexpected or duplicate disclosure quarter")
        seen.add(period)
        quarter = PERIODS.index(period[:-5]) + 1
        items = re.findall(r"<li>(.*?)</li>", body, re.S)
        if not items or re.sub(r"<li>.*?</li>", "", body, flags=re.S).strip():
            raise ValueError("Empty quarter or missing list items")
        for item in items:
            links = re.findall(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>(.*?)</a>', item, re.S)
            if len(links) != 1:
                raise ValueError("Missing or repeated disclosure link")
            href, text = links[0]
            url = urljoin(ROOT, html.unescape(href))
            label = clean(text)
            if (not url.startswith(ROOT + "/sites/default/files/") or not url.lower().endswith(".pdf")
                    or not label or any(c in url for c in ("?", "#", "\\"))):
                raise ValueError("Invalid NSW diary link or label")
            rows.append(dict(period=period, quarter=quarter, label=label, url=url))
    if len(re.findall(r'href="[^"]+\.pdf"', page, re.I)) != len(rows):
        raise ValueError("Unaccounted PDF links outside quarter lists")
    return rows


def run(argv):
    parser = Parser(description=__doc__)
    command = parser.add_subparsers(required=True).add_parser("find")
    command.add_argument("--year", type=int, help="published year, default newest listed")
    command.add_argument("--quarter", type=int, choices=range(1, 5))
    command.add_argument("--portfolio", help="substring of the published link label")
    command.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.portfolio is not None and not args.portfolio.strip():
            raise InputError("Supply a non-blank portfolio")
        available = years(fetch(INDEX))
        year = args.year if args.year is not None else max(available)
        if year not in available:
            raise InputError(f"Year absent from published index. Choose from {sorted(available)}")
        url = available[year]
        rows = parse(fetch(url), year)
        quarters = sorted({row["quarter"] for row in rows})
        latest = quarters[-1]
        now = datetime.now(ZoneInfo("Australia/Sydney"))
        elapsed = (now.year - year) * 4 + (now.month - 1) // 3 + 1 - latest
        if elapsed < 0:
            raise ValueError("Future diary quarter")
        if args.quarter and args.quarter not in quarters:
            raise InputError(f"Quarter absent from {year} index. Published quarters: {quarters}")
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(url, OWNER, licence=TERMS))
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER, licence=TERMS),
                              retry_after=getattr(exc, "retry_after", None))

    phrase = (args.portfolio or "").strip().casefold()
    results = [r for r in rows if (not args.quarter or r["quarter"] == args.quarter)
               and phrase in r["label"].casefold()]
    meta = provenance(url, OWNER, licence=TERMS, latest_data=f"{PERIODS[latest - 1]} {year}")
    meta.update(year=year, quarters=quarters, total=len(rows), matched=len(results),
                distinct_pdfs=len({r["url"] for r in results}), paging_complete=True,
                year_index=INDEX, scope=SCOPE)
    warnings = []
    if not results:
        warnings.append("No matching label in the selected listings. Meeting activity unknown.")
    if year == max(available) and elapsed > 2:
        warnings.append("Newest listed period lags by more than two quarters. Freshness unknown.")
    if quarters != list(range(1, latest + 1)) or (year < max(available) and latest < 4):
        warnings.append("Some quarters are absent. Coverage is partial.")
    if warnings:
        meta["warnings"] = warnings
    return result_envelope(results, meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{meta['matched']} of {meta['total']} listings, {meta['distinct_pdfs']} distinct PDF links. "
              f"Published quarters for {meta['year']}: {meta['quarters']}")
        print(SCOPE)
        for warning in meta.get("warnings", []):
            print(warning)
        for row in data["results"]:
            print(f"{row['period']} | {row['label']}\n{row['url']}")
        print(f"{TERMS} | {meta['source_url']} | retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
