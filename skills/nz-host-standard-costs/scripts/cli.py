#!/usr/bin/env python3
"""Read Inland Revenue standard costs for boarders and short-stay guests."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = ("https://www.ird.govt.nz/property/renting-out-residential-property/"
        "residential-rental-income-and-paying-tax-on-it/rules-for-working-out-rental-income-and-expenses/")
URLS = {
    "boarders": ROOT + "standard-cost-method-for-boarders-and-home-stay-students",
    "short-stay": ROOT + "short-stay-standard-cost-for-renting-out-your-home-or-its-rooms",
}
PUBLISHER = "Inland Revenue"
LICENCE = "© Crown copyright, Inland Revenue, CC BY 4.0 with exceptions"


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def normalise(text):
    """Fold typography for comparisons, keeping separators and signs."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = re.sub("[‘’‛ʻʼ'\"“”]", "", text)
    return " ".join(re.sub("[‐‑‒–—―−]", "-", text).casefold().split())


def host_kind(value):
    key = " ".join(normalise(value).replace("-", " ").split())
    if key in ("boarder", "boarders") or re.fullmatch(r"home ?stay(?: students?)?", key):
        return "boarders"
    if key in ("short stay", "short stays", "shortstay"):
        return "short-stay"
    raise argparse.ArgumentTypeError("Expected boarders, home-stay or short-stay")


def boarding_details(page):
    examples = {}
    sections = re.findall(r"<h3>([^<]*)</h3>(.*?)(?=<h[23]>)", page, re.S)
    for group in ("Weekly", "Annual housing", "Annual transport"):
        title = group + " standard costs"
        bodies = [body for heading, body in sections if normalise(plain(heading)) == title.lower()]
        if len(bodies) != 1:
            raise ValueError(f"Missing or repeated {title}")
        if group == "Weekly":
            weekly = bodies[0]
        listing = re.search(r"<ul>(.*?)</ul>", bodies[0], re.S)
        items = [plain(li) for li in re.findall(r"<li>(.*?)</li>", listing[1], re.S)] if listing else []
        if not items or not all(items):
            raise ValueError(f"Missing examples for {title}")
        examples[title] = items
    timing = [plain(p) for p in re.findall(r"<p>(.*?)</p>", weekly, re.S)
              if "usually set the rate" in normalise(plain(p))]
    if len(timing) != 1:
        raise ValueError("Missing or repeated weekly rate timing")
    return weekly, dict(cost_examples=examples, rate_timing=timing[0])


def stay_details(section):
    lists = re.findall(r"<ul>(.*?)</ul>", section, re.S)
    if len(lists) != 2:
        raise ValueError("Changed short-stay application section")
    items, records = [[plain(li) for li in re.findall(r"<li>(.*?)</li>", body, re.S)] for body in lists]
    if (len(items) != 5 or len(records) != 2 or not all(items + records)
            or "income year" not in normalise(items[0]) or "each room" not in normalise(items[1])):
        raise ValueError("Incomplete short-stay application notes")
    return " ".join(items[:2]), dict(application=items[2:], records=records)


def has_paging(page):
    # A rel attribute may contain several space-separated link types.
    values = re.findall(r"""\brel\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", page, re.I)
    return any({"prev", "next"}.intersection(html.unescape(v.strip("'\"")).lower().split()) for v in values)


def parse(page, kind, today):
    if "</html>" not in page or has_paging(page):
        raise ValueError("Incomplete or paginated IRD page")
    dates = re.findall(r'<span class="ir-latest-date-value">([^<]+)</span>', page)
    if len(dates) != 1:
        raise ValueError("Missing or repeated IRD update date")
    updated = datetime.strptime(dates[0], "%d %b %Y").date()
    if updated > today:
        raise ValueError("Future IRD update date")
    board = kind == "boarders"
    heading = ("Who can use the standard cost method for boarders and home-stay students" if board
               else "Rules for using the short-stay standard-cost method")
    sections = re.findall(r"<h2>(.*?)</h2>(.*?)(?=<h2>)", page, re.S)
    groups = [body for title, body in sections if normalise(plain(title)) == normalise(heading)]
    if len(groups) != 1:
        raise ValueError("Missing or repeated IRD conditions")
    rules = [plain(li) for li in re.findall(r"<li>(.*?)</li>", groups[0], re.S)]
    if (len(rules) != (7 if board else 10) or not all(rules)
            or groups[0].count("<li") != len(rules)):
        raise ValueError("Changed or incomplete IRD conditions")

    if board:
        weekly, details = boarding_details(page)
        text = plain(weekly)
        pattern = (r"the rate for the ([0-9]{4})-([0-9]{4}) income year is (\S+)\. "
                   r"this rate applies for each boarder or home-stay student you have, up to a maximum of 4\.")
        labels = ["boarder or home-stay student"]
        unit = "NZD per person per week"
    else:
        parts = [body for title, body in sections
                 if normalise(plain(title)) == "applying the short-stay standard-cost method"]
        if len(parts) != 1 or plain(parts[0]).count("$") > 2:
            raise ValueError("Missing or ambiguous rate section")
        text, details = stay_details(parts[0])
        pattern = (r"^the short-stay standard-cost rates for the ([0-9]{4})-([0-9]{2}|[0-9]{4}) income year are "
                   r"((?:\S+ )?)per night for homeowners and "
                   r"((?:\S+ )?)when youre not the homeowner\. the rates apply for each room\.$")
        labels = ["homeowner", "non-homeowner"]
        unit = "NZD per room per night"
    # Keep raw price tokens intact so folding apostrophes cannot turn $6’5 into $65.
    if text.count("$") > len(labels):
        raise ValueError("Ambiguous rate section")
    pieces = re.split(r"(\$\S*)", text)
    comparable = " ".join(part if part.startswith("$") else normalise(part) for part in pieces)
    if re.findall("[0-9]+", comparable) != re.findall("[0-9]+", text):
        raise ValueError("Malformed digits in standard cost section")
    match = re.search(pattern, comparable.strip())
    if not match:
        raise ValueError("Unexpected rate, unit or year format")
    start, end, *amounts = match.groups()
    year = int(start) + 1
    if str(year)[-len(end):] != end:
        raise ValueError("Inconsistent IRD year")
    year_end = date(year, 3, 31)
    if updated < year_end:
        raise ValueError("Inconsistent update date")
    rows, skipped = [], []
    for label, amount in zip(labels, amounts, strict=True):
        amount = amount.strip()
        if not re.fullmatch(r"\$[1-9][0-9]*(?:\.[0-9]{2})?", amount):
            skipped.append(label)
            continue
        rows.append(dict(income_year=f"{start}-{end}", category=label, amount=amount[1:], unit=unit))
    if not rows:
        raise ValueError(f"No readable standard costs for {', '.join(skipped)}")
    return updated.isoformat(), rules, rows, year_end, skipped, details


def lookup(argv, today=None):
    today = today or datetime.now(NZ).date()
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("kind", type=host_kind, choices=URLS, help="home-stay is an alias for boarders")
    parser.add_argument("--json", action="store_true")
    url = URLS["boarders"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.kind]
        body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.ird.govt.nz"}, timeout=10, max_bytes=500_000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Redirect changed the source page")
        page = body.decode("utf-8")
        updated, rules, rows, year_end, skipped, details = parse(page, args.kind, today)
        meta = provenance(url, PUBLISHER, licence=LICENCE, latest_data=updated)
        meta.update(total=len(rows) + len(skipped), returned=len(rows), paging_complete=True,
                    skipped=len(skipped), skipped_rows=skipped, **details,
                    conditions=rules, timezone="Pacific/Auckland")
        if (today - year_end).days > 480:
            meta["warning"] = "Latest listed year ended over 480 days ago."
        return result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        return error_envelope(code, message, provenance(url, PUBLISHER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"Inland Revenue | {meta['returned']} of {meta['total']} standard costs")
        if meta.get("warning"):
            print(meta["warning"])
        if meta["skipped"]:
            print(f"Skipped {meta['skipped']} categories: {', '.join(meta['skipped_rows'])}")
        for r in data["results"]:
            print(f"{r['income_year']}  {r['category']}  {r['amount']} {r['unit']}")
        print("IRD conditions")
        for note in meta["conditions"]:
            print("-", note)
        if "cost_examples" in meta:
            for title, examples in meta["cost_examples"].items():
                print(title, "|", ", ".join(examples))
            print(meta["rate_timing"])
        else:
            print("Applying the short-stay method")
            for item in meta["application"]:
                print("-", item)
            print("Income records")
            for item in meta["records"]:
                print("-", item)
        print(f"{meta['source_url']} | Updated {meta['latest_data']} | Retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
