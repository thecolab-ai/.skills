#!/usr/bin/env python3
"""Read SeaLink's Magnetic Island ferry timetable."""
import argparse
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "SeaLink Magnetic Island"
URL = "https://www.sealink.com.au/magnetic-island/ferry-information/timetable/"
NOTE = "*Indicates services may not operate on public holidays."
SPECIAL = "Public Holiday and Special Events Timetables"
WARNING = ("Departures in Queensland AEST (UTC+10). Each column is a departure, not an arrival. "
           "Page date and current applicability unknown. Check separate event headings. "
           "Missing years, dates after midnight and event asterisk meanings are unconfirmed.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def departures(table, heading=None):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(rows) < 2 or len(rows) != table.count("<tr") or len(rows) != table.count("</tr>"):
        raise ValueError("Incomplete departure table")
    headers = [clean(c) for c in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)]
    expected = (["Depart Townsville", "Depart Magnetic Island"] if heading else
                ["Day", "Depart from Townsville", "Depart from Magnetic Island"])
    if headers != expected:
        raise ValueError("Changed departure headings")
    result = []
    for row in rows[1:]:
        cells = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) != len(expected) or row.count("<td") != len(cells):
            raise ValueError("Missing departure cell")
        if not heading and not re.fullmatch(r"(?:Mon|Wed)\s*-\s*(?:Fri|Sat|Sun)\*?", cells[0]):
            raise ValueError("Unexpected day or marker")
        for value in cells[-2:]:
            if not re.fullmatch(r"(?:1[012]|[1-9])[:.][0-5]\d[ap]m\*?", value):
                raise ValueError("Missing or invalid departure time")
        result.append(dict(days_or_event=heading or cells[0], from_townsville=cells[-2],
                           from_magnetic_island=cells[-1]))
    return result


def parse(page, mode):
    if ("</html>" not in page or "\ufffd" in page or re.search(r"""rel=['"]next""", page, re.I)
            or page.count("Standard Ferry Timetable</h2>") != 1):
        raise ValueError("Incomplete or changed timetable")
    standard, events = page.split(SPECIAL + "</h2>")
    table, note = re.findall(r"<table>(.*?)</table>", standard, re.S)
    if (clean(note) != NOTE or standard.count("<table") != 2 or standard.count("</table>") != 2
            or "timetables are subject to change without notice" not in standard):
        raise ValueError("Missing holiday caveat or changed tables")
    regular = departures(table)
    if len(regular) != 17:
        raise ValueError("Changed standard schedule size")
    if mode == "standard":
        return regular
    section, tail = events.split("Magnetic Island Ferries - FAQs</h2>")
    parts = re.split(r"<span>([^<>]+)</span>", section)
    if len(parts) < 3 or section.count("<table") != len(parts) // 2 or "<table" in tail:
        raise ValueError("Missing or changed special event tables")
    result = []
    seen = set()
    for title, body in zip(parts[1::2], parts[2::2]):
        title = clean(title)
        if not title or title in seen or not re.search(r"\d", title):
            raise ValueError("Missing or duplicate event date")
        seen.add(title)
        table, = re.findall(r"<table>(.*?)</table>", body, re.S)
        if body.count("</table>") != 1:
            raise ValueError("Incomplete special event")
        result.extend(departures(table, title))
    return result


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("mode", choices=["standard", "special"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.sealink.com.au"}, timeout=14, max_bytes=500_000)
        rows = parse(page, args.mode)
    except (ValueError, nzfetch.FetchError) as exc:
        code, message = 6, f"Cannot verify SeaLink timetable: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        payload = error_envelope(code, message, provenance(URL, OWNER), retry_after=getattr(exc, "retry_after", None))
    else:
        meta = provenance(URL, OWNER)
        meta.update(total=len(rows), returned=len(rows), paging_complete=True, zone="Australia/Brisbane",
                    table=args.mode, page_date=None, standard_note=NOTE, warning=WARNING)
        payload = result_envelope(rows, meta)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']}")
        print(f"{len(rows)} {args.mode} rows. {WARNING}")
        print("Standard table only:", NOTE)
        print("Day or event | From Townsville | From Magnetic Island")
        for row in rows:
            print(row["days_or_event"], row["from_townsville"], row["from_magnetic_island"], sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main())
