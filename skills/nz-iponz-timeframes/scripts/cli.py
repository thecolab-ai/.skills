#!/usr/bin/env python3
"""How long IPONZ says it is taking to examine trade marks, patents and designs and answer correspondence."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nztime  # noqa: E402
from page_reader import Node, blocks, content, table_rows  # noqa: E402
from runtime import Parser, answer, fetch_page, has_words, plain, query_words, run  # noqa: E402

HOST = "www.iponz.govt.nz"
PAGE = "https://www.iponz.govt.nz/support/timeframes/"
OWNER = "Intellectual Property Office of New Zealand"
TERMS = ("Crown copyright, IPONZ. Free for personal or in-house use if accurate, current and acknowledged: "
         "https://www.iponz.govt.nz/about-iponz/copyright/")
RIGHTS = {"trade-mark": "trade marks", "patent": "patents", "design": "designs",
          "plant-variety": "plant variety rights", "geographical-indication": "geographical indications (gis)",
          "proceedings": "proceedings"}
SECTIONS = {plain(title): right for right, title in RIGHTS.items()}
ALIASES = {"trademark": "trade-mark", "tm": "trade-mark", "plant-variety-right": "plant-variety", "pvr": "plant-variety",
           "gi": "geographical-indication", "hearing": "proceedings", "opposition": "proceedings", "proceeding": "proceedings"}

DURATION = re.compile(r"(?:\b(within|up to|not less than|at least|about|approximately) )?\b(\d+)"
                      r"(?: ?(?:-|\u2013|to) ?(\d+))? (working days?|calendar days?|days?|weeks?|months?|years?)\b", re.I)
AS_OF = re.compile(r"current as of ((?:\d{1,2} )?[A-Z][a-z]+ \d{4})")
START = re.compile(r"^\s*(?:of|from|after) (.+?)(?:\.(?:\s|$)|$)")
ABOUT_TIMES = re.compile(r"(?:this|these) (?:timeframe|estimate|time)s?\b", re.I)
CONDITION = re.compile(r"\bonly if\b", re.I)


def right(value: str) -> str:
    name = plain(value).replace(" ", "-")
    name = name if name in RIGHTS else name.removesuffix("s")
    name = ALIASES.get(name, name)
    if name not in [*RIGHTS, "all"]:
        raise argparse.ArgumentTypeError(f"{value!r} is not one of {', '.join([*RIGHTS, 'all'])}")
    return name


def iso(text: str) -> str:
    try:
        return datetime.strptime(text, "%d %B %Y").strftime("%Y-%m-%d")
    except ValueError:
        return datetime.strptime(text, "%B %Y").strftime("%Y-%m")


def duration(text: str):
    """The one length of time in the text, and what it is counted from when the text says so."""
    found = list(DURATION.finditer(text))
    if len(found) != 1:
        raise ValueError(f"{len(found)} lengths of time in {text[:90]!r}")
    m = found[0]
    unit = m[4].lower()
    start = START.match(text[m.end():])
    return {"timeframe": m[0], "value": int(m[2]), "value_to": int(m[3]) if m[3] else None,
            "unit": unit if unit.endswith("s") else unit + "s", "limit": (m[1] or "").lower() or None,
            "counted_from": start[1] if start else None}


def strong_pairs(node):
    """'<strong>Name</strong><br>text' repeated in one paragraph, as (name, text) pairs."""
    pairs = []
    for child in node.children:
        if isinstance(child, Node) and child.tag in {"strong", "b"} and child.text():
            pairs.append([child.text(), ""])
        elif pairs:
            pairs[-1][1] += child if isinstance(child, str) else " " + child.text()
    return [(name, " ".join(text.split())) for name, text in pairs]


def queue(area, this_month):
    """The 'Currently examining' box: the filing date IPONZ has reached."""
    boxes = [n for n in area.walk() if "block-content-referral" in n.attrs.get("class", "").split()
             and "currently examining" in n.text().lower()]
    if len(boxes) != 1:
        raise ValueError(f"{len(boxes)} 'Currently examining' boxes")
    text = " ".join(n.text() for n in boxes[0].all("p"))
    m = re.search(r"\bOver ([A-Z][a-z]+) .*?submitted up to:? (\d{1,2} [A-Z][a-z]+ \d{4})", text)
    if not m:
        raise ValueError(f"'Currently examining' wording changed: {text[:120]!r}")
    datetime.strptime(m[1], "%B")
    note = None if m[1] == this_month else (
        f"The 'Currently examining' box is for {m[1]} but it is now {this_month} in New Zealand, so it may be out of date.")
    return {"right": "trade-mark", "kind": "queue", "stage": "Applications",
            "item": "New applications being examined now were submitted up to", "submitted_up_to": iso(m[2]),
            "queue_month": m[1], "text": text, "current_as_of": None}, boxes[0], note


def parse(page: str, this_month: str):
    area = content(page)
    rows, skipped, notes, seen = [], [], [], []
    box = None
    try:
        row, box, note = queue(area, this_month)
        rows.append(row)
        notes += [note] if note else []
    except ValueError as exc:
        skipped.append(f"trade-mark queue: {exc}")
    inside = {id(n) for n in box.walk()} if box else set()
    section = stage = heading = lead = None
    group = []  # rows waiting for a "current as of" line under the same heading

    def add(item, text, length, extra=None):
        entry = {"right": section, "kind": "timeframe", "stage": stage, "item": item, **length,
                 "text": text, "current_as_of": None, **(extra or {})}
        rows.append(entry)
        group.append(entry)

    for kind, node in blocks(area):
        if id(node) in inside:
            continue
        text = node.text()
        if kind == "h2":
            section, stage, heading, lead, group = SECTIONS.get(plain(text)), None, None, None, []
            if section:
                seen.append(section)
            elif DURATION.search(text):
                skipped.append(f"heading {text[:80]!r} not understood")
            continue
        if kind == "h3":
            stage, heading, lead, group = text, None, None, []
            continue
        if kind == "h4":
            heading, lead, group = text, None, []
            continue
        if section is None:
            if DURATION.search(text):
                skipped.append(f"timeframe outside a known section: {text[:90]!r}")
            continue
        try:
            dated = AS_OF.search(text)
            if dated and ABOUT_TIMES.match(text):
                pass  # says when the times above were set, and may quote an old or usual one
            elif kind == "table":
                read_table(node, heading or stage, lead, add)
            elif kind == "li":
                if DURATION.search(text):
                    name, dash, _ = re.split(r"( [\u2013\u2014-] )", text, maxsplit=1)
                    add(name, text, duration(text))
            elif strong := [p for p in strong_pairs(node) if DURATION.search(p[1])]:
                for name, value in strong:
                    add(name, f"{name}: {value}", duration(value))
            elif CONDITION.search(text) and DURATION.search(text):
                rows.append({"right": section, "kind": "condition", "stage": stage, "item": heading or stage,
                             "text": text, "current_as_of": None})
            elif DURATION.search(text):
                add(heading or stage, text, duration(text))
            else:
                lead = text
            if dated:
                for entry in group:
                    entry.update(current_as_of=iso(dated[1]), update_note=text)
        except ValueError as exc:
            skipped.append(f"{section} {heading or stage}: {exc}")
    repeated = {s for s in seen if seen.count(s) > 1}
    if repeated or not {"trade-mark", "patent", "design"} <= set(seen):
        raise ValueError(f"the trade mark, patent and design sections were not found once each (found {seen})")
    return rows, skipped, notes


def read_table(node, title, lead, add):
    table = table_rows(node)
    if [plain(c.text()) for c in table[0]] != ["technology class", "duration"] or len(table) < 2:
        raise ValueError("table headings changed")
    counted = re.search(r"\bbetween the (.+?) and the issuance of the first examination report\b", lead or "")
    problems = []
    for cells in table[1:]:
        try:
            name, value = (c.text() for c in cells)
            length = duration(value)
        except ValueError as exc:
            problems.append(str(exc))
            continue
        add(f"First examination report, {name} patents", f"{name}: {value}. {lead or title or ''}".strip(),
            {**length, "counted_from": counted[1] if counted else None}, {"technology_class": name})
    if problems:
        raise ValueError("table row: " + "; ".join(problems))


def show(args):
    rows, skipped, notes = parse(fetch_page(PAGE, HOST), nztime.now().strftime("%B"))
    if args.right != "all":
        rows = [r for r in rows if r["right"] == args.right]
        named = tuple(RIGHTS)
        skipped = [s for s in skipped if s.startswith(args.right) or not s.startswith(named)]
        if args.right != "trade-mark":
            notes = []
        if not rows:
            raise ValueError(f"no {args.right} timeframes could be read. " + "; ".join(skipped[:3]))
    total = len(rows)
    if args.find:
        rows = [r for r in rows if has_words(args.find, r["item"], r["stage"], r["text"], r["right"])]
    dates = [r["current_as_of"] for r in rows if r["current_as_of"]]
    if any(r["kind"] == "timeframe" and not r["current_as_of"] for r in rows):
        notes.append("Entries with no current_as_of carry no date on the page.")
    notes.append("Working days and months are IPONZ's own units. These are IPONZ's estimates and targets, not guarantees.")
    return answer(rows, source_url=PAGE, latest=max(dates) if dates else None, skipped=skipped, total=total, notes=notes)


def render(args, payload):
    print("IPONZ published timeframes")
    if not payload["results"]:
        print(f"Nothing on the timeframes page matches {args.find!r}.")
    for row in payload["results"]:
        print(f"{row['right']} | {row['stage']} | ", end="")
        if row["kind"] == "queue":
            print(f"{row['item']} {row['submitted_up_to']} (stated for {row['queue_month']})")
        elif row["kind"] == "condition":
            print(f"Condition: {row['text']}")
        else:
            start = f", counted from {row['counted_from']}" if row["counted_from"] else ""
            dated = f" [as of {row['current_as_of']}]" if row["current_as_of"] else ""
            shown = f"{row['item']}: {row['timeframe']}{start}"
            if row["text"].startswith(row["item"]) or "technology_class" in row:
                print(shown + dated)
            else:
                print(f"{row['item']}: {row['text']}{dated}")


def build_parser():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    show_parser = sub.add_parser("show", help="published examination and correspondence timeframes")
    show_parser.add_argument("right", nargs="?", type=right, default="all", help=", ".join([*RIGHTS, "all"]) + " (default all)")
    show_parser.add_argument("--find", type=query_words, help="only entries containing these words")
    show_parser.add_argument("--json", action="store_true", help="machine-readable output")
    show_parser.set_defaults(handler=show)
    return parser


def main(argv=None):
    return run(argv, build_parser, render, source_url=PAGE, publisher=OWNER, licence=TERMS)


if __name__ == "__main__":
    raise SystemExit(main())
