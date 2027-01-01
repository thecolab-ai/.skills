#!/usr/bin/env python3
"""Canonical Python CLI for nz-bank-loan-quality."""
from __future__ import annotations

import argparse
import html
import json
import unicodedata
import sys
import re
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.rbnz.govt.nz/statistics/series/registered-banks/banks-assets-loans-by-asset-quality"
PUBLISHER = "Reserve Bank of New Zealand"
LICENCE = "Copyright Reserve Bank of New Zealand"


def plain(text):
    """Fold typography for comparisons, keeping signs and trailing dashes intact."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub(r"(?<=\w)\s*[-\u2010-\u2015\u2212]\s*(?=\w)", " ", text)
    return " ".join(text.casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HEADERS = {"User-Agent": "RBNZ-Automated-Agent/TheColab/nz-bank-loan-quality"}
PURPOSES = {
    "total": "Total", "housing": "Housing", "consumer": "Personal consumer",
    "business": "Business", "commercial-property": "Commercial property",
    "other-business": "Other business", "agriculture": "Agriculture",
    "dairy": "Dairy", "other-agriculture": "Other agriculture", "other": "All other",
}
FIELDS = [
    "Total loans", "Impaired loans", "Loans 90 days past due but not impaired",
    "Total non-performing loans", "Non-performing loans ratio (%)",
    "Individual provisions", "Collective provisions",
]
NOTICE = ("NZD millions except ratio in percent. Balances, not counts. Categories overlap. "
          "Values rounded, including possible zeros. Subject to revision.")


def date_for(page, title):
    (stamp, label), = re.findall(title + r':</div>\s*<div class="hero__metadata-detail">\s*'
                                 r'<time datetime="([^"]+)">([^<]+)</time>', page)
    day = datetime.strptime(label, "%d %B %Y").date()
    if day.isoformat() != stamp:
        raise ValueError(f"Inconsistent {title} date")
    return day


def cells(row):
    items = re.findall(r"<t[dh]\b([^>]*)>(.*?)</t[dh]>", row, re.S)
    if len(re.findall(r"<t[dh]\b", row)) != len(items):
        raise ValueError("Malformed cell")
    # Keep footnote digits separate from amounts (e.g. 633<sup>1</sup>).
    return [(attr.strip(), " ".join(html.unescape(re.sub("<[^>]+>", " ", value)).split()))
            for attr, value in items]


def paged(query):
    return any(key.casefold() == "page" for key, _ in parse_qsl(query))


class PageLinks(HTMLParser):
    """Both the rel token list and numbered links can indicate a split table."""

    def handle_starttag(self, tag, attrs):
        if tag not in ("a", "link", "area"):
            return
        link = dict(attrs)
        rel = (link.get("rel") or "").casefold().split()
        if {"next", "prev"}.intersection(rel):
            raise ValueError("Unexpected pagination on a single-page RBNZ source")
        href = link.get("href") or ""
        if "?" not in href:
            return
        target = urlsplit(urljoin(SOURCE_URL, href))
        path = urlsplit(SOURCE_URL).path
        if paged(target.query) and unquote(target.path).lower().rstrip("/") in ("", path, "/en" + path):
            raise ValueError("Unexpected pagination on a single-page RBNZ source")


def parse(page, today):
    links = PageLinks()
    links.feed(page)
    links.close()
    if "</html>" not in page or "Loans by asset quality (S50)" not in page:
        raise ValueError("Expected complete S50 summary")
    released = date_for(page, "Released")
    upcoming = date_for(page, "Next release")
    if released > today or not 1 <= (upcoming - released).days <= 60:
        raise ValueError(f"Inconsistent or future release {released}, next due {upcoming}")
    table, = [t for t in re.findall(r'<table class="table--data">(.*?)</table>', page, re.S)
              if "Previous years:" in t]
    rows = [cells(r) for r in re.findall(r"<tr>(.*?)</tr>", table, re.S)]
    if (len(rows) != 80 or table.count("<tr") != 80
            or [s for _, s in rows[0]] != ["", "Previous years:", "Monthly:"]
            or len(rows[1]) != 8 or rows[1][0][1]):
        raise ValueError("Changed S50 summary layout")
    dates = [datetime.strptime(s.replace("Sept ", "Sep "), "%b %Y").date() for _, s in rows[1][1:]]
    serial = [d.year * 12 + d.month for d in dates]
    if ([serial[-1] - n for n in serial] != [24, 12, 4, 3, 2, 1, 0]
            or not 1 <= released.year * 12 + released.month - serial[-1] <= 2):
        raise ValueError("Unexpected observation months")
    months = [d.strftime("%Y-%m") for d in dates]
    body = iter(rows[2:])
    records = []
    for key, purpose in PURPOSES.items():
        heading = next(body)
        if len(heading) != 1 or plain(heading[0][1]) != plain(purpose + " loans ($m)"):
            raise ValueError(f"Expected {purpose} loan balances in millions")
        series = [dict(purpose=purpose, month=month, values={}, revised_or_new=[], unavailable={})
                  for month in months]
        for field in FIELDS:
            if key == "other" and field in FIELDS[1:3]:
                for record in series:
                    record["values"][field] = None
                    record["unavailable"][field] = "Not shown for this category"
                continue
            row = next(body)
            if len(row) != 8 or plain(row[0][1]) != plain(field):
                raise ValueError(f"Check {purpose} {field}")
            for record, (attrs, value) in zip(series, row[1:]):
                if attrs not in ("", 'class="table__cell--bold"', 'class="table__cell--highlighted"'):
                    raise ValueError(f"Check {field} annotations")
                if "bold" in attrs:
                    record["revised_or_new"].append(field)
                if value in ("-", ".."):
                    record["unavailable"][field] = "Not applicable" if value == "-" else "Not available"
                    amount = None
                elif field == FIELDS[4] and re.fullmatch(r"\d{1,3}\.\d+", value) and float(value) <= 100:
                    amount = float(value)
                elif field != FIELDS[4] and len(value) < 32 and re.fullmatch(r"(?:\d{1,3}(?:,\d{3})*|\d+)", value):
                    amount = int(value.replace(",", ""))
                else:
                    amount = None
                    record["unavailable"][field] = "Invalid value"
                record["values"][field] = amount
        records.extend(series)
    return released.isoformat(), upcoming.isoformat(), months, records


def purpose_key(text):
    query = plain(text)
    for key, label in PURPOSES.items():
        if (query.removesuffix(" loans") in (plain(key), plain(label))
                or query == plain(label + " loans ($m)")):
            return key
    raise InputError(f"Unknown purpose. Choose from {', '.join(PURPOSES)}")


def lookup(argv):
    parser = ArgumentParser(description="RBNZ S50 summary of bank loan quality", allow_abbrev=False)
    parser.add_argument("--purpose", type=purpose_key, choices=PURPOSES,
                        help="Purpose key or S50 label, e.g. 'Personal consumer loans'")
    parser.add_argument("--history", action="store_true", help="include all seven summary months")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        body, _, final_url = nzfetch.fetch_bytes(
            SOURCE_URL, timeout=15, max_bytes=750_000, headers=HEADERS,
            browser_headers=False, allowed_hosts={"www.rbnz.govt.nz"})
        final = urlsplit(final_url)
        expected = urlsplit(SOURCE_URL).path
        if (final.scheme != "https" or final.hostname != "www.rbnz.govt.nz" or final.query
                or unquote(final.path).lower().rstrip("/") not in (expected, "/en" + expected)):
            raise ValueError("Unexpected redirect away from the requested RBNZ page")
        page = body.decode("utf-8", "replace")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        released, upcoming, months, records = parse(page, today)
        rows = [r for r in records if (args.history or r["month"] == months[-1])
                and (not args.purpose or r["purpose"] == PURPOSES[args.purpose])]
        skipped = [f"{r['purpose']} {r['month']} {field}" for r in rows
                   for field, reason in r["unavailable"].items() if reason == "Invalid value"]
        if not any(v is not None for r in rows for v in r["values"].values()):
            raise ValueError("No verifiable observations for selection")
        meta.update(latest_data=released, next_release=upcoming, observation_months=months,
                    skipped=skipped, skipped_count=len(skipped),
                    timezone="Pacific/Auckland", total=len(rows), returned=len(rows), paging_complete=True,
                    partial=any(r["unavailable"] for r in rows), units_and_scope=NOTICE)
        if today.isoformat() > upcoming:
            meta["units_and_scope"] += " Next release overdue. Check for an update."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check RBNZ S50: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} S50 | released {meta['latest_data']} NZ | next {meta['next_release']} NZ "
              f"| {meta['total']} rows")
        print(meta["units_and_scope"])
        if meta["skipped"]:
            print("Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for row in data["results"]:
            print(row["purpose"], row["month"])
            for field, value in row["values"].items():
                flag = " (revised/new)" if field in row["revised_or_new"] else ""
                print(f"  {field}: {row['unavailable'].get(field, value)}{flag}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
