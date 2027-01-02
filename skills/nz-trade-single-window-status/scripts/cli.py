#!/usr/bin/env python3
"""What New Zealand Customs says now about Trade Single Window: its statement, issues and planned maintenance."""
from __future__ import annotations

import customs

PAGE = customs.SITE + "/business/trade-single-window-tsw/current-tsw-status"
TITLE = "Current TSW status"


def tables(blocks: list, notes: list[str]) -> list[dict]:
    """Rows of each table under its own column names. Customs leaves the last column without one."""
    rows = []
    for table in (node for block in blocks for node in block.walk() if node.tag == "table"):
        head, *body = [row for row in customs.grid(table) if any(row)] or [[]]
        if [cell.casefold() for cell in head[:2]] != ["date and time", "comments"]:
            notes.append("A table on the page has new columns, so it is only in text.")
            continue
        for row in body:
            if len(set(row)) == 1:
                notes.append("A row without separate time and comment information is only in text.")
                continue
            rows.append({"date_and_time": row[0] or None, "comments": row[1] or None,
                         "more": " ".join(filter(None, row[2:])) or None})
    return rows


def now(_args):
    page, notes = customs.page(PAGE, TITLE), []
    blocks = page.body()
    lines = [line for block in blocks for line in customs.lines_of(block, PAGE)]
    # An issue may also be put in a collapsible part, which stands outside the text blocks.
    for label, panel in page.accordions():
        if not any(panel in block.walk() for block in blocks):
            blocks.append(panel)
            lines += [{"kind": "heading", "depth": 3, "text": label, "links": []}, *customs.lines_of(panel, PAGE)]
    alerts = customs.written(customs.lines_of(page.alerts, PAGE)) if page.alerts else ""
    if alerts:
        notes.append(f"The Customs site shows an alert above this page: {alerts}")
    if not lines:
        raise customs.Changed("the page no longer says anything about TSW")
    headings = [line["text"] for line in lines if line["kind"] == "heading"]
    if not headings:
        notes.append("The page has no headline statement now. Read text for what it says.")
    elif lines[0]["kind"] != "heading":
        notes.append("Customs has put text above the headline. Read text for all of it.")
    times = tables(blocks, notes)
    if not times:
        notes.append("The page lists no maintenance or outage times that can be read as a table.")
    facts = {"source_url": PAGE, "total": 1, "partial": not headings or any(note.endswith("only in text.") for note in notes), **customs.dates(page, notes)}
    notes.append("Customs does not say when it wrote the statement. This is what the page showed at the retrieval time, not a test of TSW.")
    facts["notes"] = notes
    return [{"statement": headings[0] if headings else None, "other_headings": headings[1:], "times": times, "times_zone": "New Zealand time (not stated on the page)",
             "site_alert": alerts or None, "text": customs.written(lines), "links": [link for block in blocks for link in customs.links_of(block, PAGE)], "url": PAGE}], facts


def show(row: dict) -> str:
    alert = f"ALERT on the Customs site:\n{row['site_alert']}\n\n" if row["site_alert"] else ""
    return alert + "Customs says:\n" + row["text"] + "".join(f"\n  {link['text']}: {link['url']}" for link in row["links"])


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    command = sub.add_parser("now", help="the statement, issues and maintenance times on the page")
    command.add_argument("--json", action="store_true")
    command.set_defaults(handler=now)
    return customs.run(argv, parser, PAGE, show)


if __name__ == "__main__":
    raise SystemExit(main())
