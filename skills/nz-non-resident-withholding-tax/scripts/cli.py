#!/usr/bin/env python3
"""Canonical Python CLI for nz-non-resident-withholding-tax."""
from __future__ import annotations

import argparse
import html
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/nrwt-rate-for-dta-countries"
CANONICAL_PATH = ("/income-tax/withholding-taxes/non-resident-withholding-tax-nrwt/"
                  "deduct-nrwt-at-the-right-rate/nrwt-rates-for-dta-countries")
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


NOTICE = ("IRD's published NZ NRWT percentages only. Preserve alternatives and the rate key. "
          "Treaty applicability, choice of rate and period of effect are unknown.")
HEADERS = ["Place", "Interest", "Interest paid to associated persons", "Dividends",
           "Royalty", "Copyright (cultural) royalties"]
FIELDS = ["place", "interest", "associated_interest", "dividends", "royalty", "cultural_copyright_royalties"]
PERCENT = r"(?:0|[1-9][0-9]?)(?:\.[0-9]+)?"
OPTIONS = rf"(?:{PERCENT}%?(?:\s*,\s*| or ))*{PERCENT}%"
TITLE = "Non-resident withholding tax (NRWT) rates for double tax agreement countries or territories"


# Only expand whole names. A substring such as "United" is ambiguous.
ALIASES = {
    "south korea": "korea, republic of (south korea)",
    "republic of korea": "korea, republic of (south korea)",
    "us": "united states of america", "usa": "united states of america",
    "united states": "united states of america", "uk": "united kingdom",
    "uae": "united arab emirates", "vietnam": "viet nam", "turkey": "turkiye",
    "czechia": "czech republic", "slovakia": "slovak republic", "russia": "russian federation",
}


def place_name(value):
    name = plain(value).replace(".", "")
    return ALIASES.get(name, name)


def cells(row, tag):
    if row.tag != "tr" or any(c.tag != tag or len(c) or c.attrib.get("colspan") for c in row):
        raise ValueError("Unexpected NRWT cell")
    values = [" ".join((c.text or "").split()) for c in row]
    if not all(values):
        raise ValueError("Missing NRWT value")
    return values


def table(markup, title, headers, count):
    root = ET.fromstring(markup.replace("&uuml;", "ü").replace("&nbsp;", " ").replace("<br />", " "))
    if ([e.tag for e in root] != ["caption", "thead", "tbody"]
            or root[0].text != title or len(root[1]) != 1
            or cells(root[1][0], "th") != headers or len(root[2]) != count):
        raise ValueError("Unexpected NRWT table, columns or row count")
    return root[2]


def required_rows(body, width):
    rows = [cells(row, "td") for row in body]
    if any(len(row) != width for row in rows):
        raise ValueError("Incomplete NRWT row")
    return rows


def place_rows(body):
    rows, skipped = [], []
    names = [place_name(tr[0].text) if len(tr) else "" for tr in body]
    for i, tr in enumerate(body, 1):
        try:
            row = cells(tr, "td")
            name = names[i - 1]
            if not any(c.isalpha() for c in name) or name in {"n/a", "unknown", "not available"}:
                raise ValueError("missing place name")
            if len(row) != len(HEADERS) or names.count(name) > 1:
                raise ValueError("incomplete or duplicate place")
            for value, qualifier in zip(row[1:], ("f", "max", "f", "max", "f")):
                if not re.fullmatch(OPTIONS + " " + qualifier, value):
                    raise ValueError("invalid rate or qualifier")
        except ValueError as exc:
            label = (tr[0].text or "").strip() if len(tr) else ""
            skipped.append(f"row {i} {label} ({exc})")
            continue
        rows.append(dict(zip(FIELDS, row)))
    if len(skipped) >= len(rows):
        raise ValueError("Unrecognised NRWT schedule")
    return rows, skipped


def parse(page, today):
    visible = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", page)).split())
    if re.search(r"service unavailable|temporarily unavailable|under maintenance|could not load", visible, re.I):
        raise ValueError("IRD schedule unavailable")
    if ("</html>" not in page or page.count("<table") != 3 or
            re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\s|["']?)next\b|(?:[?&]|&amp;)page=\d""", page, re.I)):
        raise ValueError("Incomplete or changed IRD NRWT page")
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    if updated > today:
        raise ValueError(f"Future NRWT update {updated}")
    places, legend, extra = re.findall(r'<table class="table-ird">.*?</table>', page, re.S)
    values, skipped = place_rows(table(places, TITLE, HEADERS, 41))
    key_body = table(legend, "The key that explains how the rates table works", ["Key", "Definition"], 3)
    key = dict(required_rows(key_body, 2))
    if ("final liability" not in key.get("f", "") or "minimum rate" not in key.get("max", "")
            or "Fiji and Malaysia" not in key.get("associated persons", "")):
        raise ValueError("Changed NRWT key or exceptions")
    section, = re.findall(r'<p>Use the following rates if:</p>\s*<ul>(.*?)</ul>\s*<table', page, re.S)
    conditions = re.findall(r"<li>([^<]+)</li>", section)
    additional, = required_rows(table(extra, "Additional rates", ["Interest", "Dividends", "Royalties"], 1), 3)
    if (len(conditions) != 3 or section.count("<li") != 3
            or not all(re.fullmatch(PERCENT + "%", rate) for rate in additional)):
        raise ValueError("Changed additional rates or conditions")
    fallback = dict(conditions=conditions, interest=additional[0], dividends=additional[1], royalties=additional[2])
    return updated.isoformat(), values, key, fallback, skipped


def fetch_page(url):
    body, _, final_url = nzfetch.fetch_bytes(url, timeout=15, max_bytes=1_000_000, allowed_hosts={"www.ird.govt.nz"})
    final = urlsplit(final_url)
    expected = urlsplit(url)
    if (final.scheme != "https" or final.netloc.lower() not in (expected.netloc, expected.netloc + ":443")
            or final.path.removesuffix("/") not in (expected.path, CANONICAL_PATH) or final.query):
        raise ValueError("Unexpected redirect away from the requested page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--place", help="Published place name or common alias, e.g. UK or South Korea")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = fetch_page(SOURCE_URL)
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        updated, rows, key, fallback, skipped = parse(page, today)
        total = len(rows) + len(skipped)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped_rows=skipped)
        if args.place is not None:
            name = place_name(args.place)
            rows = [r for r in rows if place_name(r["place"]) == name]
            if not rows and skipped:
                raise ValueError("Cannot verify place in incomplete schedule. Skipped " + ", ".join(skipped))
            if not rows:
                raise InputError("No exact place or supported alias matched. "
                                 "Omit --place to see the published names and additional rates.")
        meta.update(latest_data=updated, timezone="Pacific/Auckland", total=total, returned=len(rows),
                    paging_complete=not skipped, notice=NOTICE, rate_key=key)
        if (today - date.fromisoformat(updated)).days > 365:
            meta["notice"] = "Page update over 365 days old. " + NOTICE
        if skipped:
            meta["notice"] += f" Skipped {len(skipped)} place rows: " + ", ".join(skipped)
        if args.place is None:
            meta["additional_rates"] = fallback
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, str(exc), meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {LICENCE} | updated {meta['latest_data']} NZ | {meta['returned']}/{meta['total']} places")
        print(meta["notice"])
        print(" | ".join(HEADERS))
        for row in data["results"]:
            print(" | ".join(row.values()))
        for term, definition in meta["rate_key"].items():
            print(term, definition, sep=" — ")
        if "additional_rates" in meta:
            extra = meta["additional_rates"]
            print("Additional rates if", " OR ".join(extra["conditions"]))
            print("Interest", extra["interest"], "Dividends", extra["dividends"], "Royalties", extra["royalties"])
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
