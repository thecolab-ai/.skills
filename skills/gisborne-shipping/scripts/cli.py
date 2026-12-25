#!/usr/bin/env python3
"""Canonical Python CLI for gisborne-shipping."""
from __future__ import annotations

import html
import unicodedata
import argparse
import re
from datetime import datetime, timedelta
from html import unescape
from pathlib import Path
import json
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

SOURCE_URL = "https://eastlandport.nz/operations/shipping-schedule"
PUBLISHER = "Eastland Port"
LICENCE = "© Eastland Port. All rights reserved."


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


ZONE = "Pacific/Auckland"
TABLES = {
    "inport": "Vessel Name|ARR|POB|ETD|Berth|Anchor|Port Agency|Exporter|Cargo Type|Last Port|Next Port",
    "arrivals": "Vessel Name|ETA|POB|ETD|Berth|Anchor|Port Agency|Exporter|Cargo Type|Last Port|Next Port",
    "cruise": "Vessel Name|POB|ETA|ETD|Berth|Anchor|Port Agency|Cargo Type|Passengers|Last Port|Next Port",
    "departures": "Vessel Name|Arrived|Departed|Port Agency|Exporter|Cargo Type|Last Port|Next Port",
}
TITLES = {"arrivals": "Expected arrivals", "cruise": "Cruise ship arrivals", "departures": "Departed vessels"}
TIME_FIELDS = {"ETA", "ETD", "POB", "ARR", "Arrived", "Departed"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())


def table_rows(section, board):
    columns = TABLES[board].split("|")
    # Each vessel cell contains a separate popup table. Read the main row
    # once, including rows initially hidden by the Show all vessels button.
    table = re.sub(r'<table class="no-print table table-dark table-sm">.*?</table>', "", section, flags=re.S)
    headers = [text(s) for s in re.findall(r"<th>(.*?)</th>", table, re.S)]
    if headers != columns or table.count("<table") != 1 or table.count("</table>") != 1:
        raise ValueError(f"Changed {board} table or headers")
    lines = re.findall(r'<tr class="(?:hide )?ship-item"[^>]*>(.*?)</tr>', table, re.S)
    if (len(lines) != table.count('class="shipname--name"')
            or any(table.count(t) != len(lines) + 1 for t in ("<tr", "</tr>"))):
        raise ValueError(f"Empty or incomplete {board} table. Schedule unknown")
    # Outside the vessel rows the table may hold its headings only.
    rest = table[table.index("<table"):table.index("</table>")]
    for line in lines:
        rest = rest.replace(line, "", 1)
    if text(rest) != " ".join(columns):
        raise ValueError(f"Unread text in the {board} table. Schedule unknown")
    rows, unknown = [], []
    for line in lines:
        cells = [text(c) or None for c in re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S)]
        if (len(cells) != len(columns) or len(cells) != line.count("<td") or len(cells) != line.count("</td>")
                or not cells[0] or re.search("colspan|rowspan", line)):
            raise ValueError(f"Missing vessel or changed {board} columns")
        row = dict(zip(columns, cells))
        row.pop("Anchor", None)  # Icon-only, no reliable text meaning.
        for key in sorted(TIME_FIELDS.intersection(row)):
            try:
                datetime.strptime(row[key] or "", "%d/%m/%Y %H:%M")
            except ValueError:
                row[key] = None
                unknown.append(f"{row['Vessel Name']} {key}")
        rows.append(row)
    if len(set(tuple(row.values()) for row in rows)) != len(rows):
        raise ValueError("Duplicate schedule rows")
    if rows and not any(row.get(k) for row in rows for k in TIME_FIELDS):
        raise ValueError("No readable schedule times")
    return rows, unknown


def parse(page, board, today):
    if "</html>" not in page or re.search(r'class="[^"]*pagination|\ufffd', page, re.I):
        raise ValueError("Incomplete or paginated Eastland schedule")
    empty_page.whole_list(page)
    stamp, = re.findall(r'<div class="shipping--last-updated[^"]*">\s*Last updated:\s*([^<]+)</div>', page)
    dates = re.findall(r"<h3>Vessels in Port today \((\d\d/\d\d/\d{4})\)</h3>", page)
    if len(dates) > 1:
        raise ValueError("Multiple port dates")
    port_day = datetime.strptime(dates[0], "%d/%m/%Y").date() if dates else None
    relative = re.fullmatch(r"(Today|Yesterday) at (.+)", stamp.strip(), re.I)
    if relative:
        datetime.strptime(relative[2], "%I:%M %p")
        days = 1 if relative[1].lower() == "yesterday" else 0
        updated = port_day - timedelta(days=days) if port_day else None
    else:
        updated = datetime.strptime(stamp.strip(), "%d/%m/%Y %I:%M %p").date()
    sections = re.findall(r'<section class="shipping-section shipping-section--([a-z]+)">(.*?)</section>', page, re.S)
    if (len(sections) != page.count('<section class="shipping-section ')
            or len(dict(sections)) != len(sections) or not set(dict(sections)) <= TABLES.keys()):
        raise ValueError("Unexpected or duplicate shipping sections")
    section = dict(sections).get(board)
    if not section or (board == "inport" and not port_day):
        raise ValueError(f"Missing {board} section. Schedule unknown")
    title = TITLES.get(board, f"Vessels in Port today ({dates[0]})" if dates else "")
    if not section.startswith(f"<h3>{title}</h3>"):
        raise ValueError(f"Unexpected {board} heading")
    rows, unknown = table_rows(section, board)
    if not rows:
        # The port prints an empty table without a notice, as it would if the schedule had failed.
        raise ValueError(f"The {board} table has no rows and does not say that there are none")
    warnings = ["Published schedule only. Live position, availability and schedule horizon unknown.",
                "Times DD/MM/YYYY HH:MM, Pacific/Auckland assumed. Blank cells unknown. Anchor icons omitted."]
    if unknown:
        warnings.append(f"Unknown timestamps ({len(unknown)}): {', '.join(unknown)}.")
    if relative:
        warnings.append("Relative update based on the in-port heading. Date: " +
                        (updated.isoformat() if updated else "unknown"))
    if updated != today or port_day != today:
        warnings.append("Potentially stale or inconsistent dates. Current movements unknown.")
    return rows, dict(board=board, heading=title, latest_data=stamp.strip(),
                      update_date=updated.isoformat() if updated else None,
                      in_port_date=port_day.isoformat() if port_day else None,
                      time_zone=ZONE, warnings=warnings)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("board", choices=TABLES)
    parser.add_argument("--vessel", help="part of a vessel name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        vessel = plain(args.vessel)
        if args.vessel is not None and not vessel:
            raise InputError("Supply a vessel name")
        page = nzfetch.fetch_text(SOURCE_URL, allowed_hosts={"eastlandport.nz"}, timeout=15, same_page=True)
        items, info = parse(page, args.board, nztime.now().date())
        rows = [r for r in items if vessel in plain(r["Vessel Name"])]
        if not rows:
            raise InputError("No matching vessel in the selected table. Schedule unknown")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        meta.update(**info, total=len(items), returned=len(rows), paging_complete=True, partial=True)
    except (ValueError, nzfetch.FetchError) as exc:
        if isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError):
            code = 6 if str(exc).startswith(("HTTP 404 ", "HTTP 410 ")) else 5
        else:
            code = 2 if isinstance(exc, InputError) else 6
        if "--json" in argv:
            meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
            print(json.dumps(error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"{exc} ({SOURCE_URL})", file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
    else:
        print(info["heading"], f"{len(rows)} of {len(items)} rows", "Last updated " + info["latest_data"],
              *info["warnings"], sep="\n")
        print(" | ".join(rows[0]))
        for row in rows:
            print(" | ".join(v or "unknown" for v in row.values()))
        print(LICENCE, SOURCE_URL, "Retrieved " + meta["retrieved_at"], sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
