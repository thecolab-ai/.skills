#!/usr/bin/env python3
"""Read Auckland Night Markets weekly venues and starting stall fees in Auckland."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "www.aucklandnightmarkets.co.nz"
ROOT = "https://" + HOST
LOCATIONS = ROOT + "/locations"
PRICING = ROOT + "/pricing"
OWNER = "Auckland Night Markets"
DAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY")
TIME = r"(?:1[0-2]|[1-9])(?::[0-5]\d)?\s*(?:am|pm)"
UNSAFE = re.compile(r"\ufffd|<(?:del|strike|s)\b|\bhidden\b|display\s*:\s*none|line-through", re.I)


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def normalise(value):
    return plain(value)


def weekday(value):
    name = plain(value).upper().removesuffix(".")
    return next((d for d in DAYS if name == d[:3]), name)


def content(page):
    if page.count("</html>") != 1:
        raise ValueError("Incomplete page")
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"""pagination|""" + NEXT_REL + r"""|load[- ]more|next page|[?&]page=""", page, re.I):
        raise ValueError("Unexpected pagination")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    if re.search(r"unable to load|service unavailable|access denied|under maintenance", text(main), re.I):
        raise ValueError("Page unavailable")
    return main.replace("\u200b", "")


def locations(page):
    main = content(page)
    paragraphs = re.findall(r"<p\b[^>]*>.*?</p>", main, re.S)
    lines = list(filter(None, map(text, paragraphs)))
    unsafe = {text(p) for p in paragraphs if UNSAFE.search(p)}
    if (unsafe.intersection((*DAYS, "AUCKLAND:", "HAMILTON:"))
            or text(main) != " ".join(lines) or lines[:1] != ["AUCKLAND:"]
            or lines.count("AUCKLAND:") != 1 or lines.count("HAMILTON:") != 1):
        raise ValueError("Unrecognised location sections")
    days, rows = [], []
    for line in lines[1:lines.index("HAMILTON:")]:
        if line in DAYS:
            days.append(line)
            continue
        venue, _, hours = line.partition(":")
        if not days:
            raise ValueError("Incomplete venue")
        rows.append(dict(day=days[-1], venue=venue.strip(), hours="" if line in unsafe else hours.strip()))
    if tuple(days) != DAYS:
        raise ValueError("Missing venues or changed day headings")
    # A missing block cannot establish a weekday with no listed venues.
    empty_lists = {text(p) for p in re.findall(
        r"<p\b[^>]*>((?:(?!</p>).)*)</p>\s*<ul\b[^>]*>\s*</ul>", main, re.S)}
    if rows and not any(row["hours"] for row in rows):
        raise ValueError("Missing opening hours")
    if set(DAYS) - {row["day"] for row in rows} - empty_lists:
        raise ValueError("Missing weekday list")
    return rows


def other_fees(main, skipped):
    extras = {}
    for label in ("Promotional Stalls", "Game Stalls"):
        paragraphs = [p for p in re.findall(r"<p\b[^>]*>.*?</p>", main, re.S)
                      if re.match(label + r"\b", text(p), re.I)]
        if not paragraphs:
            continue
        value = text(paragraphs[0]).partition(":")[2].strip().removesuffix(".")
        if (len(paragraphs) != 1 or UNSAFE.search(paragraphs[0])
                or not re.match(label + r"\s*:", text(paragraphs[0]), re.I)
                or not re.fullmatch(r"\$[1-9]\d*(?:\.\d\d)? \+ GST|POA", value)):
            skipped.append(label)
        else:
            extras[label] = value
    return extras


def fee_cells(record):
    pairs = re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", record, re.S)
    values = [text(body) for _, body in pairs]
    if (len(values) != len(re.findall(r"<t[dh]\b", record))
            or len(values) != len(re.findall(r"</t[dh]>", record))
            or text(record) != " ".join(filter(None, values))):
        # A readable location still makes a second price for that key ambiguous.
        return values[:1]
    return values


def add_fees(rows, page):
    main = content(page)
    # Conditions in the introduction apply to both starting-price columns.
    notes = " ".join(text(p) for p in re.findall(r"<p\b[^>]*>.*?</p>", main, re.S)
                     if not UNSAFE.search(p))
    if not all(fragment in notes for fragment in (
        "All prices exclude GST.", "standard stall setup of 2.5m × 5m",
        "per market day and include access to power (unless otherwise noted)",
        "Pricing may vary for different stall sizes", "Prices are subject to change during special events")):
        raise ValueError("Recheck fee conditions")
    (attrs, table), = re.findall(r"<table\b([^>]*)>(.*?)</table>", main, re.S)
    records = re.findall(r"<tr\b[^>]*>.*?</tr>", table, re.S)
    cells = [fee_cells(tr) for tr in records]
    header = attrs + "".join(records[:2])
    if (UNSAFE.search(header) or re.search(r"\bcolspan\s*=", header, re.I)
            or re.search(r"\browspan\s*=", table, re.I)
            or len(cells) != table.count("<tr") or len(cells) != table.count("</tr>") or cells[:2] != [
            ["DAY / LOCATION", "FOOD", "GENERAL"], ["", "Starting from", "Starting from"]]):
        raise ValueError("Unrecognised fee table")
    if not rows and text(table) != " ".join(text(record) for record in records):
        raise ValueError("Unrecognised fee rows")
    fees, skipped = {}, []
    for i, record in enumerate(cells[2:], 1):
        location = record[0] if record else ""
        day, _, name = re.sub(r"\s+[-\u2010-\u2015\u2212]\s+", " - ", location, count=1).partition(" - ")
        if (day, name) == ("SUNDAY", "Chartwell"):
            continue
        if day not in DAYS or not plain(name):
            skipped.append(location or f"Fee row {i}")
            continue
        key = day, plain(name)
        if (key in fees or len(record) != 3 or UNSAFE.search(records[i + 1])
                or re.search(r"\bcolspan\s*=", records[i + 1], re.I)
                or not all(re.fullmatch(r"\$[1-9]\d*(?:\.\d\d)?\+?|FULL|POA", c) for c in record[1:])):
            fees[key] = None
        else:
            fees[key] = (name, *record[1:])
    listed_days = {r["day"] for r in rows}
    if any(day not in listed_days for day, _ in fees):
        raise ValueError("Fee contradicts empty weekday")
    candidates = [[k for k in fees if r["day"] == k[0] and (plain(r["venue"]) + " ").startswith(k[1] + " ")]
                  for r in rows]
    uses = Counter(key for keys in candidates for key in keys)
    for row, keys in zip(rows, candidates):
        day, venue = row["day"], row["venue"]
        fee = fees[keys[0]] if len(keys) == 1 and uses[keys[0]] == 1 else None
        if (not fee or "\ufffd" in venue
                or not re.fullmatch(rf"{TIME} (?:to )?(?:late|{TIME})|temporarily closed", plain(row["hours"]))):
            skipped.append(f"{day} - {venue or 'unnamed venue'}")
            continue
        name, food, general = fee
        row.update(market=name, food_from=food, general_from=general)
    skipped.extend(f"Unmatched fee {day} - {name}" for day, name in fees if (day, name) not in uses)
    return other_fees(main, skipped), skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("venue", nargs="?", help="part of an Auckland venue name")
    parser.add_argument("--day", type=weekday, choices=DAYS, help="weekday or three-letter abbreviation")
    parser.add_argument("--json", action="store_true")
    url = LOCATIONS
    sources = []

    def meta():
        return dict(provenance(url, OWNER, licence="© Auckland Night Markets"), sources=sources)

    def fetch():
        page = fetch_text(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_000_000)
        sources.append(dict(url=url, retrieved_at=meta()["retrieved_at"], latest_data=None))
        return page

    try:
        args = parser.parse_args(argv)
        query = normalise(args.venue or "")
        if args.venue is not None and not query:
            raise InputError("Supply a non-empty venue name")
        rows = locations(fetch())
        url = PRICING
        extras, skipped = add_fees(rows, fetch())
        url = LOCATIONS
        selected = [r for r in rows if "market" in r and (not args.day or r["day"] == args.day)
                    and query in normalise(r["venue"])]
        empty = [day for day in DAYS if not any(r["day"] == day for r in rows)]
        coverage = dict(listed=len(rows), partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped and not selected:
            return error_envelope(6, "No verified match in incomplete listings", dict(meta(), **coverage))
        if rows and not selected and args.day not in empty:
            raise InputError("No matching Auckland venue for this query")
        terms = ("Starting NZD per market day, excluding GST, for a 2.5m × 5m stall. "
                 "Power included unless noted. Fees may vary by setup, peak dates, holidays or events.")
        warnings = ["Weekly listings are undated. Late has no fixed end time. "
                    "Confirm holiday hours, cancellations, fees and availability with the operator.",
                    "At the 23 Dec 2026 check the About Us count differed from the detailed lists. "
                    "Kelston used Countdown on Locations and Woolworths on the homepage."]
        if empty:
            warnings.append(f"No Auckland venues listed for {', '.join(empty)}. Market operation unknown.")
        return result_envelope(selected, dict(meta(), total=len(selected), **coverage, other_stall_fees=extras,
                                              latest_data=None, timezone="Pacific/Auckland", currency="NZD",
                                              fee_terms=terms, paging_complete=True, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify weekly listings, fees or conditions. Check both pages.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
        return error["code"] if error else 0
    info = result["meta"]
    if info.get("partial"):
        print(f"Skipped {info['skipped_count']}:", ", ".join(info["skipped"]), file=sys.stderr)
    if error:
        print(error["message"], file=sys.stderr)
    else:
        print("© {publisher} | {total} of {listed} Auckland venues | Pacific/Auckland".format(**info))
        for source in info["sources"]:
            print("{url} | retrieved {retrieved_at}".format(**source))
        print(info["fee_terms"])
        for label, fee in info["other_stall_fees"].items():
            print(label, "|", fee)
        for warning in info["warnings"]:
            print(warning)
        for row in result["results"]:
            print("{day} | {venue} | {hours} | Food {food_from} | General {general_from}".format(**row))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
