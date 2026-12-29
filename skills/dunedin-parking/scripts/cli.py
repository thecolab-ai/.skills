#!/usr/bin/env python3
"""Read Dunedin's covered building and off-street car park tables separately."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from collections import Counter

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from nztime import NZ
import nzfetch

URL = "https://www.dunedin.govt.nz/services/parking/where-you-can-park/off-street-car-parking-options"
OWNER = "Dunedin City Council"
ZONE = "Pacific/Auckland"
NOTICE = ("Fees in NZD, GST inclusive. Blank fees unknown. Hours and fee tables differ in names "
          "and coverage. Preserve each label and any stated billing interval. No live vacancy information.")
HOURS = {
    "buildings": ["Car park building", "Location", "Opening hours", "Maximum stay", "Long stay parking"],
    "lots": ["Off-street car park", "Location", "Opening hours", "Maximum stay"],
}
RATES = {
    "buildings": ["Car park building", "Mon-Fri", "Saturday", "Sunday"],
    "lots": ["Off-street car parks", "Mon-Fri 9am and 6pm", "Saturday 9am and 6pm", "Sunday"],
}
EXPECTED = {"buildings": (5, 5), "lots": (5, 8)}

# The rel attribute can contain several space-separated link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s>]))""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def table_rows(body):
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", body, re.S):
        cells = [clean(cell) for _, cell in re.findall(r"<(td|th)\b[^>]*>(.*?)</\1>", row, re.S)]
        if not cells or len(cells) != len(re.findall(r"<t[dh]\b", row)) or len(cells) != len(re.findall(r"</t[dh]>", row)):
            cells = cells[:1] + [""]  # Keep the label for reporting, never shift columns.
        rows.append(cells)
    if not rows or len(rows) != body.count("<tr"):
        raise ValueError("Incomplete parking table")
    return rows


def parking_tables(hours, rates, kind, period, skipped):
    header = HOURS[kind]
    if list(map(plain, hours[0])) != list(map(plain, header)) or rates[0] != ["", period + " (GST Inclusive)"]:
        raise ValueError("Unexpected hours columns or fee year")
    rates = rates[1:]
    notes = []
    if kind == "buildings":
        if (rates[0] != ["Parking Operations"] or len(rates[-1]) != 1 or len(rates[-2]) != 1
                or "Long stay parks" not in rates[-2][0] or "public holidays" not in rates[-1][0]):
            raise ValueError("Parking building fee notes missing")
        notes = [r[0] for r in rates[-2:]]
        rates = rates[1:-2]
    if list(map(plain, rates[0])) != list(map(plain, RATES[kind])) or (len(hours) - 1, len(rates) - 1) != EXPECTED[kind]:
        raise ValueError("Unexpected parking fee columns or row counts")
    rows = []
    for label, table in (("hours", hours), ("fees", rates)):
        columns = header if label == "hours" else RATES[kind]
        names = Counter(plain(r[0]) for r in table[1:])
        start = len(rows)
        for position, row in enumerate(table[1:], 1):
            problem = None
            if len(row) != len(table[0]) or not plain(row[0]) or names[plain(row[0])] > 1:
                problem = "Incomplete or duplicate car park row"
            elif label == "hours":
                if not all(row) or not re.search(r"\d(?:am|pm)", row[2]):
                    problem = "Missing or unreadable hours"
            else:
                for index, value in enumerate(row[1:], 1):
                    if not value and kind == "buildings" and plain(row[0]) == "wall street" and index > 1:
                        continue
                    if value != "Free" and not re.search(r"\$\d+\.\d{2}\b", value):
                        problem = "Missing or unreadable parking fee"
                        break
            if problem:
                skipped.append(dict(table=label, position=position, name=row[0] or None, reason=problem))
                continue
            rows.append(dict(table=label, fields={k: v or None for k, v in zip(columns, row)}))
        if len(rows) == start:
            raise ValueError(f"No verifiable parking {label} rows")
    return rows, notes


def parse(page, kind, today, skipped=None):
    if "</html>" not in page or "\ufffd" in page or NEXT_LINK.search(page):
        raise ValueError("Incomplete or paginated parking information")
    stamp, = re.findall(r'<div class="article-date">Last updated: ([^<]+)</div>', page)
    updated = datetime.strptime(stamp, "%d %b %Y %I:%M%p").date()
    if updated > today:
        raise ValueError(f"Future parking page dated {updated}")
    start = today.year if today.month >= 7 else today.year - 1
    period = f"{start}/{(start + 1) % 100:02d}"
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if len(tables) != 4 or page.count("<table") != 4:
        raise ValueError("Unexpected parking tables")
    offset = 0 if kind == "buildings" else 2
    rows, notes = parking_tables(table_rows(tables[offset]), table_rows(tables[offset + 1]), kind, period,
                                 skipped if skipped is not None else [])
    # Keep the app restrictions with the payment methods, including the library exception.
    intro = re.search(r"<p>(All of our car park buildings .*?)</p>", page, re.S)
    if intro and kind == "buildings":
        notes.append(clean(intro[1]))
    payment = re.search(r"<p>You can pay for parking using:</p>\s*<ul>\s*"
                        r"((?:<li>(?:[^<]|</?(?:a|strong|em|span)\b[^>]*>)+</li>\s*)+)</ul>", page)
    if payment and clean(payment[1]):
        notes.append("You can pay for parking using: " + clean(payment[1]))
    elif intro or "You can pay for parking using" in page:
        notes.append("Payment methods could not be verified. Check the council page.")
    if kind == "lots":
        plate = re.search(r"<h2>Off-street car parks</h2>\s*<p>(Our off-street car parks use .*?)</p>", page, re.S)
        if plate:
            notes.append(clean(plate[1]))
    tail = page.rsplit("</table>", 1)[1]
    exit_note, holiday = re.findall(r"<p>(Vehicles can still exit.*?)</p>\s*<p>(.*?)</p>", tail, re.S)[0]
    if "off-street car parks" not in exit_note or "public holidays" not in holiday:
        raise ValueError("Missing exit or holiday conditions")
    if (today - updated).days > 365:
        notes.append("Page over a year old. Confirm prices and hours with the council.")
    return rows, notes + [clean(exit_note), clean(holiday)], updated.isoformat(), period


def lookup(kind):
    body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.dunedin.govt.nz"}, timeout=18, max_bytes=2_000_000)
    if final not in (URL, URL + "/"):
        raise ValueError("Unexpected redirect away from the requested page.")
    page = body.decode("utf-8")
    skipped = []
    rows, notes, date, period = parse(page, kind, datetime.now(NZ).date(), skipped)
    meta = provenance(URL, OWNER, licence="Council copyright", latest_data=date)
    meta.update(total=len(rows) + len(skipped), returned=len(rows), skipped=skipped,
                skipped_count=len(skipped), partial=bool(skipped), paging_complete=True, group=kind, fee_year=period, notes=notes,
                timezone=ZONE, warning=NOTICE)
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("group", choices=list(HOURS))
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        data = lookup(args.group)
    except (ValueError, KeyError, IndexError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        message = f"Parking details unknown. {exc}"
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}. Parking details unknown."
            if code == 4 and not exc.limited:
                message += " The site may refuse cloud servers. Try a home connection."
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['total']} rows | {meta['group']} | {meta['fee_year']} | {ZONE} | {NOTICE}")
        print(*meta["notes"], sep="\n")
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(row["table"], *(f"{k}: {v or 'unknown'}" for k, v in row["fields"].items()), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
