#!/usr/bin/env python3
"""Canonical Python CLI for nz-child-support-tables."""
from __future__ import annotations

import argparse
import html
import unicodedata
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.ird.govt.nz/child-support/how-much-you-might-get-or-pay/child-age-and-spending-levels"
PUBLISHER = "Inland Revenue"
LICENCE = "Crown copyright, CC BY 4.0"


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


AGES = {"under13": "Children aged 12 and under", "13plus": "Children aged 13 and over"}
HEADINGS = ["1 child", "2 children", "3 or more children"]
NOTICE = ("IRD expenditure inputs only. These amounts do not state a parent's payment. "
          "For mixed ages see IRD's separate instructions on using both tables with the total child count.")
MONEY = r"\$[1-9]\d{0,2}(?:,\d{3})+"
RATE = r"[1-9]\d? cents for each dollar"


def plain(text, *, keep_dashes=False):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", "-" if keep_dashes else " ", text).casefold().split())


def age_key(value):
    term = plain(value)
    if term in ("under 13", "under13", "12 and under", plain(AGES["under13"])):
        return "under13"
    if term in ("13 plus", "13plus", "13+", "13 and over", plain(AGES["13plus"])):
        return "13plus"
    return value


def child_heading(value):
    term = plain(value, keep_dashes=True)
    if term.startswith("-") or term.endswith("-"):
        raise argparse.ArgumentTypeError("Choose a positive child count")
    term = " ".join(term.replace("-", " ").split())
    if re.fullmatch(r"[1-9][0-9]{0,2}", term):
        return HEADINGS[min(int(term), 3) - 1]
    for heading in HEADINGS:
        if term == heading:
            return heading
    if term in ("3+", "3 or more"):
        return HEADINGS[2]
    raise argparse.ArgumentTypeError("Choose 1, 2 or 3+ children")


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def bands(block, age, skipped):
    options = re.findall(r'<option value="(-?\d+)">(.*?)</option>', block, re.S)
    tables = re.findall(r'data-attr-vignette-conditional-text="(\d+)">\s*(<table.*?</table>)', block, re.S)
    if ([key for key, _ in options] != ["-1", "0", "1", "2", "3", "4", "5"]
            or sorted(key for key, _ in tables) != list("012345") or block.count("<table") != 6
            or block.count("<option") != 7 or "If the income is between" not in text(block)):
        raise ValueError("Missing or repeated IRD income ranges or tables")
    lower = "$0.00"
    rows = []
    for key, label in options[1:]:
        band = text(label)
        pattern = re.escape(lower) + (" and over" if key == "5" else " to (" + MONEY + ")")
        match = re.fullmatch(pattern, band)
        if not match:
            raise ValueError("Income ranges missing or discontinuous")
        try:
            table = ET.fromstring(dict(tables)[key])
            headers = [" ".join(c.itertext()).strip() for c in table.findall("./thead/tr/th")]
            values = [" ".join(c.itertext()).strip() for c in table.findall("./tbody/tr/td")]
            if (headers != HEADINGS or len(values) != 3 or len(table.findall(".//tr")) != 2
                    or len(table.findall(".//td")) != 3 or len(table.findall(".//th")) != 3):
                raise ValueError("Changed age table columns")
            rule = MONEY + " plus " + RATE + " over " + re.escape(lower)
            if key == "0":
                rule = RATE
            elif key == "5":
                rule = MONEY
            if not all(re.fullmatch(rule, value) for value in values):
                raise ValueError("Missing or inconsistent expenditure text")
            rows.append(dict(age_group=age, income_band=band, expenditure=dict(zip(HEADINGS, values))))
        except (ValueError, ET.ParseError) as exc:
            skipped.append(f"{age}, {band}: {exc}")
        if key != "5":
            high = int(match[1][1:].replace(",", ""))
            if high <= float(lower[1:].replace(",", "")):
                raise ValueError("Reversed range")
            lower = f"${high + 1:,}"
    if not rows:
        raise ValueError(f"No verifiable expenditure entries for {age}")
    return rows, [text(label) for _, label in options[1:]]


def parse(page, today):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I) or page.count("<table") != 12:
        raise ValueError("Incomplete or changed IRD tables")
    stamp, = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    updated = datetime.strptime(stamp, "%d %b %Y").date()
    body = text(page)
    (year, first, last), = re.findall(
        r"Spending tables for (\d{4}) These child expenditure tables are used in the child support "
        r"formula for (1 April \d{4}) to (31 March \d{4})\.", body)
    start, end = [datetime.strptime(s, "%d %B %Y").date() for s in (first, last)]
    if not (start <= today and start.year + 1 == end.year == int(year)
            and updated <= today):
        raise ValueError(f"Check effective period {first} to {last} and last update {stamp}")
    if ("Using the tables for different age groups" not in body
            or "total number of children (regardless of age)" not in body):
        raise ValueError("Check mixed-age conditions")
    blocks = re.findall(r'<div class="vignette-conditional-component-title">([^<]+)</div>\s*'
                        r'<section class="vignette-conditional ">(.*?)</section>', page, re.S)
    if [text(title) for title, _ in blocks] != list(AGES.values()):
        raise ValueError("Missing or changed age groups")
    skipped = []
    (young, first_ranges), (older, other_ranges) = [bands(block, text(title), skipped) for title, block in blocks]
    if first_ranges != other_ranges:
        raise ValueError("Different income ranges across tables")
    return updated.isoformat(), start.isoformat(), end.isoformat(), young + older, skipped


def lookup(argv):
    parser = ArgumentParser(description="IRD child support spending tables", allow_abbrev=False)
    parser.add_argument("--age", choices=AGES, type=age_key)
    parser.add_argument("--children", type=child_heading, metavar="1|2|3+", help="published child count column")
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=15, max_bytes=500_000, allowed_hosts={"www.ird.govt.nz"})
        if final.partition("#")[0].removesuffix("/") != SOURCE_URL:
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        updated, start, end, rows, skipped = parse(page, today)
        selected = [r for r in rows if not args.age or r["age_group"] == AGES[args.age]]
        if args.children:
            for row in selected:
                row["expenditure"] = {args.children: row["expenditure"][args.children]}
            meta["child_count_heading"] = args.children
        meta.update(latest_data=updated, timezone="Pacific/Auckland", currency="NZD",
                    applies_from=start, applies_to=end, table_year=end[:4], table_total=12, notice=NOTICE,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total=6 if args.age else 12, returned=len(selected), paging_complete=True)
        if (today - date.fromisoformat(updated)).days > 450 or today.isoformat() > end:
            meta["notice"] = "Schedule expired or page update over 450 days old. " + NOTICE
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Check IRD spending tables: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"IRD child expenditure {meta['table_year']} | {meta['applies_from']} to {meta['applies_to']} NZ | "
              f"{meta['returned']} of {meta['total']} selected bands | NZD")
        print(meta["notice"])
        if meta["partial"]:
            print("Partial, skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        print("Age group | Income band | " + " | ".join(data["results"][0]["expenditure"]))
        for row in data["results"]:
            print(row["age_group"], row["income_band"], *row["expenditure"].values(), sep=" | ")
        print(f"{PUBLISHER} ({LICENCE}) updated {meta['latest_data']}")
        print(f"{SOURCE_URL} retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
