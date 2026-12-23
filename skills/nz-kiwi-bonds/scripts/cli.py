#!/usr/bin/env python3
"""Canonical Python CLI for nz-kiwi-bonds."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://debtmanagement.treasury.govt.nz/individual-investors/kiwi-bonds/kiwi-bond-interest-rates"
PUBLISHER = "New Zealand Debt Management (The Treasury)"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


HOST = "debtmanagement.treasury.govt.nz"
TERMS = ("6 months", "1 year", "2 years", "4 years")


def one(pattern, text):
    matches = set(re.findall(pattern, text))
    if len(matches) != 1:
        raise ValueError("Missing or conflicting Kiwi Bond date or notice link")
    return matches.pop()


def read_table(page):
    tables = re.findall(r"<table\b[^>]*>.*?</table>", page, re.S)
    if len(tables) != 1 or page.count("<table") != 1:
        raise ValueError("Expected one Kiwi Bond rates table")
    table = ET.fromstring(tables[0].replace("&nbsp;", " "))
    if ([e.tag for e in table] != ["thead", "tbody"] or len(table[0]) != 1 or
            [e.text for e in table[0][0]] != ["Maturity", "Rate"]):
        raise ValueError("Unexpected Kiwi Bond headings")
    rates = {}
    for row in table[1]:
        if row.tag != "tr" or len(row) != 2 or row[0].tag not in ("th", "td") or row[1].tag != "td":
            raise ValueError("Unexpected Kiwi Bond row")
        term, rate = [" ".join("".join(c.itertext()).split()) for c in row]
        if term == "12 months":
            term = "1 year"
        match = re.fullmatch(r"([0-9]{1,2}\.[0-9]{2}) percent per annum", rate)
        if term in rates or not match:
            raise ValueError("Duplicate maturity or unexpected annual rate")
        rates[term] = match[1]
    if set(rates) != set(TERMS):
        raise ValueError("Missing or unfamiliar Kiwi Bond maturity")
    return rates


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts=[HOST], timeout=10, max_bytes=1_000_000)


def meta(url):
    return provenance(url, PUBLISHER, licence=LICENCE)


def lookup(argv):
    parser = ArgumentParser(description="Treasury Kiwi Bond rates and effective date", allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    url = SOURCE_URL
    try:
        parser.parse_args(argv)
        page = fetch(url)
        info = meta(url)
        rates = read_table(page)
        stamp = one(r'<div class="page__field-last-updated">\s*<time [^>]+>([^<]+)</time>', page)
        updated = datetime.strptime(stamp, "%A, %d %B %Y").date()
        if not 0 <= (datetime.now(NZ).date() - updated).days <= 365:
            raise ValueError(f"Stale or future Kiwi Bond page update {updated}")
        path = one(r'href="(/investor-resources/changes-kiwi-bond-interest-rates[-a-z0-9]*)"', page)
        url = f"https://{HOST}{path}"
        notice = fetch(url)
        notice_info = meta(url)
        if read_table(notice) != rates:
            raise ValueError("Kiwi Bond page and change notice disagree on rates")
        date_text = one(r"effective from (\d{1,2} [A-Za-z]+ \d{4})\.", notice)
        effective = datetime.strptime(date_text, "%d %B %Y").date()
        if effective > updated:
            raise ValueError("Notice effective after the rate page update, current rates uncertain")
        notice_info.update(latest_data=effective.isoformat())
        info.update(latest_data=updated.isoformat(), notice=notice_info, timezone="Pacific/Auckland",
                    total=len(rates), paging_complete=True)
        return result_envelope([dict(maturity=term, percent_per_annum=rates[term],
                                     effective_from=effective.isoformat()) for term in TERMS], info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta(url))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta(url), retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, str(exc), meta(url))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"Kiwi Bonds | all {info['total']} maturities | effective from {info['notice']['latest_data']} NZ")
        for r in data["results"]:
            print(f"{r['maturity']:<9} {r['percent_per_annum']}% per annum")
        print(f"{PUBLISHER} ({LICENCE}) | rate page updated {info['latest_data']}")
        for source in (info, info["notice"]):
            print(f"{source['source_url']} retrieved {source['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
