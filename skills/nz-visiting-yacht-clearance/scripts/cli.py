#!/usr/bin/env python3
"""Customs' published ports, notices and steps for yachts and small craft from overseas."""
from __future__ import annotations

import re
from datetime import datetime

import customs

URL = customs.SITE + "/travel-to-and-from-new-zealand/travel-by-sea/travel-to-and-from-new-zealand-by-small-craft"
TITLE = "Travel to and from New Zealand by small craft"
LISTS = {"arrival": "Ports of arrival", "departure": "Ports of departure"}
STAGES = {"changes": "Changes to small craft processes", "before": "Before you travel to New Zealand",
          "en-route": "En route to New Zealand", "arrival": "On arrival in New Zealand",
          "stay": "While you are in New Zealand", "departure": "Leaving New Zealand"}
NOTICE = re.compile(r"update\b[:\s]*(\d{1,2} [A-Za-z]+ \d{4})?", re.I)


def read_ports(page: customs.Page, direction: str, notes: list[str]) -> list[dict]:
    """The list lines, dated notices and other text of one port list, in page order."""
    found = [body for label, body in page.accordions() if label.casefold() == LISTS[direction].casefold()]
    if len(found) != 1:
        raise customs.Changed(f"the page no longer has one part headed {LISTS[direction]!r}")
    rows, lead = [], None
    for line in customs.lines_of(found[0], URL):
        row = {"kind": "guidance", "direction": direction, "text": line["text"], "links": line["links"]}
        notice = NOTICE.match(line["text"])
        if notice:
            row.update(kind="notice", notice_date=None)
            try:
                row["notice_date"] = datetime.strptime(notice[1] or "", "%d %B %Y").date().isoformat()
            except ValueError:
                notes.append(f"A notice under {LISTS[direction]} has no readable date: {line['text'][:60]!r}")
        elif line["kind"] == "item":
            row.update(kind="port", listed_under=lead)
        else:
            lead = line["text"]
        rows.append(row)
    if not any(row["kind"] == "port" for row in rows):
        raise customs.Changed(f"no ports are listed under {LISTS[direction]!r}")
    return rows


def ports(args):
    page, notes = customs.page(URL, TITLE), []
    found = {direction: read_ports(page, direction, notes) for direction in LISTS}
    rows = [row for direction in LISTS for row in found[direction] if row["kind"] == "notice" or args.direction in (None, direction)]
    # A row says which list it was printed beside, since a notice may cover both directions.
    for row in rows:
        row["published_under"] = LISTS[row.pop("direction")]
    if args.place:
        rows = [row for row in rows if customs.has_words(args.place, row["text"])]
        for direction in LISTS:
            if args.direction in (None, direction) and not any(row["kind"] == "port" and row["published_under"] == LISTS[direction] for row in rows):
                rule = next((row["text"] for row in found[direction] if row["kind"] == "guidance" and " must " in row["text"]), None)
                notes.append(f"{args.place!r} is not on Customs' {direction} list." + (f" The page says: {rule}" if rule else ""))
    facts = {"source_url": URL, "total": len(rows), "partial": False, "notes": notes}
    facts.update(customs.dates(page, notes))
    return rows, facts


def steps(args):
    page, notes = customs.page(URL, TITLE), []
    heads = [node for node in page.find("h2") if customs.text_of(node).casefold() == STAGES[args.stage].casefold()]
    if len(heads) != 1:
        raise customs.Changed(f"the page no longer has one section headed {STAGES[args.stage]!r}")
    panels, inside = [], False
    for node in page.main.walk():
        if node.tag == "h2" and not node.inside("details"):
            inside = node is heads[0]
        elif node.tag == "details" and inside:
            panels.append(node)
    rows = []
    for label, body in page.accordions():
        if any(body in panel.walk() for panel in panels):
            for part in customs.sections(customs.lines_of(body, URL), label):
                rows.append({"kind": "step", "stage": STAGES[args.stage], **part})
    if not rows:
        raise customs.Changed(f"the section {STAGES[args.stage]!r} has no text")
    facts = {"source_url": URL, "total": len(rows), "partial": False, "notes": notes}
    facts.update(customs.dates(page, notes))
    return rows, facts


def show(row: dict) -> str:
    links = "".join(f"\n  {link['text']}: {link['url']}" for link in row["links"])
    if row["kind"] == "step":
        return " > ".join([*row["under"], row["heading"]]).upper() + "\n" + row["text"] + links
    when = f" dated {row['notice_date'] or 'unknown'}" if row["kind"] == "notice" else ""
    return f"[{row['published_under']}: {row['kind']}{when}] {row['text']}{links}"


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    where = sub.add_parser("ports", help="listed ports and marinas, with current notices")
    where.add_argument("direction", nargs="?", choices=tuple(LISTS))
    where.add_argument("--place", type=customs.words, help="only ports and notices naming this place")
    where.set_defaults(handler=ports)
    how = sub.add_parser("steps", help="the published steps for one stage")
    how.add_argument("stage", choices=tuple(STAGES))
    how.set_defaults(handler=steps)
    for command in (where, how):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
