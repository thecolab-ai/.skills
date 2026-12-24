#!/usr/bin/env python3
"""Read the Hamilton City Libraries borrowing and service fee tables."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "hamiltonlibraries.co.nz"
URL = f"https://{HOST}/about/fees-and-charges"
CREDIT = "© Hamilton City Libraries. No open licence identified."
HEADERS = ["Collection", "Loan period", "Charge for loan period", "Daily Overdue Fee"]
LOANS = ("Adults", "Children and Young Adults")
OTHER = "Other charges"
MEMBER = "Subscription memberships for non-Hamilton residents or ratepayers"
COMPUTERS = "Computers, Printing, and Wi-Fi (APNK)"
ROOMS = "Meeting Rooms"
MAKER = "Auaha Makerspace"
DOLLARS = r"\$\d+(?:\.\d{2})?"
AMOUNT = r"(?:" + DOLLARS + r"|\d+c)"
NOTE = ("Published table only. Keep n/a distinct from Free. Amounts on request or in linked schedules are unknown. "
        "Check the source for conditions and later changes.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def withdrawn(value):
    return re.search(r"<(?:s|strike|del|script|img)\b|line-through|display:\s*none|\shidden\b", value, re.I) or "�" in text(value)


def service_rate(group, name, rate):
    if group == ROOMS:
        if name == "After hours bookings":
            return rate.startswith("Price on request.")
        pattern = rf"Non-profit organisation: {DOLLARS} per hour\. Commercial organisation: {DOLLARS} per hour\."
    elif group == MEMBER:
        pattern = (DOLLARS + " per month" if name == "Visitor membership" else
                   rf"{DOLLARS} per 6 months {DOLLARS} per 12 months")
    elif name == "A4 Printing":
        pattern = rf"{AMOUNT} per black-and-white side {AMOUNT} per colour side"
    elif name.startswith("Photocopying - "):
        pattern = rf"{AMOUNT} per A4 side, {AMOUNT} per A3 side"
    elif name.startswith("Reservations (Holds)"):
        pattern = rf"Free|{DOLLARS} \(upon collection of item\)"
    else:
        pattern = (rf"Free(?: \d+ minute session)?|{DOLLARS}(?: per (?:hour|30 mins))?|"
                   rf"The first half hour is free\. {DOLLARS} for every additional half hour|"
                   r"Price on request|View details [^$]+|Replacement cost - see [^$]+")
    return re.fullmatch(pattern, rate)


def read_table(table, loans, skipped, counts):
    pattern = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S)
    blocks = pattern.findall(table)
    if (not blocks or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>")
            or text(pattern.sub("", table))):
        raise ValueError("Incomplete fee table")
    rows, headings = [], []
    group = None
    for pos, block in enumerate(blocks, 1):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
        values = list(map(text, cells))
        if loans and pos == 1:
            if values != HEADERS or withdrawn(block) or "span=" in block:
                raise ValueError("Changed borrowing columns")
            continue
        if "colspan=" in block:
            if len(values) != 1 or f'colspan="{4 if loans else 2}"' not in block or withdrawn(block):
                raise ValueError("Unverifiable fee group")
            group = values[0] or None
            if group:
                headings.append(group)
            continue
        if not loans and len(values) == 2 and values[0] in (COMPUTERS, ROOMS, MAKER):
            group = values[0] if not values[1] and not withdrawn(block) else None
            if not group:
                skipped.append(f"Service heading {pos}: {values[0]}")
            continue
        if not loans and group != MEMBER and "<ul" not in block:
            group = OTHER
        issue = f"{'Loans' if loans else 'Services'} row {pos}: {values[0] if values else 'unknown'}"
        if group and values:
            counts[group, values[0].casefold()] += 1
        if (len(cells) != (4 if loans else 2) or not all(values) or not group or withdrawn(block)
                or len(cells) != block.count("<td") or len(cells) != block.count("</td>") or "rowspan" in block):
            skipped.append(issue)
            continue
        if loans:
            name, period, rate, overdue = values
            valid = (re.fullmatch(r"\d+ days|n/a|PressReader: n/a Libby: choice of \d+ or \d+ days", period)
                     and re.fullmatch(rf"Free|{DOLLARS}", rate) and re.fullmatch(rf"n/a|{AMOUNT} per day", overdue))
        else:
            name, rate = values
            period = overdue = None
            valid = (("<ul" in block) == (group in (COMPUTERS, ROOMS, MAKER)) and service_rate(group, name, rate))
        if valid:
            rows.append(dict(group=group, item=name, charge=rate, loan_period=period, daily_overdue_fee=overdue))
        else:
            skipped.append(issue)
    if tuple(headings) != (LOANS if loans else (OTHER, MEMBER)):
        raise ValueError("Changed fee groups")
    return rows


def parse(page, now):
    if ("<h1>Fees and charges</h1>" not in page or "</html>" not in page or page.count("<table") != 2
            or re.search(r"""rel=['"]next|pagination|load more""", page, re.I)):
        raise ValueError("Incomplete or paged library fee schedule")
    header, = re.findall(r'<h4[^>]*>[^\n]*?Fees and charges valid from [^\n]*?</h4>', page)
    start = f"July {now.year - int(now.month < 7)}"
    if withdrawn(header) or text(header) != "Fees and charges valid from " + start:
        raise ValueError("Stale, future or changed fee year")
    schedule = page.split(header, 1)[1].split("</main>")[0]
    table = re.compile(r"<table\b[^>]*>(.*?)</table>", re.S)
    borrowing, services = table.findall(schedule)
    if text(table.sub("", schedule)):
        raise ValueError("Unexpected conditions outside fee tables")
    skipped = []
    counts = Counter()
    rows = read_table(borrowing, True, skipped, counts) + read_table(services, False, skipped, counts)
    unique = []
    for row in rows:
        if counts[row["group"], row["item"].casefold()] != 1:
            skipped.append(f"Duplicate in {row['group']}: {row['item']}")
        else:
            unique.append(row)
    if not unique:
        raise ValueError("No verifiable library charges")
    return start, unique, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of the item or group")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, "Hamilton City Libraries", licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        term = " ".join((args.search or "").casefold().split())
        if args.search is not None and not term:
            raise Invalid("Supply a nonblank search")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=700000)
        start, rows, skipped = parse(page, nztime.now())
        selected = [r for r in rows if any(term in r[k].casefold() for k in ("item", "group"))]
        meta.update(latest_data=start[-4:] + "-07", valid_from=start, timezone="Pacific/Auckland", currency="NZD",
                    total=len(rows) + len(skipped), returned=len(selected), partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped, paging_complete=True, warning=NOTE)
        if not selected:
            if skipped:
                raise ValueError("No verified match in partial table")
            raise Invalid("No matching item or group")
        return result_envelope(selected, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, m["retrieved_at"], data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "rows on one page. NZD from", m["valid_from"], m["timezone"])
        print(NOTE)
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in data["results"]:
            print(row["group"], row["item"], row["charge"], sep=" | ")
            if row["loan_period"]:
                print("Loan period", row["loan_period"], "| Daily overdue fee", row["daily_overdue_fee"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
