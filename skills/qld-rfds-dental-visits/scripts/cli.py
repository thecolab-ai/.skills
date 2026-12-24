#!/usr/bin/env python3
"""Read RFDS mobile dental service visit dates for rural Queensland."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "Royal Flying Doctor Service of Australia"
URL = "https://www.flyingdoctor.org.au/qld/what-we-do/oral-health/"
NOTE = ("Published visits may be past or change for operational or environmental reasons. "
        "No year means timing unknown. Appointment availability and current service are unknown.")
LICENCE = "© Royal Flying Doctor Service. Temporary personal viewing only."
INTRO = "The following towns are scheduled to be visited next:"
END = "Please note: the schedule is subject to operations and environmental changes."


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


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def visit(line, heading):
    match = re.fullmatch(r"([^:]+): (\d{1,2} [A-Za-z]+) to (\d{1,2} [A-Za-z]+)(?: (\d{4}))?"
                         r"(?: \(Proudly supported by [^()]+\))?", line)
    if not match:
        raise ValueError("Unexpected visit or date qualification")
    town, start, end, year = match.groups()
    if heading != year:
        raise ValueError("Missing or conflicting visit year")
    # Use a leap year solely to validate the month and day of an undated entry.
    first, last = [datetime.strptime(f"{day} {year or '2000'}", "%d %B %Y").date() for day in (start, end)]
    if last < first:
        raise ValueError("Reversed or unclear year boundary")
    return dict(town=town.strip(), start_day=start, end_day=end, year=int(year) if year else None,
                start_date=first.isoformat() if year else None, end_date=last.isoformat() if year else None)


def parse(page):
    if page.count(INTRO) != 1 or page.count(END) != 1 or "</html>" not in page:
        raise ValueError("Missing or incomplete dental schedule")
    empty_page.no_next_page(page)
    section = page.split(INTRO)[1].split(END)[0]
    lists = re.split(r"<ul\b[^>]*>(.*?)</ul>", section, flags=re.S)
    if len(lists) < 3 or text(lists[-1]):
        raise ValueError("Unexpected list layout")
    rows = []
    for index, (label, block) in enumerate(zip(lists[::2], lists[1::2])):
        heading = None
        if text(label):
            match = re.fullmatch(r"(\d{4}) dates:", text(label))
            if not match:
                raise ValueError("Unknown date heading")
            heading = match.group(1)
        elif index:
            raise ValueError("Missing year heading")
        entries = re.findall(r"<li\b[^>]*>(.*?)</li>", block, re.S)
        if len(entries) != block.count("<li") or text(block).replace(" ", "") != "".join(
                text(e).replace(" ", "") for e in entries):
            raise ValueError("Missing visit or unrecognised notes")
        rows.extend(visit(text(entry), heading) for entry in entries)
    if len({(r["town"], r["year"], r["start_day"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate visit")
    if not rows:
        shown = empty_page.visible(page)
        if INTRO not in shown or END not in shown:
            raise ValueError("The empty schedule is not shown on the page")
        empty_page.no_failure(page)
    return rows


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--town", help="Full town name, ignoring case")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.town is not None and not plain(args.town):
            raise InputError("Provide a town name")
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.flyingdoctor.org.au"}, timeout=12, max_bytes=600_000, same_page=True)
        rows = parse(page)
        listed = len(rows)
        if args.town:
            rows = [r for r in rows if plain(r["town"]) == plain(args.town)]
            if listed and not rows:
                raise InputError("No matching town listed. Omit --town to see all visits.")
        meta = provenance(URL, OWNER, licence=LICENCE)
        meta.update(timezone="Australia/Brisbane", listed=listed, returned=len(rows), paging_complete=True,
                    unknown_year_returned=sum(r["year"] is None for r in rows), warning=NOTE if listed else NOTE + " No visits listed. Check RFDS for availability.")
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified dental visit schedule: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, f"{len(rows)} of {listed} visits", "Queensland (AEST)", sep=" | ")
            print(meta["warning"])
            for row in rows:
                print(row["town"], row["start_day"], "to", row["end_day"], row["year"] or "(year unknown)")
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
