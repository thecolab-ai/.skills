#!/usr/bin/env python3
"""Read Island Direct sailing columns and ticket prices."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

HOST = "islanddirect.co.nz"
BASE = "https://islanddirect.co.nz/"
TERMS = BASE + "terms-of-service/"
LICENCE = "© Island Direct. No commercial use. " + TERMS
DAYS = ("monday", "tue-wed", "thu-fri", "saturday", "sun-holidays")
HEADERS = ("Tues & Wed", "Thurs & Fri", "Saturday", "Sunday & Public Holidays")
PORTS = {"auckland": 17, "waiheke": 18}
FARES = [(["Ticket Type", "One Way", "Round Trip", ""], 10),
         (["Multi-Pass", "", "Total", ""], 3), (["Monthly Pass", "", "Total", ""], 3)]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def day_group(value):
    day = plain(value)
    for group, names in zip(DAYS, (
            ("mon", "monday"), ("tue", "tues", "tuesday", "wed", "wednesday", "tues & wed"),
            ("thu", "thur", "thurs", "thursday", "fri", "friday", "thurs & fri"),
            ("sat", "saturday"), ("sun", "sunday", "public holiday", "public holidays", "sunday & public holidays"))):
        if day == plain(group) or day in names:
            return group
    return day


def fare_phrase(value):
    phrase = plain(re.sub(r"[()*]", " ", value))
    return re.sub(r"\bsuper gold\b", "supergold", phrase)


WITHDRAWN = re.compile(r"<(?:del|s|strike)\b|\bhidden\b|display\s*:\s*none|line-through", re.I)


def coverage(page, skipped):
    spans = re.findall(r'<div class="above-header-location">\s*<img[^>]*>\s*(<span\b[^>]*>[^<]+</span>)', page)
    locations = {text(span) for span in spans if not WITHDRAWN.search(span)}
    terminal = locations.pop() if len(locations) == 1 else None
    return dict(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                auckland_terminal=terminal if terminal and "Auckland" in terminal else None)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


class PagingGuard(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if any(k == "rel" and v and "next" in v.casefold().split() for k, v in attrs):
            raise ValueError("Unexpected pagination")


def tables(page):
    guard = PagingGuard()
    guard.feed(page)
    guard.close()
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<!--.*?-->|<(script|style|svg|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if re.search(r"""pagination|load[- ]more|next page|[?&]page=""", page, re.I):
        raise ValueError("Unexpected pagination")
    blocks = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if not blocks or len(blocks) != page.count("<table"):
        raise ValueError("Missing or incomplete tables")
    return page, blocks


CELL = re.compile(r"<t[dh]\b[^>]*>.*?</t[dh]>", re.S)


def cells(table, count, *, timetable=False):
    lines = re.findall(r"<tr\b.*?</tr>", table, re.S)
    if len(lines) != count + 1 or len(lines) != table.count("<tr") or "rowspan" in table:
        raise ValueError("Check number of rows")
    result = []
    for line in lines:
        parts = CELL.findall(line)
        values = [None if WITHDRAWN.search(part) else text(part) for part in parts]
        if (len(parts) != line.count("<td") + line.count("<th")
                or WITHDRAWN.search(CELL.sub("", line)) or (not timetable and None in values)):
            values = []
        result.append(values)
    return result


def sailings(page, port, day):
    page, blocks = tables(page)
    headings = re.findall(r"<h4\b[^>]*>\s*Departure Times: (\w+)\s*</h4>\s*<div[^>]*>(.*?)</div>", page, re.S)
    if len(blocks) != 2 or [p.lower() for p, _ in headings] != list(PORTS):
        raise ValueError("Missing port")
    if len(re.findall(r"Departure Times:.*?<table", page, re.S)) != 2:
        raise ValueError("Unpaired departure tables")
    season, = re.findall(r'href="[^"]+/(Summer-\d{4}_\d{2})-A4\.pdf"', page)
    year = datetime.now(NZ).year
    start, end = map(int, season.removeprefix("Summer-").split("_"))
    if end != (start + 1) % 100 or year < start:
        raise ValueError("Unverified timetable season")
    warnings = ["Season from linked PDF filename. Effective dates unknown. Check the operator for changes, "
                "public holidays and specific sailing dates. A listed time does not confirm service or seats."]
    if year > start + 1:
        warnings.append("Past season. This timetable may be out of date.")
    rows, skipped = [], []
    for (name, duration), table in zip(headings, blocks):
        headers, *body = cells(table, PORTS[name.lower()], timetable=True)
        if (headers != ["Monday" if name == "Auckland" else "Mon", *HEADERS]
                or not re.fullmatch(r"\d+ - \d+ Mins", text(duration))
                or "colspan" in table or not any(len(r) == len(DAYS) for r in body)):
            raise ValueError("Unrecognised timetable")
        if name.lower() != port:
            continue
        column = DAYS.index(day)
        header = headers[column]
        seen = set()
        for index, row in enumerate(body, 1):
            where = f"{name} {header} row {index}"
            if len(row) != len(DAYS):
                skipped.append(where + " (unverified cells)")
                continue
            value = row[column]
            if value is None:
                skipped.append(where + " (unverified cell)")
                continue
            if value == "-":
                continue
            # These two empty HTML cells were dashes in the summer 2026/27 PDF.
            if (not value and season == "Summer-2026_27" and name == "Auckland"
                    and day == "tue-wed" and row[0] in ("4:15 PM", "6:15 PM")):
                note = "Empty timetable cells omitted. The summer PDF showed dashes there at verification."
                if note not in warnings:
                    warnings.append(note)
                continue
            if value in seen or not re.fullmatch(r"(?:[1-9]|1[012]):[0-5]\d [AP]M", value):
                skipped.append(f"{where} ({value or 'blank'})")
                continue
            seen.add(value)
            if value.startswith("12:") and value.endswith("AM") and index > 1:
                warnings.append("After-midnight time printed after evening departures. Confirm the calendar date.")
            rows.append(dict(departure_port=name, day_group=header, time=value, duration=text(duration)))
    if not rows:
        raise ValueError("No verifiable departures in the selected column")
    return rows, dict(season=season, warnings=warnings, **coverage(page, skipped))


def matches_fare(row, query):
    if query and not fare_phrase(query):
        # A literal footnote marker or age bracket is searchable on its own.
        return query in plain(row["ticket"])
    ticket, section = fare_phrase(row["ticket"]), fare_phrase(row["section"])
    if query in ticket or query in section:
        return True
    # Match the ticket fragment independently of trailing ages or trip counts.
    return (query.removeprefix(section + " ") in ticket
            or query.removesuffix(" " + section) in ticket
            or query in ticket + " " + section or query in section + " " + ticket)


def fares(page, query):
    page, blocks = tables(page)
    if len(blocks) != len(FARES):
        raise ValueError("Unexpected fare sections")
    conditions, = re.findall(r"FARE CONDITIONS</strong></p>(.*?)</div>", page, re.S)
    notes = text(conditions)
    if not all(s in notes for s in ("availability", "multi-pass", "Monthly", "*Waiheke Locals Day", "**SuperGold")):
        raise ValueError("Incomplete ticket conditions")
    rows, skipped = [], []
    for (header, count), table in zip(FARES, blocks):
        actual, *body = cells(table, count)
        ticket = header[0] == "Ticket Type"
        if actual != header:
            raise ValueError("Changed headers")
        names = [plain(r[0]) for r in body if r]
        for index, row in enumerate(body, 1):
            amounts = row[1:-1]
            if (len(row) != (4 if ticket else 3) or not plain(row[0]) or names.count(plain(row[0])) != 1
                    or row[-1] not in ("Walk Up", "Buy Now") or amounts[-1] in ("", "-")
                    or not all(re.fullmatch(r"\$\d+(?:\.\d{1,2})?|FREE|-?", a) for a in amounts)):
                skipped.append(f"{header[0]} row {index}" + (f" ({row[0]})" if row and row[0] else ""))
                continue
            labels = header[1:3] if ticket else header[2:3]
            prices = dict(zip(labels, (None if a in ("", "-") else a for a in amounts)))
            rows.append(dict(section=header[0], ticket=row[0], prices=prices, sales_label=row[-1]))
    matches = [r for r in rows if matches_fare(r, query)]
    if not matches and skipped:
        raise ValueError("Unreadable fares prevent confirming matches")
    if not matches:
        raise InputError("No matching ticket or pass on the fares page")
    return matches, dict(listed=len(rows) + len(skipped), **coverage(page, skipped), currency="NZD", conditions=notes, terms_url=TERMS,
                         warnings=["Undated NZD prices including GST. Null means no listed price. "
                                   "See full terms for eligibility, card, change and refund restrictions."])


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
        expect_json=False)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != "https" or received.hostname != requested.hostname
            or received.path.removesuffix("/") != requested.path.removesuffix("/")
            or received.query):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    times = commands.add_parser("times", allow_abbrev=False)
    times.add_argument("--from", dest="port", required=True, type=plain, choices=PORTS)
    times.add_argument("--day", required=True, type=day_group, choices=DAYS)
    tickets = commands.add_parser("fares", allow_abbrev=False)
    tickets.add_argument("query", nargs="?", help="part of a ticket or section name")
    for command in (times, tickets):
        command.add_argument("--json", action="store_true")
    url = BASE + "timetable/"

    def meta():
        return provenance(url, "Island Direct", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        if args.command == "fares":
            url = BASE + "fares/"
            query = fare_phrase(args.query or "")
            if not query and re.fullmatch(r"\*+|[()]", plain(args.query)):
                query = plain(args.query)
            if args.query is not None and not query:
                raise InputError("Supply a ticket or section name")
        page = fetch_page(url)
        if args.command == "times":
            rows, info = sailings(page, args.port, args.day)
        else:
            rows, info = fares(page, query)
        return result_envelope(rows, dict(meta(), total=len(rows), latest_data=None,
                                          timezone="Pacific/Auckland", paging_complete=True, **info))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify timetable season, rows or fare conditions. Check source.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{licence} | {source_url} | retrieved {retrieved_at}".format(**info))
        if info["auckland_terminal"]:
            print("Auckland terminal", info["auckland_terminal"])
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        if "season" in info:
            print("{season} | {total} departures | Pacific/Auckland".format(**info))
            if result["results"]:
                print("From {departure_port} | {day_group} | {duration}".format(**result["results"][0]))
            print(", ".join(row["time"] for row in result["results"]))
        else:
            print("{total} of {listed} tickets and passes | Pacific/Auckland".format(**info))
            for row in result["results"]:
                print(row["section"], row["ticket"], *(k + " " + (v or "unknown") for k, v in row["prices"].items()),
                      row["sales_label"], sep=" | ")
            print(info["conditions"])
        for warning in info["warnings"]:
            print(warning)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
