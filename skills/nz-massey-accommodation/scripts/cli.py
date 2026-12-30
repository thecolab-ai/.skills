#!/usr/bin/env python3
"""Read one Massey campus accommodation comparison and contract table."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Massey University"
HOST = "www.massey.ac.nz"
ROOT = "https://www.massey.ac.nz/student-life/accommodation/"
CAMPUSES = {"manawatu": "manawat%C5%AB-palmerston-north-halls",
            "auckland": "auckland-student-accommodation",
            "wellington": "wellington-student-accommodation"}
HTTP = dict(allowed_hosts={HOST}, timeout=12, max_bytes=2000000)
HIDDEN = re.compile(r'<(?:s|del|strike|template)\b|line-through|display\s*:\s*none|visibility\s*:\s*hidden|'
                    r'\shidden\b|aria-hidden="true"(?! class="table__fake-th")|\ufffd', re.I)
PRICE = r"\$[1-9]\d{0,2}(?:,\d{3})+(?:\.\d{2})?"


PAGING = re.compile(
    r"""<(?:a|link)\b[^>]*?(?:\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b|[?&](?:amp;)?(?:page|offset|start)=\d)""",
    re.I,
)


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def campus_name(text):
    name = plain(text)
    return "manawatu" if name == "palmerston north" else name


def hall_matches(query, hall):
    name = plain(hall).replace("&", "and")
    query = plain(query).replace("&", "and")
    if query in name:
        return True
    # In a shared column the last name carries the suffix for every member.
    group = re.fullmatch(r"(.+) (hall|court|apartment)s?", name.split(": ")[-1])
    if not group:
        return False
    members = re.split(r", | and ", group[1])
    return any(query in (member + " " + group[2], member + " " + group[2] + "s")
               for member in members)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def section(page, key):
    part, = re.findall(r'<h2 id="' + key + r'">.*?(?=<h2\b)', page)
    return part


def table(part):
    raw, = re.findall(r"<table\b.*?</table>", part)
    rows = re.findall(r"<tr\b.*?</tr>", raw)
    if (len(rows) < 2 or raw.count("<tr") != len(rows) or raw.count("</tr>") != len(rows)
            or HIDDEN.search(re.sub(r"<tr\b.*?</tr>", "", part)) or HIDDEN.search(rows[0])):
        raise ValueError("Incomplete or withdrawn accommodation table")
    headers = [clean(s) for s in re.findall(r"<th\b.*?</th>", rows[0])]
    if not headers or re.search(r"rowspan|colspan|<td\b", rows[0]):
        raise ValueError("Changed table header")
    return headers, rows[1:]


def cells(row):
    items = re.findall(r"<td\b.*?</td>", row)
    if (not items or len(items) != row.count("<td") or len(items) != row.count("</td>")
            or HIDDEN.search(re.sub(r"<td\b.*?</td>", "", row))):
        raise ValueError("Incomplete or withdrawn row")
    return items


def value(cell, header):
    (label, raw), = re.findall(
        r'<td class="table__td"> *<span aria-hidden="true" class="table__fake-th">(.*?)</span> *'
        r'<span>(.*?)</span> *</td>', cell)
    if clean(label) != header or HIDDEN.search(cell) or not clean(raw):
        raise ValueError("Mislabelled, missing or withdrawn cell")
    return clean(raw)


def comparison(part):
    headers, rows = table(part)
    if headers[0]:
        raise ValueError("Changed hall comparison heading")
    names = headers[1:]
    matrix = {}
    for row in rows:
        first, *data = cells(row)
        key = value(first, "")
        if key in matrix:
            raise ValueError("Duplicate comparison row")
        matrix[key] = data
    costs = [key for key in matrix if key.lstrip("* ") == "Full year cost"]
    cost, = costs
    if not {"Beds", "Catering", "Walking time to campus"} <= matrix.keys():
        raise ValueError("Incomplete accommodation comparison")
    after = clean(part.split("</table>")[1])
    if cost.startswith("*") and not after.startswith("*"):
        raise ValueError("Missing full-year cost footnote")
    results, skipped = [], []
    for pos, name in enumerate(names):
        try:
            if not name or names.count(name) != 1:
                raise ValueError("Missing or repeated name")
            fields = {}
            for key, data in matrix.items():
                labels = [clean(c.split("</span>", 1)[0]) for c in data]
                # A missing cell shifts later columns. Require an unambiguous
                # responsive label and a position consistent with the gap.
                gaps = max(0, len(names) - len(data))
                if labels.count(name) != 1:
                    raise ValueError("Missing or repeated " + key)
                index = labels.index(name)
                if not pos - gaps <= index <= pos:
                    raise ValueError("Missing, shifted or repeated " + key)
                if index != pos and (set(labels[:index]).intersection(names[pos + 1:])
                                     or set(labels[index + 1:]).intersection(names[:pos])):
                    raise ValueError("Out-of-order " + key)
                fields[key] = value(data[index], name)
            price = fields[cost]
            if not re.fullmatch(fr"{PRICE}(?:\s*[-–/]\s*{PRICE})?", price):
                raise ValueError("Unrecognised full year cost")
            if not re.fullmatch(r"[1-9]\d*", fields["Beds"]) or not re.fullmatch(r"\d+ minutes?", fields["Walking time to campus"]):
                raise ValueError("Unrecognised bed count or walking time")
            results.append(dict(hall=name, full_year_nzd=price, beds=int(fields["Beds"]),
                                catering=fields["Catering"], walk=fields["Walking time to campus"],
                                housing_style=fields.get("Housing style"), ideal_for=fields.get("Ideal for"),
                                room_size=fields.get("Room size"), hall_community=fields.get("Hall community")))
        except ValueError as exc:
            skipped.append(f"{name or 'Column ' + str(pos + 1)} ({exc})")
    if not results and (names or any(matrix.values())):
        raise ValueError("No verifiable accommodation prices")
    if any(len(row) > len(names) for row in matrix.values()):
        skipped.append("Extra comparison cells")
    return results, skipped, len(names), after or None


def calendar_date(label, year):
    fmt = "%d %B %Y" if label[0].isdigit() else "%A %d %B %Y"
    day = datetime.strptime(label, fmt).date()
    if str(day.year) != year or (fmt.startswith("%A") and day.strftime("%A") != label.split()[0]):
        raise ValueError("Wrong contract year or weekday")
    return day


def terms(part, year, skipped):
    headers, rows = table(part)
    if [v.lower() for v in headers] != ["term", "start date", "end date", "duration"]:
        raise ValueError("Changed contract headings")
    periods = []
    for pos, row in enumerate(rows, 1):
        label = f"row {pos}"
        try:
            raw = cells(row)
            label, start, end, duration = [value(cell, head) for cell, head in zip(raw, headers, strict=True)]
            first, last = calendar_date(start, year), calendar_date(end, year)
            if first >= last or not re.fullmatch(r"[1-9]\d* weeks?", duration, re.I):
                raise ValueError("Contract dates or duration unclear")
            periods.append(dict(term=label, start=first.isoformat(), end=last.isoformat(), duration=duration))
        except ValueError:
            skipped.append("Occupancy " + label)
    counts = Counter(r["term"].lower() for r in periods)
    skipped.extend("Duplicate term " + key for key, n in counts.items() if n > 1)
    if not counts["full year"]:
        skipped.append("Full year dates unavailable")
    return [r for r in periods if counts[r["term"].lower()] == 1]


def parse(page, url):
    page = " ".join(re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I).split())
    canonical, = re.findall(r'href="([^"]+)" rel="canonical"', page)
    if (endpoint(canonical) != endpoint(url) or "</html>" not in page
            or PAGING.search(page) or "pagination" in page.casefold()):
        raise ValueError("Wrong campus, incomplete or paged data")
    if re.search(r"\b(?:service unavailable|under maintenance|unable to load|failed to load|server error)\b",
                 clean(page), re.I):
        raise ValueError("Comparison unavailable")
    part = section(page, r"Compareaccommodationoptionsfor\d{4}")
    year, = re.findall(r"Compare accommodation options for (\d{4})\s*</h2>", part)
    current = nztime.now().year
    if int(year) > current + 1:
        raise ValueError(f"Check accommodation year {year}")
    results, skipped, total, note = comparison(part)
    try:
        dates = terms(section(page, "Occupancydates"), year, skipped)
    except ValueError:
        dates = None
        skipped.append("Occupancy dates unavailable")
    try:
        block = section(page, "Paymentoptions")
        choices, = re.findall(r"<ul>(.*?)</ul>", block)
        options = [clean(s) for s in re.findall(r"<li\b.*?</li>", choices)]
        if not options or not all(options) or len(options) != choices.count("<li") or HIDDEN.search(block):
            raise ValueError("Incomplete payment options")
    except ValueError:
        options = None
        skipped.append("Payment options unavailable")
    if not total:
        if re.search(r"\b(?:unavailable|maintenance|try again|service error)\b", page, re.I):
            raise ValueError("Comparison unavailable")
        if not dates and not options:
            raise ValueError("Blank hall comparison and no verified campus terms or payment options")
        skipped.append("Hall comparison")
        note = "Hall comparison is blank. The number of halls and current costs are unknown."
    if int(year) < current:
        note = f"Past fee year {year}. Current costs unknown. " + (note or "")
    return results, dict(latest_data=year, total=total or None, verified=len(results), partial=bool(skipped),
                         skipped=skipped, skipped_count=len(skipped), paging_complete=bool(total),
                         cost_note=note, campus_terms=dates or None, payment_options=options,
                         timezone="Pacific/Auckland", currency="NZD assumed")


def render(meta, results):
    print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
    total = meta["total"] if meta["total"] is not None else "unknown"
    print(meta["latest_data"], "NZD assumed, full year", meta["returned"], "of", total, "options")
    if meta["cost_note"]:
        print(meta["cost_note"])
    for item in results:
        print(item["hall"], item["full_year_nzd"], item["catering"],
              str(item["beds"]) + " beds", item["walk"] + " walk", sep=" | ")
        for label in ("housing_style", "room_size", "hall_community", "ideal_for"):
            if item[label]:
                print("  " + label.replace("_", " ").capitalize(), item[label], sep=" | ")
    print("Campus occupancy dates (Pacific/Auckland)")
    for row in meta["campus_terms"] or []:
        print(row["term"], row["start"], row["end"], row["duration"], sep=" | ")
    for option in meta["payment_options"] or []:
        print(option)
    if meta["partial"]:
        print(f"Partial results, {meta['skipped_count']} skipped", *meta["skipped"], sep="\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("campus", type=campus_name, choices=CAMPUSES, help="manawatu or Palmerston North")
    parser.add_argument("--hall", help="Part of the hall name from the comparison")
    parser.add_argument("--json", action="store_true")
    url = ROOT
    try:
        args = parser.parse_args(argv)
        if args.hall is not None and not plain(args.hall):
            raise InputError("Supply a nonblank hall name")
        url = ROOT + CAMPUSES[args.campus] + "/"
        rows, info = parse(fetch_text(url, **HTTP), url)
        results = [r for r in rows if hall_matches(args.hall, r["hall"])]
        if args.hall is not None and not results:
            if info["partial"]:
                raise ValueError("No verified match in incomplete comparison. Check " + ", ".join(info["skipped"]))
            raise InputError("No match in the campus comparison. Omit --hall to list names.")
        meta = provenance(url, OWNER, licence="© Massey University. All rights reserved.")
        meta.update(info, campus=args.campus, returned=len(results))
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not str(exc).startswith("invalid JSON"):
            code = 5
        else:
            code = 6
        message = ("network error: " if code in (4, 5) else "") + str(exc)
        err = error_envelope(code, message, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))
        if machine:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
    else:
        render(meta, results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
