#!/usr/bin/env python3
"""Canonical Python CLI for nz-ocr-bank-changes."""
from __future__ import annotations

import unicodedata
import html
import argparse
import json
import sys
import re
from collections import Counter
from datetime import datetime
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

from provenance import error_envelope, provenance, result_envelope

# HTML rel is a space-separated list of link types.
PAGING_LINK = re.compile(
    r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))"""
    r"""|\shref\s*=\s*["']?[^"'<>\s?#]*\?(?:[^"'<>\s#]*&(?:amp;)?)?page=\d""", re.I,
)

SOURCE_URL = "https://www.fma.govt.nz/library/reports-and-papers/ocr"
PUBLISHER = "Financial Markets Authority"
LICENCE = "Copyright Financial Markets Authority, CC BY 4.0 with exclusions"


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


NOTICE = ("FMA publication snapshot. Rates, changes and elapsed days as published. "
          "Current offers and eligibility unknown. A dash means no value supplied.")
HEADERS = ["Entity", "Product", "Pre OCR review interest rate", "Post OCR review interest rate",
           "Change %", "Effective date – New customers", "Days since RBNZ OCR review",
           "Effective date – Existing customers", "Days since RBNZ OCR review"]
BANKS = {"ANZ Bank New Zealand Limited": "ANZ", "ASB Bank Limited": "ASB", "Bank of New Zealand": "BNZ",
         "Kiwibank Limited": "Kiwibank", "SBS Bank": "SBS", "Southland Building Society": "SBS",
         "The Co-operative Bank Limited": "Co-operative", "TSB Bank Limited": "TSB",
         "Westpac New Zealand Limited": "Westpac"}
KINDS = {"mortgage": "Floating rate Mortgage", "savings": "On Call Savings account"}


def bank_name(value):
    key = plain(value)
    for entity, bank in BANKS.items():
        name = plain(entity).removesuffix(" limited")
        if key in (plain(bank), plain(entity), name, name.removeprefix("the ")):
            return bank
    raise argparse.ArgumentTypeError("Use a bank name or abbreviation from the FMA comparison")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(markup):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def effective(day, days, review):
    if (day, days) == ("—", "—"):
        return None
    date = datetime.strptime(day, "%d-%b-%y").date()
    require(re.fullmatch(r"-?\d+", days) and (date - review).days == int(days),
            "Date and elapsed days disagree")
    return dict(date=date.isoformat(), days_since_review=int(days))


def table_rows(source, kind, review):
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", source, re.S)
    require(len(lines) == source.count("<tr") == source.count("</tr>") == 10 and text(lines[0]) == KINDS[kind],
            "Unexpected OCR table title or size")
    headers = [text(s) for s in re.findall(r"<th\b[^>]*>(.*?)</th>", lines[1], re.S)]
    require(headers == HEADERS, "Effective dates or rate headers changed")
    cells = [[text(s) for s in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)] for line in lines[2:]]
    counts = Counter(BANKS.get(row[0]) for row in cells if row)
    rows, skipped = [], []
    for pos, (line, row) in enumerate(zip(lines[2:], cells), 1):
        # A missing first cell shifts the product into the entity position.
        name = row[0] if row and (len(row) == 9 or row[0] in BANKS) else None
        try:
            require(name in BANKS, "Unknown reporting bank")
            require(counts[BANKS[name]] == 1, "Duplicate reporting bank")
            require(line.count("<td") == line.count("</td>") == 9, "Incomplete rate row")
            rows.append(rate_row(row, kind, review))
        except ValueError as exc:
            skipped.append(dict(kind=kind, position=pos, entity=name, bank=BANKS.get(name), reason=str(exc)))
    return rows, skipped


def rate_row(cells, kind, review):
    require(len(cells) == 9 and all(cells) and not any("\ufffd" in c for c in cells), "Incomplete rate row")
    name, product, pre, post, change, date1, lag1, date2, lag2 = cells
    if product in ("No product available", "Information not submitted"):
        require(cells[2:] == ["—"] * 7, "Conflicting missing product data")
        pre = post = change = None
    else:
        require(all(re.fullmatch(r"[-+]?\d{1,2}(?:\.\d+)?%", v) for v in (pre, post, change)),
                "Missing rate or percentage")
        if pre != post:
            require("—" not in cells[5:], "Missing effective date for change")
    return dict(bank=BANKS[name], entity=name, kind=kind, product=product,
                before=pre, after=post, change=change, new_customers=effective(date1, lag1, review),
                existing_customers=effective(date2, lag2, review))


def parse(page, today):
    require("</html>" in page and not PAGING_LINK.search(page), "Incomplete FMA page")
    current, _ = page.split(">Historical Data<")
    stamp, = re.findall(r'<span class="published__text">([^<]+)</span>', current)
    published = datetime.strptime(stamp, "%d %B %Y").date()
    raw, = re.findall(r"RBNZ OCR announcement on (\d{1,2} \w+ \d{4})<", current)
    review = datetime.strptime(raw, "%d %B %Y" if len(raw.split()[1]) > 3 else "%d %b %Y").date()
    require(published <= today and 0 <= (published - review).days <= 14,
            "Future or inconsistent OCR dates")
    rate, = re.findall(r"Current RBNZ OCR (\d+(?:\.\d+)?%)<", current)
    moves = re.findall(r"</h5>\s*OCR\s+([+−-]?\d+(?:\.\d+)?%)\s*</div>", unescape(current))
    require(len(moves) <= 1, "Conflicting OCR changes")
    profiles = re.findall(r"<h5>Standard Consumer Profile: (.*?)</h5>\s*<p>(.*?)</p>", current, re.S)
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", current, re.S)
    require(len(tables) == current.count("<table") == len(profiles) == 2, "Expected two current comparisons")
    rows, skipped, criteria = [], [], {}
    for kind, table, (label, profile) in zip(KINDS, tables, profiles):
        require(text(label).casefold() == KINDS[kind].casefold() and len(text(profile)) >= 100,
                "Missing standard customer profile")
        criteria[kind] = text(profile)
        verified, invalid = table_rows(table, kind, review)
        rows.extend(verified)
        skipped.extend(invalid)
    return published.isoformat(), review.isoformat(), rate, moves[0] if moves else None, criteria, rows, skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = ArgumentParser(description=NOTICE, allow_abbrev=False)
    parser.add_argument("--bank", type=bank_name, choices=sorted(set(BANKS.values())),
                        help="Bank abbreviation or published entity name")
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--json", action="store_true")
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    try:
        args = parser.parse_args(argv)
        page = fetch_text(SOURCE_URL, timeout=20, max_bytes=2_000_000, allowed_hosts={"www.fma.govt.nz"})
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        today = datetime.now(NZ).date()
        published, review, rate, move, profiles, rows, skipped = parse(page, today)
        selected = [r for r in rows if (not args.bank or r["bank"] == args.bank)
                    and (not args.kind or r["kind"] == args.kind)]
        meta.update(latest_data=published, ocr_review=review, ocr_at_review=rate, ocr_change=move,
                    timezone="Pacific/Auckland",
                    profiles={k: v for k, v in profiles.items() if not args.kind or args.kind == k},
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total=len(rows) + len(skipped), returned=len(selected), paging_complete=True, notice=NOTICE)
        if (today - datetime.fromisoformat(published).date()).days > 100:
            meta["notice"] += " FMA publication over 100 days old. Later OCR changes may be missing."
        if skipped:
            names = ", ".join(f"{r['kind']} row {r['position']} ({r['entity'] or 'unknown'})" for r in skipped)
            meta["notice"] += f" Partial comparison. Skipped {len(skipped)}: {names}."
        if not selected:
            return error_envelope(6, "Cannot verify requested comparison. " + meta["notice"], meta)
        return result_envelope(selected, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5,
                              f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify FMA comparison: {exc}", meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(LICENCE, "published", meta["latest_data"], "NZ")
        print("OCR", meta["ocr_at_review"], "on", meta["ocr_review"], f"| {meta['returned']}/{meta['total']} rows")
        if meta["ocr_change"] is not None:
            print("OCR change", meta["ocr_change"])
        print(meta["notice"])
        for kind, description in meta["profiles"].items():
            print(kind, description)
        for row in data["results"]:
            print(row["entity"], row["kind"], row["product"], sep=" | ")
            print("  Pre", row["before"] or "—", "post", row["after"] or "—", "change", row["change"] or "—")
            for key in ("new_customers", "existing_customers"):
                item = row[key]
                print(" ", key.replace("_", " "), f"{item['date']} ({item['days_since_review']} days)" if item else "—")
        print(SOURCE_URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
