#!/usr/bin/env python3
"""List the toxic algae warnings Otago Regional Council currently posts."""
import re
import sys
from datetime import datetime

from answer import Parser, fold, main as run, need, nzfetch, skips
from dom import blocks, inside, read, table, text
from nztime import NZ

HOST = "www.orc.govt.nz"
PAGE = "https://www.orc.govt.nz/environment/water-care/toxic-algae-warnings"
SOURCE = {
    "source_url": PAGE,
    "publisher": "Otago Regional Council",
    "licence": "© Otago Regional Council. Personal, informational and not-for-profit use, with a prominent copyright acknowledgement: "
               "https://www.orc.govt.nz/privacy-and-tscs",
}
WARNINGS, HOTSPOTS = "current-toxic-algae-warnings", "known-cyanobacteria-hotspots-in-otago"
HEADINGS = ["toxic algae location in otago", "date issued/updated"]
NONE_NOW = re.compile(r"\b(?:no|not any)\b[^.]{0,30}\btoxic algae (?:warnings?|alerts?)\b|\bno (?:current |active )*warnings?\b", re.I)
SCOPE = ("Warnings posted on the council's page now. The council says toxic algae may also be at places that are not listed and that conditions can change "
         "quickly, so a place missing from this list is not an all-clear.")


def section(markup, anchor):
    """The part of the page from one jump link target to the next."""
    parts = re.split(r'<a\s+id="([^"]*)"[^>]*>', markup)
    found = [parts[spot + 1] for spot in range(1, len(parts) - 1, 2) if parts[spot] == anchor]
    need(len(found) == 1, f"the page has no single {anchor!r} section")
    return read(found[0], whole=False)


def page_date(markup):
    found = re.search(r'"dateModified"\s*:\s*"([0-9T:.\-]+(?:Z|[+-][0-9:]+))"', markup)
    return datetime.fromisoformat(found[1].replace("Z", "+00:00")).astimezone(NZ).isoformat(timespec="seconds") if found else None


def warnings(markup, today):
    part = section(markup, WARNINGS)
    said = [line for node in part.find("p") if not node.inside("table") for line in blocks(node)]
    rows, skipped, notes = [], [], []
    tables = [table(node) for node in part.find("table")]
    for grid in tables:
        need(grid and [fold(text(cell)) for cell in grid[0]] == HEADINGS, "the warning table headings have changed")
        for number, cells in enumerate(grid[1:], 1):
            place, stamp = text(cells[0]) if cells else "", text(cells[-1]) if len(cells) > 1 else ""
            if not place and not stamp:
                continue
            crossed = any(node.tag in ("s", "del", "strike") for cell in cells for node in inside(cell))
            if not place or len(cells) != 2 or cells[0] is cells[1] or crossed:
                skipped.append({"record": place or f"table row {number}", "reason": "crossed out" if crossed else f"no clear place and date: {text(cells[0].parent)!r}"})
                continue
            try:
                issued = datetime.strptime(stamp, "%d %B %Y").date()
                need(issued <= today, "in the future")
                issued = issued.isoformat()
            except ValueError:
                issued = None
                notes.append(f"The date for {place} is published as {stamp or 'nothing'!r}, which is not a usable date. The warning is still listed.")
            rows.append({"location": place, "issued_or_updated": issued, "date_as_published": stamp or None})
    if not rows and not skipped:
        need(any(NONE_NOW.search(line) for line in said), "no warnings are listed and the page does not say there are none")
    return rows, skipped, said, notes


def hotspots(markup):
    rows, kind = [], None
    for node in section(markup, HOTSPOTS).root.walk():
        if node.tag == "h3":
            kind = text(node).rstrip(":").strip()
        elif node.tag == "li" and text(node):
            rows.append({"location": text(node), "kind": kind})
    need(rows, "no hotspots are listed")
    return rows


def work(args):
    markup = nzfetch.fetch_text(PAGE, allowed_hosts={HOST}, timeout=30, same_page=True)
    read(markup, title="Toxic algae warnings")
    updated = page_date(markup)
    if args.command == "hotspots":
        return hotspots(markup), {"page_updated": updated, "notes": ["Places where the council says toxic algae is known to occur. These are not current warnings."]}
    rows, skipped, said, notes = warnings(markup, datetime.now(NZ).date())
    dates = [row["issued_or_updated"] for row in rows if row["issued_or_updated"]]
    meta = {"latest_data": max(dates) if dates else updated, "page_updated": updated, "scope": SCOPE, "council_statements": said,
            "warnings_posted": len(rows), **skips(skipped), "notes": notes}
    if args.place:
        found = [row for row in rows if fold(args.place) in fold(row["location"])]
        if not found:
            notes.append(f"No posted warning names {args.place!r}. That is not an all-clear. Posted now: {'; '.join(row['location'] for row in rows) or 'none'}.")
            try:
                known = [row["location"] for row in hotspots(markup) if fold(args.place) in fold(row["location"])]
            except ValueError as exc:
                known = []
                notes.append(f"The list of known hotspots could not be checked: {exc}.")
            if known:
                notes.append(f"The council lists {'; '.join(known)} as a known hotspot.")
        rows = found
    return rows, {**meta, "matched": len(rows), "returned": len(rows), "truncated": False}


def line(row):
    if "kind" in row:
        return f"{row['location']} ({row['kind']})"
    return f"{row['location']}: warning issued or updated {row['issued_or_updated'] or row['date_as_published'] or 'on an unknown date'}"


def parser():
    top = Parser(description=__doc__)
    sub = top.add_subparsers(dest="command", required=True)
    now = sub.add_parser("warnings", help="toxic algae warnings posted now")
    now.add_argument("--place", help="part of a lake, dam, river or town name")
    known = sub.add_parser("hotspots", help="places where the council says toxic algae is known to occur")
    for command in (now, known):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def main(argv):
    return run(argv, parser(), work, line, SOURCE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
