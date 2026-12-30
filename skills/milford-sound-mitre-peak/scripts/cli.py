#!/usr/bin/env python3
"""Read published Mitre Peak Cruises visitor information."""
import argparse
import html
import re
import json
from pathlib import Path
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://www.mitrepeak.com/milford-sound-packages/"
OWNER = "Mitre Peak Cruises"
LICENCE = "Copyright Mitre Peak Cruises. No open licence identified."
TERMS = "https://www.mitrepeak.com/terms-and-conditions/"
PACKAGES = {
    "cruise": ("cruise-only-from-milford-sound", "Cruise Only from Milford Sound"),
    "track": ("milford-sound-cruise-milford-track", "Milford Sound Cruise & Milford Track"),
    "walk": ("coach-cruise-walk-from-te-anau", "Milford Sound Coach, Cruise & Walk from Te Anau"),
    "coach": ("coach-cruise-coach-from-queenstown", "Milford Sound Coach & Cruise from Queenstown"),
    "fly": ("fly-cruise-fly-from-queenstown-with-mitre-peak-cruises", "Milford Sound Cruise & Scenic Flight"),
    "coach-fly": ("coach-cruise-fly-from-queenstown-with-mitre-peak-cruises", "Milford Sound Coach, Cruise & Fly"),
    "heli": ("heli-cruise-heli-from-queenstown", "Milford Sound Cruise & Scenic Heli Flight"),
}
SCOPE = ("Undated listings. Pacific/Auckland time. NZD including GST. Age ranges and infant prices "
         "can conflict with the general terms. Final price, departures and availability unknown.")


def check(page):
    if (not page.rstrip().endswith("</html>") or re.search(r'\brel\s*=\s*["\x27]?next\b|pagination|\ufffd', page, re.I)):
        raise ValueError("Missing or paginated Mitre Peak page")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def conditions(page):
    check(page)
    money, = re.findall(r"<p>(All prices stated[^<]+)</p>", page)
    child, = re.findall(r"<li>(Child rate applies[^<]+)</li>", page)
    infant, = re.findall(r"<li>(Children [^<]+paying adult\.)</li>", page)
    if "New Zealand Dollars and include Goods and Services Tax" not in money:
        raise ValueError("Currency or tax terms changed")
    return [text(item) for item in (money, child, infant)]


def fare_table(panel, expected_size):
    chunks = panel.split('class="customer-type prices__list"')[1:]
    if len(chunks) != expected_size:
        raise ValueError("Changed number of prices")
    table = {}
    for chunk in chunks:
        block = chunk.partition("</p>")[0]
        for heading in re.findall(r"<h3>([^<]+)</h3>", block):
            table.setdefault(text(heading), []).append(block)
    return table


def fare(table, label):
    # Each category must occur exactly once in each display, in any order.
    block, = table.get(label, [])
    category, = re.findall(r"<h3>([^<]+)</h3>", block)
    ages, = re.findall(r'<h4 class="customer-type-subtitle subtitle">([^<]+)</h4>', block)
    currency, = re.findall(r'<span class="price__currency-symbol">([^<]*)</span>', block)
    amount, = re.findall(r'<span class="price__amount">([^<]+)</span>', block)
    if (text(category) != label or not text(ages)
            or not ((not currency and amount == "Free")
                    or (currency == "NZ$" and re.fullmatch(r"[0-9]+(?:\.[0-9]{2})?", amount)))):
        raise ValueError("Changed package age band or price")
    return dict(category=label, ages=text(ages), price=currency + amount)


def trip_details(panel):
    # Stay within the package description, before the related trips.
    body = re.split(r"<h[1-6]\b[^>]*>\s*Related", panel, maxsplit=1, flags=re.I)[0]
    highlights = []
    for item in re.findall(r"<li\b[^>]*>(.*?)</li>", body, re.S):
        value = text(item)
        if re.match(r"^(?:\d+(?:\.\d+)?[- ]hour (?:cruise|guided Milford Track walk)\b"
                    r"|Complimentary pick-ups from |Complimentary tea and coffee|Complimentary wifi)", value, re.I):
            highlights.append(value)
    walks = re.search(r"Walks are easy with maximum duration \d+ minutes\.", text(body))
    if walks:
        highlights.append(walks[0])
    return highlights


def parse(page, package):
    check(page)
    title, = re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    quick, = re.findall(r'<ul class="quick-details">(.*?)</ul>', page, re.S)
    if plain(text(title)) != plain(PACKAGES[package][1]):
        raise ValueError("Wrong package")
    pairs = re.findall(r'<span class="label quick-details-label">([^<]+)</span>([^<]+)</div>', quick)
    details = {text(k).removesuffix(":"): text(v) for k, v in pairs}
    keys = ["Departs from", "Departs at", "Duration", "Ages"]
    if package == "cruise":
        keys[1:2] = ["October - April - Departs at", "May - September - Departs at"]
    if package == "coach":
        keys[3] = "All Ages"
    if package == "coach-fly":
        keys[2] = "Departs"  # Published label for the full-day value.
    if ([plain(k) for k in details] != [plain(k) for k in keys]
            or not all(details.values()) or quick.count("<li") != len(keys)):
        raise ValueError("Changed Quick Details")
    details = dict(zip(keys, details.values()))
    panels = page.split('class="customer-types-prices-table prices"')[1:]
    labels = ["Adult", "Child"] if package in ("track", "walk") else ["Adult", "Child", "Infant"]
    if len(panels) != 2 or page.count('class="price__amount"') > 2 * len(labels):
        raise ValueError("Expected two price displays")
    left, right = [fare_table(panel, len(labels)) for panel in panels]
    rows, skipped = [], []
    for label in labels:
        try:
            row = fare(left, label)
            if row != fare(right, label):
                raise ValueError("Conflicting package price displays")
        except ValueError:
            skipped.append(label)
            continue
        rows.append(row)
    if not any(row["price"].startswith("NZ$") for row in rows):
        raise ValueError("No matching verified NZD fares")
    return rows, details, skipped, trip_details(panels[1])


def fetch_text(url, **opts):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **opts)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() not in {expected.netloc, expected.netloc + ":443"}
            or actual.path.rstrip("/") != expected.path.rstrip("/") or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("package", type=lambda s: plain(s).replace(" ", "-"), choices=PACKAGES)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        slug, title = PACKAGES[args.package]
        url += slug + "/"
        opts = dict(allowed_hosts={"www.mitrepeak.com"}, timeout=15)
        rows, details, skipped, highlights = parse(fetch_text(url, **opts), args.package)
        terms = conditions(fetch_text(TERMS, **opts))
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Check package or terms: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data="unknown")
        meta.update(package=title, total=len(rows) + len(skipped), returned=len(rows), partial=True,
                    paging_complete=not skipped, trip_details=highlights,
                    quick_details=details, terms_url=TERMS, general_terms=terms,
                    timezone="Pacific/Auckland", scope=SCOPE)
        if skipped:
            meta.update(skipped=len(skipped), skipped_rows=skipped)
            meta["scope"] += f" Skipped {len(skipped)} unverified fares: {', '.join(skipped)}."
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(title, meta["scope"], f"{len(rows)} prices", sep="\n")
            for key, value in details.items():
                print(key, value, sep=" | ")
            for item in highlights:
                print(item)
            for row in rows:
                print(row["category"], row["ages"], row["price"], sep=" | ")
            print(url, "General terms", *terms, TERMS, "Retrieved " + meta["retrieved_at"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
