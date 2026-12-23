#!/usr/bin/env python3
"""Find trophy and medal listings in the 2026 New Zealand Cheese Awards."""
import argparse
from collections import Counter
from datetime import date
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.cheeseloversnz.co.nz/nz-champions-of-cheese-awards/2026"
OWNER = "Cheese Lovers NZ"
# Integrity check for this fixed historical edition, not a count of distinct cheeses.
COUNTS = dict(champion=3, category=20, special=2, gold=46, silver=48, bronze=79)
HEADINGS = ["Champion Trophies", "Category Trophies", "Special Awards"]


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c) and c not in "'’")


def trophies(section):
    parts = re.split(r"<h4\b[^>]*>(.*?)</h4>", section, flags=re.S)
    if [clean(h) for h in parts[1::2]] != HEADINGS:
        raise ValueError("Trophy headings changed")
    for award, group in zip(("champion", "category", "special"), parts[2::2]):
        for item in re.findall(r"<li>(.*?)</li>", group, re.S):
            winners = re.findall(r"<strong>(.*?)</strong>", item, re.S)
            if len(winners) != 1:
                raise ValueError("Ambiguous trophy winner")
            winner = clean(winners[0]).rstrip(",")
            sponsor, _, category = clean(item.split("</strong>")[1]).partition(" - ")
            if not winner or not sponsor or not category:
                raise ValueError("Missing winner, sponsor or trophy category")
            yield dict(award=award, category=category, winner=winner, sponsor=sponsor)


def medals(level, section):
    columns = re.findall(r'<div class="sqs-html-content"[^>]*>(.*?)</div>', section, re.S)
    if len(columns) != 2:
        raise ValueError("Expected two columns of medal results")
    for column in columns:
        category = None
        for raw in re.findall(r"<p\b[^>]*>(.*?)</p>", column, re.S):
            text = clean(raw)
            if not text:
                continue
            if "<strong>" in raw:
                if "," in text:
                    raise ValueError("Unexpected category formatting")
                category = text
                continue
            if not category or not all(part.strip() for part in text.partition(",")):
                raise ValueError("Missing medal class or winner")
            yield dict(award=level, category=category, winner=text)


def parse(data):
    data = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", data, flags=re.S | re.I)
    dates = re.findall(r'<time class="dt-published[^"]*" datetime="([^"]+)"', data)
    if (len(dates) != 1 or date.fromisoformat(dates[0]).year != 2026 or "</html>" not in data
            or "\ufffd" in data or not re.search(r"<h1\b[^>]*>New Zealand Cheese Awards 2026</h1>", data)):
        raise ValueError("Missing or unexpected 2026 awards article")
    body, end, _ = data.partition("New Zealand Cheese Awards 2026</h1>")[2].partition("</article>")
    sections = re.split(r'<img\b[^>]*?data-src="[^"]*Awards_Logo_2026_([A-Za-z]+)\.png"[^>]*>', body)
    if not end or [s.lower() for s in sections[1::2]] != ["trophy", "gold", "silver", "bronze"]:
        raise ValueError("Incomplete article or changed award logos")
    rows = list(trophies(sections[2]))
    for level, section in zip(sections[3::2], sections[4::2]):
        rows.extend(medals(level.lower(), section))
    if Counter(r["award"] for r in rows) != COUNTS or body.count("</li>") != sum(COUNTS[k] for k in ("champion", "category", "special")):
        raise ValueError("Results differ from the verified 2026 section counts")
    if len({(r["award"], r["category"], r["winner"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate award listing")
    return rows, dates[0]


def fetch():
    return parse(nzfetch.fetch_text(SOURCE, timeout=12, max_bytes=3_000_000,
                                    allowed_hosts={"www.cheeseloversnz.co.nz"}))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--award", type=str.lower, choices=list(COUNTS))
    parser.add_argument("--search", help="substring of winner or award class")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold(args.search.strip()) if args.search is not None else ""
        if args.search is not None and not term:
            raise InputError("Supply a cheese, winner or class")
        entries, published = fetch()
        rows = [r for r in entries if (not args.award or r["award"] == args.award)
                and (term in fold(r["winner"]) or term in fold(r["category"]))]
        if not rows:
            raise InputError("No matching listing in the 2026 results")
        meta = provenance(SOURCE, OWNER, licence="Copyright Cheese Lovers NZ", latest_data=published)
        meta.update(edition=2026, published=published, total=len(rows), listing_count=len(entries),
                    paging_complete=True)
        result = result_envelope(rows, meta)
    except InputError as exc:
        result = error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", provenance(SOURCE, OWNER),
                                retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", provenance(SOURCE, OWNER))
    except ValueError as exc:
        result = error_envelope(6, str(exc), provenance(SOURCE, OWNER))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        print(f"NZ Cheese Awards 2026 — {len(rows)} of {len(entries)} listings (complete article)")
        for row in rows:
            sponsor = f" (sponsor: {row['sponsor']})" if "sponsor" in row else ""
            print(row["award"], row["category"], row["winner"] + sponsor, sep=" — ")
        print(SOURCE, "published", published, "retrieved", meta["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
