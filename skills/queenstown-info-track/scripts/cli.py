#!/usr/bin/env python3
"""Read Info & Track shuttle times and fares from the published timetable."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
import nztime

HOST = "www.infotrack.co.nz"
URL = "https://www.infotrack.co.nz/timetable/"
OWNER = "Info & Track (Nomad Adventures Limited)"
CLOCK = r"(?:[01][0-9]|2[0-3]):[0-5][0-9]"
NOTE = ("Pacific/Auckland local time. Each pair is departure to arrival. NZD adult/child fares. "
        "A dash means no time printed. Start date, operating days and availability unknown.")
WITHDRAWN = re.compile(r"<(?:s|del|strike)\b|line-through|display:\s*none|\shidden\b", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def place(text):
    name = clean(text)
    if not name or not any(c.isalpha() for c in name) or re.search(r"[\d$\ufffd]", name):
        raise ValueError("unreadable place")
    return name


def row_data(row, origin, headings):
    cells = re.findall(r"<td\b[^>]*>.*?</td>", row, re.S)
    if (len(cells) != len(headings) or len(cells) != row.count("<td") or len(cells) != row.count("</td>")
            or re.search("rowspan|colspan", row, re.I) or WITHDRAWN.search(row)):
        raise ValueError("changed or withdrawn cells")
    destination = place(cells[0])
    services = {}
    for key, cell in zip(headings[1:-1], cells[1:-1]):
        value = clean(cell)
        if value != "—":
            times = re.fullmatch(rf"({CLOCK})\^?\s*[-–]\s*({CLOCK})\^?(?: – Stopover GY)?", value)
            if not times or times[1] >= times[2]:
                raise ValueError(f"{destination}: unverifiable {key}")
        services[key] = value
    if all(t == "—" for t in services.values()):
        raise ValueError(f"{destination}: no verified times")
    fare = clean(cells[-1])
    if not re.fullmatch(r"\$\d+(?:\.\d{2})?/\d+(?:\.\d{2})?", fare):
        raise ValueError(f"{destination}: unverifiable adult/child fare")
    return dict(origin=origin, destination=destination, services=services, adult_child_nzd=fare)


def routes(section, origin, skipped):
    (head, body), = re.findall(r"(<thead\b.*?</thead>)\s*<tbody\b[^>]*>(.*?)</tbody>", section, re.S)
    headings = [clean(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    expected = ["To"] + [f"Service {n}" for n in range(1, len(headings) - 1)] + ["Adult/Child"]
    if (len(headings) < 3 or headings != expected or WITHDRAWN.search(head)
            or re.search(r"rowspan|colspan", head, re.I) or section.count("</table>") != 1):
        raise ValueError("changed columns")
    items = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if not items or len(items) != body.count("<tr") or len(items) != body.count("</tr>"):
        raise ValueError("incomplete route rows")
    names = Counter(clean(match).casefold() for match in re.findall(r"<tr\b[^>]*>\s*<td\b[^>]*>(.*?)</td>", body, re.S))
    result = []
    for pos, row in enumerate(items, 1):
        try:
            record = row_data(row, origin, headings)
            if names[record["destination"].casefold()] != 1:
                raise ValueError(f"{record['destination']}: ambiguous destination")
            result.append(record)
        except ValueError as exc:
            skipped.append(f"{origin} row {pos}: {exc}")
    return result


def parse(page, today, meta):
    # The publisher leaves this outer wrapper open at the end of the body.
    if "<div#it-global-footer> not closed before </body> in <body>" in empty_page.read(page).faults:
        page = page.replace("</body>", "</div></body>", 1)
    empty_page.whole_list(page)
    page = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    if "</html>" not in page or re.search(r"""rel=['"]next|pagination|load more""", page, re.I):
        raise ValueError("Incomplete or paged timetable")
    schedule, = re.findall(r'<section class="itt-timetable" id="itt-full-timetable">(.*?)</section>', page, re.S)
    if ("Full Transport Timetable" not in schedule or
            "All times are departure–arrival; fares are adult / child in NZD." not in clean(schedule)):
        raise ValueError("Cannot verify time or fare units")
    note, = re.findall(r'<p class="itt-notes"[^>]*>.*?</p>', schedule, re.S)
    if WITHDRAWN.search(note) or "^ Some services are not direct and may require a vehicle change." not in clean(note):
        raise ValueError("Cannot verify connection note")
    date, = re.findall(r"Published timetable valid until (\d{1,2} [A-Za-z]+ \d{4})\b", clean(note))
    until = datetime.strptime(date, "%d %B %Y").date()
    warning = "Expired timetable. Current routes and prices unknown. " if until < today else ""
    sections = re.findall(r"<details\b[^>]*>.*?</details>", schedule, re.S)
    if not sections or len(sections) != schedule.count("<details") or len(sections) != schedule.count("<table"):
        raise ValueError("Incomplete origin tables")
    rows, skipped = [], []
    labels = [re.findall(r"<summary\b[^>]*>(.*?)</summary>", block, re.S) for block in sections]
    names = [clean(x[0]).removeprefix("From ") if len(x) == 1 else "" for x in labels]
    for i, (origin, section) in enumerate(zip(names, sections), 1):
        try:
            if (not origin or clean(labels[i - 1][0]) != "From " + origin or names.count(origin) != 1
                    or WITHDRAWN.search(section.partition("<tr")[0])
                    or re.search(r"<tbody\b[^>]*(?:hidden|line-through|display:\s*none)", section)):
                raise ValueError("ambiguous or withdrawn origin")
            rows.extend(routes(section, place(origin), skipped))
        except ValueError as exc:
            skipped.append(f"Table {i} ({origin or 'unknown'}): {exc}")
    if not rows:
        raise ValueError("No verifiable routes")
    meta.update(valid_until=until.isoformat(), latest_data=until.isoformat(), latest_data_kind="valid until",
                currency="NZD", timezone="Pacific/Auckland", note=warning + NOTE, conditions=clean(note).replace(" ,", ","),
                total_tables=len(sections), total_routes=len(re.findall(r"<tr\b[^>]*>\s*<td\b", schedule)),
                verified_routes=len(rows), partial=bool(skipped),
                skipped=skipped, skipped_count=len(skipped), paging_complete=True)
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--from", dest="origin", help="Part of the departure point name")
    parser.add_argument("--to", dest="destination", help="Part of the arrival point name")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER)
    try:
        args = parser.parse_args(argv)
        filters = {}
        for key in ("origin", "destination"):
            value = getattr(args, key)
            if value is not None:
                if not any(c.isalpha() for c in value):
                    raise Invalid("Supply a place name for each filter")
                filters[key] = plain(value)
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000, same_page=True)
        meta = provenance(URL, OWNER)
        rows = parse(page, nztime.now().date(), meta)
        results = [r for r in rows if all(term in plain(r[k]) for k, term in filters.items())]
        meta["returned"] = len(results)
        if not results:
            if meta["partial"]:
                return error_envelope(6, "No match in incomplete timetable", meta)
            raise Invalid("No matching route in this timetable")
        return result_envelope(results, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Info & Track timetable: {exc}", meta)


def main(argv):
    d = lookup(argv)
    m = d["meta"]
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False))
    elif "error" in d:
        print(d["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "returned,", m["verified_routes"], "verified of", m["total_routes"], "route rows")
        print(m["note"], m["conditions"], sep="\n")
        if m["partial"]:
            print("Partial", *m["skipped"], sep=" | ")
        for row in d["results"]:
            print(row["origin"], "to", row["destination"], "|", row["adult_child_nzd"])
            for key, value in row["services"].items():
                print(" ", key, value)
    return d.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
