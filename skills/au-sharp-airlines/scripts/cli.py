#!/usr/bin/env python3
"""Read Sharp Airlines published route timetables, including date exceptions."""
import argparse
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

OWNER = "Sharp Airlines"
URL = "https://sharpairlines.com.au/timetables"
DAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
AIRPORTS = {"MEB": "Melbourne (Essendon)", "LST": "Launceston", "FLS": "Flinders Island",
            "KNS": "King Island", "BWT": "Burnie", "ADL": "Adelaide", "MQL": "Mildura"}
ZONES = "Airport local times. Australia/Hobart for Tasmania, Australia/Melbourne for MEB and MQL, Australia/Adelaide for ADL."
NOTICE = "Published timetable only. Exceptions override weekly times. Actual operation and availability unknown."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def matches_route(route, query):
    """Match both directions without confusing Essendon with MEL."""
    a, b = route.split("-")
    term = plain(re.sub(r"[→⇄↔]", " ", query))

    def names(code):
        return [plain(code), plain(AIRPORTS[code])] + (["melbourne", "essendon"] if code == "MEB" else [])

    return any(term in (f"{x} {y}", f"{x} to {y}")
               for origin, destination in ((a, b), (b, a))
               for x in names(origin) for y in names(destination))


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def flight(row, direction):
    head, number, *cells = re.findall(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", row, re.S)
    match = re.fullmatch(r"Dep (\d\d:\d\d) Arr (\d\d:\d\d)( via [\w ]+)? (SH\d+)", text(head))
    if not match or match[4] != text(number) or len(cells) != 7:
        raise ValueError("Unexpected flight or day columns")
    regular, extra = [], []
    for day, cell in zip(DAYS, cells):
        labels = re.findall(r"""\saria-label\s*=\s*["']([^"']*)["']""", cell, re.I)
        if len(labels) != len(re.findall(r"\saria-label\b", cell, re.I)):
            raise ValueError("Malformed day marker")
        # The visible dot means weekly, the ring means selected dates only.
        icons = re.findall(r"""\sclass\s*=\s*["'](dot|ring)["']""", cell, re.I)
        if icons and (icons, labels) not in [(["dot"], ["Operates"]),
                                            (["ring"], ["Extra flight on selected dates"])]:
            raise ValueError("Conflicting day marker")
        if labels == ["Operates"] and not text(cell):
            regular.append(day)
        elif labels == ["Extra flight on selected dates"] and not text(cell):
            extra.append(day)
        elif labels or text(cell) != "– No":
            raise ValueError("Unrecognised day marker")
    if not regular and not extra:
        raise ValueError("Missing operating days")
    for value in match[1], match[2]:
        datetime.strptime(value, "%H:%M")
    return dict(direction=direction, flight=match[4], departure=match[1], arrival=match[2],
                via=match[3][5:] if match[3] else None, weekly=regular, selected_dates_only=extra)


def period(card, route, index, total, skipped):
    start, = re.findall(r'data-start="([^"]+)"', card)
    end, = re.findall(r'data-end="([^"]+)"', card)
    if (date.fromisoformat(start) > date.fromisoformat(end)
            or f'id="{route.lower()}-p{index}"' not in card
            or (total > 1 and f"Period {index} of {total}" not in text(card))
            or (total == 1 and "Period " in text(card) and "Period 1 of 1" not in text(card))):
        raise ValueError("Missing or unexpected period")
    header, = re.findall(r"<thead>(.*?)</thead>", card, re.S)
    if text(header).replace("*", "").split() != ["Times", "Flight", *DAYS]:
        raise ValueError("Unexpected weekday headings")
    body = "".join(re.findall(r"<tbody>(.*?)</tbody>", card, re.S))
    directions, flights = [], []
    rows = re.findall(r"<tr([^>]*)>(.*?)</tr>", body, re.S)
    if len(rows) != body.count("<tr") or len(rows) != body.count("</tr>"):
        raise ValueError("Incomplete flight rows")
    covered = set()
    for row_index, (attributes, row) in enumerate(rows, 1):
        if 'class="dir"' in attributes:
            directions.append(text(row))
        elif 'class="dayrow"' not in attributes:
            if not directions or 'scope="row"' not in row:
                raise ValueError("Missing direction or departure")
            covered.add(directions[-1])
            try:
                flights.append(flight(row, directions[-1]))
            except ValueError:
                number = re.search(r"\bSH\d+\b", text(row))
                label = number[0] if number else "unnumbered flight"
                skipped.append(f"{route} {start} {directions[-1]} {label} (row {row_index})")
    endpoints = [AIRPORTS[key] for key in route.split("-")]
    if (len(directions) != 2 or covered !=
            {" → ".join(endpoints), " → ".join(reversed(endpoints))}):
        raise ValueError("Incomplete route")
    exceptions = text(card.split("</table>")[-1])
    if (("*" in text(header) and "*" not in exceptions)
            or ("Extra flight on selected dates" in body and "Extra flights" not in exceptions)):
        raise ValueError("Missing date exceptions")
    return dict(route=route, start=start, end=end, exceptions=exceptions, flights=flights)


# rel is a space-separated list. Query separators can be HTML-escaped.
PAGING = re.compile(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=[\s"'])|next\b)|(?:[?&]|&amp;)page=\d""", re.I)


def parse(page):
    page = visible_html(page)
    if "</html>" not in page or PAGING.search(page) or "\ufffd" in page:
        raise ValueError("Incomplete page")
    stamp, = re.findall(r"Correct as at (\d+ \w+ \d{4})", text(page))
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    general, = re.findall(r'<aside class="nos">(.*?)</aside>', page, re.S)
    results, skipped = [], []
    panels = re.findall(r'<section class="panel"[^>]*id="r-([^"]+)".*?>(.*?)</section>', page, re.S)
    if not panels or len(panels) != page.count('<section class="panel"'):
        raise ValueError("Missing routes")
    seen = set()
    for key, panel in panels:
        route = key.upper()
        if (route in seen or not re.fullmatch("[A-Z]{3}-[A-Z]{3}", route)
                or not set(route.split("-")) <= AIRPORTS.keys()):
            raise ValueError("Unexpected route")
        seen.add(route)
        cards = re.findall(r"<article\b.*?</article>", panel, re.S)
        outside = re.sub(r"<article\b.*?</article>", "", panel, flags=re.S)
        outside = text(re.sub(r'<span class="ci"[^>]*>i</span>', "", outside))
        notes = outside.partition("Book this route ›")[2].partition("Change route")[0].strip()
        if not cards or not notes:
            raise ValueError("Missing timetable or route notes")
        previous = None
        for index, card in enumerate(cards, start=1):
            entry = period(card, route, index, len(cards), skipped)
            if previous and date.fromisoformat(entry["start"]) != previous + timedelta(days=1):
                raise ValueError("Gap or overlap in route periods")
            previous = date.fromisoformat(entry["end"])
            entry["route_notes"] = notes.replace("Show earlier dates ", "").removeprefix("i ")
            results.append(entry)
    if (len(results) != page.count("<article") or len(results) != page.count("<table")
            or len(skipped) + sum(len(r["flights"]) for r in results) != page.count('<th scope="row"')):
        raise ValueError("Incomplete timetable")
    return updated.isoformat(), text(general), results, skipped


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--route", help="Airport codes or names in either order, e.g. FLS-MEB or Essendon to King Island")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"sharpairlines.com.au"},
                                             timeout=12, max_bytes=700_000)
        if final.partition("#")[0].rstrip("/") != URL.rstrip("/"):
            raise ValueError("Redirect changed the requested page")
        page = body.decode("utf-8", "replace")
        stamp, general, rows, skipped = parse(page)
        listed = len(rows)
        if args.route is not None:
            rows = [r for r in rows if matches_route(r["route"], args.route)]
        if not rows:
            raise InputError("Unknown route. Omit --route to see published codes.")
        rows = [r for r in rows if r["flights"]]
        if not rows:
            raise ValueError("No verifiable flights for requested timetable")
        warning = NOTICE
        if skipped:
            warning += f" Incomplete timetable. Flights skipped ({len(skipped)}). " + ", ".join(skipped)
        if max(r["end"] for r in rows) < datetime.now(ZoneInfo("Australia/Adelaide" if rows[0]["route"] == "ADL-MQL" else "Australia/Hobart")).date().isoformat():
            warning += " All listed periods for this query have expired. Current timetable unknown."
        meta = provenance(URL, OWNER, licence="Sharp Airlines, reuse terms unknown", latest_data=stamp)
        meta.update(listed=listed, returned=len(rows), paging_complete=True, timezones=ZONES,
                    general_notes=general, warning=warning, skipped_count=len(skipped), skipped=skipped)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ZoneInfoNotFoundError:
        code, message = 3, "Australian timezone data required"
    except ValueError as exc:
        code, message = 6, f"Unverified schedule: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, stamp, f"{len(rows)} of {listed} periods", sep=" | ")
            print(ZONES, warning, general, sep="\n")
            for row in rows:
                print(row["route"], row["start"], "to", row["end"], row["route_notes"])
                for f in row["flights"]:
                    print(f["direction"], f["flight"], f["departure"], f["arrival"],
                          "via " + f["via"] if f["via"] else "", "weekly", *f["weekly"],
                          "selected dates only", *f["selected_dates_only"] or ["-"])
                if row["exceptions"]:
                    print("Exceptions", row["exceptions"])
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
