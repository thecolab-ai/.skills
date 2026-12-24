#!/usr/bin/env python3
"""Read the printed dates on SeaLink's Townsville and Palm Island timetable."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "SeaLink North Queensland"
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
URL = "https://www.sealink.com.au/palm-island/ferry-information/timetable/"
JANUARY = "January_2026-12-10-225918_gdzs.pdf"
CONFLICT = ("January 29 departure from Palm Island disputed. The January 2027 PDF updated "
            "10 December 2026 lists 2.15pm. The HTML lists 3.15pm. Departure unconfirmed.")
NOTICE = ("Queensland local times (AEST, UTC+10). Year absent in HTML rows. Page revision only. "
          "Coverage, current applicability and actual sailings unknown. Unlisted dates do not "
          "imply no service. Freight applicability unknown without a ** marker.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def revision(page):
    stamps = []
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        doc = json.loads(raw)
        graph = doc.get("@graph", []) if isinstance(doc, dict) else []
        if not isinstance(graph, list):
            raise ValueError("Invalid metadata graph")
        for item in graph:
            if isinstance(item, dict) and item.get("@type") == "WebPage" and item.get("url") == URL:
                stamps.append(item.get("dateModified"))
    if len(stamps) != 1 or not isinstance(stamps[0], str):
        raise ValueError("Missing or ambiguous page revision")
    changed = datetime.fromisoformat(stamps[0])
    if changed.utcoffset() is None or changed > datetime.now(timezone.utc):
        raise ValueError("Invalid page revision date or offset")
    return stamps[0]


def departure(value):
    if not re.fullmatch(r"(?:[1-9]|1[012])\.[0-5]\d[ap]m\*{0,2}", value):
        raise ValueError("Invalid departure time")
    return value


def schedule(month, body):
    grid, = re.findall(r"<table>(.*?)</table>", body, re.S)
    notes = [clean(p) for p in re.findall(r"<p>(.*?)</p>", body, re.S) if clean(p).startswith("*")]
    if (notes[:2] != ["*These times are different from our standard timings",
                      "** Minimum freight and no cold freight **"]):
        raise ValueError("Changed timetable notes")
    header, *rows = re.findall("<tr>(.*?)</tr>", grid, re.S)
    if (not rows or len(rows) + 1 != grid.count("<tr") or grid.count("</tr>") != grid.count("<tr")
            or [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
            != ["Date", "Day", "Depart Townsville", "Depart Palm Island"]):
        raise ValueError("Changed timetable heading or rows")
    output = []
    previous = 0
    known = set()
    for row in rows:
        cells = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != 4 or row.count("<td") != 4 or clean(row) != " ".join(cells):
            raise ValueError("Missing or unexpected cells")
        label, weekday, town, island = cells
        day = label.rstrip("*")
        parsed = datetime.strptime(day + " 2000", "%B %d %Y")  # Validate even 29 February without inferring a year.
        if (not day.startswith(month + " ") or not re.fullmatch(r"[A-Za-z]+ \d{1,2}\*{0,2}", label)
                or parsed.day < previous or (day, town) in known
                or weekday not in DAYS):
            raise ValueError("Unexpected date or duplicate sailing")
        if output:
            gap = parsed.day - previous
            if (DAYS.index(weekday) - DAYS.index(output[-1]["weekday"])) % 7 != gap % 7:
                raise ValueError("Weekday sequence changed")
        previous = parsed.day
        known.add((day, town))
        closed = town == "CHRISTMAS DAY" and island == "NO SERVICE" and day == "December 25"
        output.append(dict(day=day, printed_date=label, weekday=weekday,
                           depart_townsville=None if closed else departure(town),
                           depart_palm_island=None if closed else departure(island),
                           notice="CHRISTMAS DAY NO SERVICE" if closed else None))
    return output, notes[:2]


def parse(page):
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next""", page)
            or page.count("<table") != page.count("</table>")):
        raise ValueError("Incomplete page")
    stamp = revision(page)
    parts = re.split(r'<button\s+class="h5 accordion-button [^"]*"[^>]*>\s*<span>([^<]+)</span>\s*</button>', page)
    rows, seen = [], set()
    for heading, body in zip(parts[1::2], parts[2::2], strict=True):
        if heading == "Palm Island Funeral Layover Request" and "<table" not in body:
            continue
        month = heading.removesuffix(" Timetable")
        datetime.strptime(month, "%B")
        if month in seen:
            raise ValueError("Repeated month")
        seen.add(month)
        group, notes = schedule(month, body)
        rows.extend(group)
    if not seen or len(seen) != page.count("<table"):
        raise ValueError("Missing timetable")
    return rows, notes, stamp


def warnings(page, rows):
    warning = NOTICE
    if JANUARY in page:
        for r in rows:
            if (r["day"], r["depart_townsville"], r["depart_palm_island"]) == ("January 25", "12.00pm", "2.15pm"):
                warning += (" January 25 departures disputed. The January 2027 PDF updated 10 December 2026 lists "
                            "Townsville 7.30am and Palm Island 9.30am. HTML lists 12.00pm and 2.15pm. "
                            "Departures unconfirmed.")
            if r["day"] == "January 29" and r["depart_palm_island"] == "3.15pm":
                warning += " " + CONFLICT
    return warning


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", help="month and day as printed, for example 'December 24'")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        day = " ".join(args.day.casefold().split()) if args.day is not None else None
        if day is not None and not re.fullmatch(r"[a-z]+ \d{1,2}", day):
            raise Invalid("Supply the printed month and day without a year or asterisk")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.sealink.com.au"}, timeout=15, max_bytes=500_000)
        rows, notes, stamp = parse(page)
        selected = [r for r in rows if day is None or day == r["day"].casefold()]
        if not selected:
            raise Invalid("Day not listed in HTML. Service unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify SeaLink timetable: {exc}"
        if isinstance(exc, Invalid):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"Network error: {exc}"
        data = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        warning = warnings(page, selected)
        meta = provenance(URL, OWNER, latest_data=stamp)
        meta.update(total=len(rows), returned=len(selected), paging_complete=True, zone="Australia/Brisbane",
                    warning=warning, footnotes=notes, year=None)
        data = result_envelope(selected, meta)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"], "page modified", stamp)
        print(warning, *notes, sep="\n")
        print(len(selected), "of", len(rows), "HTML rows")
        for r in selected:
            print(r["printed_date"], r["weekday"], r["notice"] or
                  f"Townsville {r['depart_townsville']} | Palm Island {r['depart_palm_island']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
