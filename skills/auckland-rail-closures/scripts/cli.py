#!/usr/bin/env python3
"""Read planned rail closure notices in Auckland Transport's monthly calendar."""
import argparse
from datetime import date, datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://at.govt.nz"
URL = ROOT + "/bus-train-ferry/service-announcements/planned-rail-closures"
LICENCE = "© Auckland Transport. Personal, non-commercial use. See AT copyright statement."
TYPES = {"Partial closure:", "Partial line closure:", "Night works:", "Full line closure:"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def dates(label, month):
    """Expand only explicitly listed dates and inclusive 'to' ranges."""
    parts = label.split(" to ") if " to " in label else re.split(r", | and ", label)
    result = []
    for part in reversed(parts):
        match = re.fullmatch(r"([A-Za-z]+) (\d{1,2})(?: ([A-Za-z]+)(?: (\d{4}))?)?", part)
        if not match:
            raise ValueError("Unrecognised date list")
        weekday, day, named_month, year = match.groups()
        anchor = result[-1] if result else month
        value = datetime.strptime(f"{day} {named_month or anchor.strftime('%B')} {year or anchor.year}",
                                  "%d %B %Y").date()
        if value.strftime("%A") != weekday or (result and value >= result[-1]):
            raise ValueError("Inconsistent weekday or date order")
        result.append(value)
    result.reverse()
    if " to " in label:
        start, end = result
        if (end - start).days > 92:
            raise ValueError("Unexpected closure span")
        result = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    if not any(d.replace(day=1) == month for d in result):
        raise ValueError("Dates outside calendar heading")
    return [d.isoformat() for d in result]


def parse(page, today):
    if page.count("</html>") != 1 or "\ufffd" in page:
        raise ValueError("Incomplete page")
    page = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page, flags=re.S | re.I)
    (stamp, block), = re.findall(
        r'Last updated (\d{1,2} [A-Za-z]+ \d{4})</em></p><h2>[^<]*<a id="closurecalendar".*?</h2>'
        r'(.*?)<h2[^>]*>[^<]*(?:<strong>)?<a id="aboutthiscalendar"', page, re.S)
    updated = datetime.strptime(stamp, "%d %B %Y").date()
    if updated > today or re.search("next page|load more|rel=.next", block, re.I):
        raise ValueError("Unexpected date or paging")
    tokens = re.compile(r"<(h3|h4|p|ul)\b[^>]*>(.*?)</\1>", re.S)
    if text(tokens.sub("", block)):
        raise ValueError("Unexpected calendar text")
    month = line = kind = pdf = pending = None
    months = []
    groups = set()
    notes = []
    rows = []
    for token in tokens.finditer(block):
        tag, body = token.groups()
        value = text(body)
        if pending:
            if tag != "ul" or not value:
                raise ValueError("Missing closure description")
            rows.append(dict(month=month.strftime("%Y-%m"), line=line, kind=kind[:-1], label=pending,
                             dates=dates(pending, month), details=value, calendar_url=pdf,
                             line_notes=notes))
            pending = None
        elif tag == "h3" and re.fullmatch(r"[A-Za-z]+ \d{4}", value):
            month = datetime.strptime(value, "%B %Y").date()
            if months and month <= months[-1]:
                raise ValueError("Repeated month")
            months.append(month)
            pdf = line = kind = None
        elif tag == "h3" and not value and month and not pdf:
            link, = re.findall(r'href="(/media/[a-z0-9/-]+\.pdf)"', body)
            pdf = ROOT + link
        elif tag == "h3" and pdf:
            match = re.fullmatch(r"(.+? line)(?: (.*))?", value)
            if not match:
                raise ValueError("Unknown line heading")
            line, kind = match.groups()
            if (month, line) in groups or (kind and kind not in TYPES):
                raise ValueError("Repeated line or unknown closure")
            groups.add((month, line))
            notes = []
        elif tag == "h4" and line and value in TYPES:
            kind = value
            notes = []  # Trailing bus notes apply only to notices under this heading.
        elif tag == "p" and (not value or value.startswith(("(click on the calendar", "For the most up-to-date"))):
            continue
        elif tag == "p" and line and value.startswith("For these closures,"):
            notes.append(value)
        elif tag == "p" and line and kind:
            pending = value
        else:
            raise ValueError("Unexpected calendar item")

    if (pending or not rows or len(rows) != block.count("<ul")
            or {m.strftime("%Y-%m") for m in months} != {r["month"] for r in rows}
            or len(groups) != len({(r["month"], r["line"]) for r in rows})):
        raise ValueError("Missing notices")
    if max(d for r in rows for d in r["dates"]) < today.isoformat():
        raise ValueError("Calendar expired")
    seen = {}
    for row in rows:
        for day in row["dates"]:
            seen.setdefault((day, row["line"]), set()).add(row["details"])
    for row in rows:
        overlap = [day for day in row["dates"] if len(seen[day, row["line"]]) > 1]
        if overlap:
            row["overlap_dates"] = overlap
            row["warning"] = "Different notices for the same line and dates. Exact extent unknown. Check AT."
    return updated, rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="YYYY-MM-DD in Auckland")
    parser.add_argument("--line", help="part of a line name")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(URL, "Auckland Transport", licence=LICENCE)

    try:
        args = parser.parse_args(argv)
        line = (args.line or "").strip().casefold()
        if args.line is not None and not line:
            raise InputError("Supply a line name")
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise InputError("Use a valid YYYY-MM-DD date")
        page = nzfetch.fetch_text(URL, allowed_hosts={"at.govt.nz"}, timeout=15, max_bytes=3_000_000)
        today = datetime.now(NZ).date()
        updated, rows = parse(page, today)
        selected = [r for r in rows if line in r["line"].casefold()
                    and (not args.date or args.date in r["dates"])]
        if not selected:
            raise InputError("No matching published notice. Service status unknown. Omit filters to see coverage.")
        warnings = ["Planned works can change. Check AT Train Line Status on the day."]
        if any(day < today.isoformat() for r in selected for day in r["dates"]):
            warnings.append("Includes past dates. This calendar does not establish actual closures.")
        if any(r.get("warning") for r in selected):
            warnings.append("Overlapping notices differ. Check the affected dates in overlap_dates.")
        return result_envelope(selected, dict(meta(), total=len(selected), listed=len(rows),
                                              latest_data=updated.isoformat(), timezone="Pacific/Auckland",
                                              paging_complete=True, warnings=warnings))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError:
        return error_envelope(6, "Expired or unverified rail calendar. Check AT for planned closures.", meta())


def main(argv):
    result = lookup(argv)
    error = result.get("error")
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print("{publisher} | {source_url} | retrieved {retrieved_at}".format(**info))
        print("{total} of {listed} notices | updated {latest_data} Pacific/Auckland | {licence}".format(**info))
        for warning in info["warnings"]:
            print(warning)
        for row in result["results"]:
            print(row["month"], row["line"], row["kind"], row["label"], row["details"], sep=" | ")
            for note in row["line_notes"]:
                print(note)
            if row.get("warning"):
                print(row["warning"], *row["overlap_dates"])
            print(row["calendar_url"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
