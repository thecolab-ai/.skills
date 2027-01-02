#!/usr/bin/env python3
"""What IPONZ charges for New Zealand trade mark, patent and design services."""
from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from page_reader import Node, blocks, content, table_rows  # noqa: E402
from runtime import Parser, answer, fetch_page, has_words, plain, query_words, run  # noqa: E402

HOST = "www.iponz.govt.nz"
PAGES = {"trade-mark": "https://www.iponz.govt.nz/get-ip/trade-marks/fees/",
         "patent": "https://www.iponz.govt.nz/get-ip/patents/fees/",
         "design": "https://www.iponz.govt.nz/get-ip/designs/fees/"}
OWNER = "Intellectual Property Office of New Zealand"
TERMS = ("Crown copyright, IPONZ. Free for personal or in-house use if accurate, current and acknowledged: "
         "https://www.iponz.govt.nz/about-iponz/copyright/")
UPDATED = re.compile(r"\bupdated (?:on )?(\d{1,2} [A-Z][a-z]+ \d{4})")
AMOUNT = re.compile(r"\$(\d{1,3}(?:,\d{3})+|\d+)(\.\d\d)?(?: (.+))?")


def right(value: str) -> str:
    name = plain(value).replace(" ", "-")
    name = {"trademark": "trade-mark", "tm": "trade-mark"}.get(name.removesuffix("s"), name.removesuffix("s"))
    if name not in PAGES and value != "all":
        raise argparse.ArgumentTypeError(f"{value!r} is not one of {', '.join([*PAGES, 'all'])}")
    return value if value == "all" else name


def split_item(cell):
    """The item's own words, and the conditions IPONZ lists under it."""
    conditions = [li.text() for li in cell.all("li")]
    words = Node(cell.tag)
    words.children = [c for c in cell.children if not (isinstance(c, Node) and c.tag in {"ul", "ol"})]
    if len(words.all("li")):
        raise ValueError("a list inside the item text")
    return words.text(), conditions


def fee(cells):
    if len(cells) != 2:
        raise ValueError(f"{len(cells)} cells where 2 were expected")
    item, conditions = split_item(cells[0])
    text = cells[1].text()
    m = AMOUNT.fullmatch(text)
    if not item or not m:
        raise ValueError(f"amount {text!r} for {item[:80]!r}")
    amount = float(m[1].replace(",", "") + (m[2] or ""))
    return {"item": item, "conditions": conditions, "nzd": int(amount) if amount.is_integer() else amount,
            "amount_text": text, "amount_applies": m[3],
            "kind": "reduction" if re.search(r"\breduction\b", item, re.I) else "fee"}


def parse(page: str, kind: str):
    """Return (fees, notes by section, statement about GST, skipped) for one right's page."""
    rows, notes, skipped, about = [], {}, [], {}
    gst = page_date = section_date = section = part = None
    for tag, node in blocks(content(page)):
        text = node.text()
        if tag == "h2":
            section, part, section_date = text, None, None
        elif tag in {"h3", "h4"}:
            part = text
        elif tag == "table":
            title = " - ".join(t for t in (section, part) if t)
            head, *body = table_rows(node)
            if [plain(c.text()) for c in head] != ["item", "amount excluding gst"] or not body:
                skipped.append(f"{kind} {title}: table headings changed")
                continue
            for cells in body:
                try:
                    rows.append({"right": kind, "section": title, **fee(cells), "gst": "excluded",
                                 "fees_updated": section_date or page_date, "source_url": PAGES[kind]})
                except ValueError as exc:
                    skipped.append(f"{kind} {title}: {exc}")
        else:
            if section is None and "GST" in text:
                gst = text
            if m := UPDATED.search(text):
                when = datetime.strptime(m[1], "%d %B %Y").date().isoformat()
                if section is None:
                    page_date = when
                else:
                    section_date = when
                    about[section] = text  # such as "The Patent Cooperation Treaty (PCT) international fees, ..."
            links = " ".join(a.text() for a in node.all("a"))
            if section and tag == "p" and text not in (links, "") and not re.match(r"See\b", text) and not text.endswith(":"):
                notes.setdefault(section, []).append(text)
    if not rows:
        raise ValueError(f"no fees could be read from the {kind} page. " + "; ".join(skipped[:3]))
    if not gst or "New Zealand Dollars" not in gst or "do not include GST" not in gst:
        raise ValueError(f"the {kind} page no longer says its fees are NZD without GST")
    return rows, notes, gst, skipped, about


def show(args):
    wanted = list(PAGES) if args.right == "all" else [args.right]
    rows, notes, gst, skipped, failures, titles = [], {}, None, [], [], {}
    for kind in wanted:
        try:
            found, remarks, gst, bad, titles[kind] = parse(fetch_page(PAGES[kind], HOST), kind)
        except (nzfetch.FetchError, ValueError) as exc:
            failures.append(exc)
            skipped.append(f"all {kind} fees: {exc}")
            continue
        rows += found
        notes[kind] = remarks
        skipped += bad
    if not rows:
        raise failures[0]
    total = len(rows)
    if args.find:
        # The word "fee" is on few of the lines, and "PCT" is in the heading text of its section only.
        rows = [r for r in rows if has_words(args.find, r["right"], r["section"], r["item"], *r["conditions"], r["amount_text"],
                                             r["kind"], titles[r["right"]].get(r["section"].split(" - ")[0]))]
    if not rows and failures:
        raise failures[0]
    shown = {(r["right"], r["section"].split(" - ")[0]) for r in rows}
    conditions = [{"right": k, "section": s, "text": t} for k, v in notes.items() for s, ts in v.items()
                  if (k, s) in shown for t in ts]
    dates = [r["fees_updated"] for r in rows if r["fees_updated"]]
    facts = ["Fees with no fees_updated carry no date on the page."] if len(dates) < len(rows) else []
    return answer(rows, source_url=PAGES[wanted[0]], latest=max(dates) if dates else None, skipped=skipped,
                  source_pages=[PAGES[k] for k in wanted], currency="NZD", gst_statement=gst, total=total,
                  section_notes=conditions, notes=facts)


def render(args, payload):
    meta = payload["meta"]
    print("IPONZ fees in NZD, GST not included")
    if not payload["results"]:
        print(f"No fee on the pages read matches {args.find!r}.")
    for row in payload["results"]:
        dated = f" [updated {row['fees_updated']}]" if row["fees_updated"] else ""
        less = " (a reduction, not a charge)" if row["kind"] == "reduction" else ""
        print(f"{row['right']} | {row['section']} | {row['item'].rstrip(':')}: {row['amount_text']}{less}{dated}")
        for condition in row["conditions"]:
            print(f"    - {condition}")
    for note in meta["section_notes"]:
        print(f"{note['right']} {note['section']}: {note['text']}")
    print(meta["gst_statement"])
    if len(meta["source_pages"]) > 1:
        print("Pages: " + " ".join(meta["source_pages"]))


def build_parser():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("show", help="the published fee schedule")
    one.add_argument("right", nargs="?", type=right, default="all", help="trade-mark, patent, design or all (default)")
    one.add_argument("--find", type=query_words, help="only fees containing these words")
    one.add_argument("--json", action="store_true", help="machine-readable output")
    one.set_defaults(handler=show)
    return parser


def main(argv=None):
    return run(argv, build_parser, render, source_url=PAGES["trade-mark"], publisher=OWNER, licence=TERMS)


if __name__ == "__main__":
    raise SystemExit(main())
