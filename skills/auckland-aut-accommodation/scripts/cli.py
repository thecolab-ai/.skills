#!/usr/bin/env python3
"""Read room agreements and other fee tables for AUT City and North campuses."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from html import unescape
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from nztime import NZ
from provenance import provenance, result_envelope, error_envelope

HOST = "www.aut.ac.nz"
URL = "https://" + HOST + "/student-life/accommodation/fees-for-aut-student-accommodation"
OWNER = "Auckland University of Technology"
RIGHTS = "AUT copyright. Fair dealing for private research and study. Seek permission for other uses."
CAMPUSES = ("city", "north")
COLUMNS = {"room": ["Agreement", "Dates", "Weekly rate", "Total"], "other": ["Fee", "Amount", "Notes"]}
UNSAFE = re.compile(r"\bhidden\b|display\s*:\s*none|line-through|visibility\s*:\s*collapse|"
                    r"opacity\s*:\s*0\b|<(/?)(del|strike|s|template|script|style|noscript)\b|"
                    r"rowspan|colspan|<!--|\ufffd", re.I)
NOTE = ("NZD. Dates in Pacific/Auckland. Room totals as published. Other charges may apply. "
        "Variable and optional fees without prices are unknown. No payment schedule or availability.")


def require(ok):
    if not ok:
        raise ValueError("Unexpected AUT accommodation page or fee table")


def clean(cell):
    value = re.sub(r'</?(?:p|em|strong)>|<br\s*/?>|<a\s+[^>]*>|</a>', " ", cell)
    require("<" not in value and value.strip())
    value = " ".join(unescape(value).split())
    require(value)
    return value


PRICE = r"NZ\$(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
AMOUNT = PRICE + r"(?: (?:per|for) (?:\d+-week )?[A-Za-z -]+)?"
DAY = r"\d{1,2} [A-Z][a-z]{2}"


def check_dates(value, year):
    # The first day sometimes omits its year. Validate against the fee year
    # without changing the displayed date or calculating the length of stay.
    if value.startswith("Semester"):
        ranges = re.fullmatch(r"Semester 1: (.+) Semester 2: (.+)", value)
        require(ranges)
        spans = ranges.groups()
    else:
        spans = [value]
    previous = None
    for span in spans:
        match = re.fullmatch(fr"({DAY})(?: (20\d\d))? [-–] ({DAY} 20\d\d)", span)
        require(match)
        day, start_year, last = match.groups()
        start = datetime.strptime(day + " " + (start_year or year), "%d %b %Y")
        end = datetime.strptime(last, "%d %b %Y")
        require(start.year == int(year) and start < end and end.year <= start.year + 1
                and (previous is None or start > previous))
        previous = end


def fee_rows(block, kind, campus, heading, skipped):
    """Match both the displayed column order and the accessibility header references."""
    require(block.count("<table") == 1 and block.count("</table>") == 1)
    top, body = block.split("<tbody>")
    require(not UNSAFE.search(unescape(top)))
    head, = re.findall(r"<thead>\s*<tr>(.*?)</tr>\s*</thead>", top, re.S)
    cols = re.findall(r'<th id="([^"]+)">(.*?)</th>', head, re.S)
    ids = [key for key, _ in cols]
    require(len(ids) == len(set(ids)) == head.count("<th") and
            [clean(v) for _, v in cols] == COLUMNS[kind])
    data, = re.findall(r"^(.*?)</tbody>\s*</table>", body, re.S)
    rows = re.findall(r"<tr\b.*?</tr>", data, re.S)
    require(rows and len(rows) == data.count("<tr") == data.count("</tr>"))
    candidates = []
    for pos, row in enumerate(rows, 1):
        label = f"{campus} {kind} row {pos}"
        try:
            require(not UNSAFE.search(unescape(row)))
            cells = re.findall(r'<td headers="([^"]+)">(.*?)</td>', row, re.S)
            require(row.count("<td") == row.count("</td>") == len(ids) and [key for key, _ in cells] == ids)
            title, *fields = [clean(v) for _, v in cells]
            label += " " + title
            record = dict(campus=campus, room_heading=heading, kind=kind, name=title)
            if kind == "room":
                dates, weekly, total = fields
                check_dates(dates, heading[:4])
                require(all(re.fullmatch(PRICE, v) for v in (weekly, total)))
                record.update(dates=dates, weekly_rate=weekly, total=total)
            else:
                amount, notes = fields
                require(amount in ("Varies", "Optional") or
                        all(re.fullmatch(AMOUNT, part) for part in amount.split(" / ")))
                record.update(amount=amount, notes=notes)
            candidates.append((label, record))
        except ValueError:
            skipped.append(label)
    names = Counter(r["name"].casefold() for _, r in candidates)
    result = []
    for label, record in candidates:
        if names[record["name"].casefold()] != 1:
            skipped.append(label + " (duplicate)")
        else:
            result.append(record)
    return result


def parse(page, selected, now):
    require(page.count("<h1>Fees for AUT student accommodation</h1>") == 1
            and page.count("</html>") == 1)
    empty_page.no_next_page(page)
    stamp, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    require(modified.tzinfo is not None and modified <= now)
    warnings, skipped, result = [], [], []
    if now - modified > timedelta(days=365):
        warnings.append("Page modified over a year ago. Current fees unknown.")
    for campus in CAMPUSES:
        if selected and campus != selected:
            continue
        try:
            section, = re.findall(
                f'<h2 id="{campus}">What are the fees for AUT {campus.title()} Campus accommodation\\?</h2>'
                r'(.*?)(?=<h2\b|</html>)', page, re.S)
            intro, heading, rooms, other, fees, payment, _ = re.split(r"<h3>([^<]+)</h3>", section, maxsplit=3)
            require(not UNSAFE.search(intro) and other == "Other fees" and payment == "Payment options"
                    and re.fullmatch(r"20\d\d room fees(?: \([^)]+\))?", heading))
        except ValueError:
            skipped.append(campus + " campus section")
            continue
        if int(heading[:4]) < now.year:
            warnings.append(f"{campus} fee year has passed. Current fees unknown.")
        for kind, block in (("room", rooms), ("other", fees)):
            try:
                result.extend(fee_rows(block, kind, campus, heading, skipped))
            except ValueError:
                skipped.append(f"{campus} {kind} table")
    if not result:
        raise ValueError("No verifiable AUT fees")
    return result, stamp, skipped, warnings


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--campus", choices=CAMPUSES)
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence=RIGHTS)
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=20, max_bytes=2000000, same_page=True)
        rows, stamp, skipped, warnings = parse(page, args.campus, datetime.now(NZ))
        info = provenance(URL, OWNER, licence=RIGHTS, latest_data=stamp)
        info.update(returned=len(rows), room_count=sum(r["kind"] == "room" for r in rows),
                    other_count=sum(r["kind"] == "other" for r in rows), paging_complete=True,
                    partial=bool(skipped or warnings), skipped=skipped, skipped_count=len(skipped),
                    warnings=warnings, note=NOTE)
        return result_envelope(rows, info)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        msg = "AUT blocked access. Try a home connection." if code == 4 else str(exc)
        return error_envelope(code, msg, meta, retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Unable to verify AUT accommodation tables or update date", meta)


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], URL, m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, URL, "modified", m["latest_data"], "retrieved", m["retrieved_at"])
        print(m["returned"], "rows.", NOTE)
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], *m["warnings"])
        for r in doc["results"]:
            if r["kind"] == "room":
                details = [r["dates"], r["weekly_rate"] + " weekly", r["total"] + " total"]
            else:
                details = ["Other fee", r["amount"], r["notes"]]
            print(r["campus"], r["room_heading"], r["name"], *details, sep=" | ")
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
