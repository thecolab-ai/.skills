#!/usr/bin/env python3
"""Published due dates for New Zealand excise entries and payments."""
from __future__ import annotations

import argparse
import calendar
import re
from datetime import date, datetime

import customs

URL = customs.SITE + "/business/excise/entry-lodgement-timing"
TITLE = "Entry lodgement timing"
CYCLES = {"monthly": "monthly entry and payment", "six-monthly": "six monthly lodgement and payment",
          "annual": "12 monthly lodgement and payment"}

FAR = 100


def month(value: str) -> date:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value):
        raise argparse.ArgumentTypeError("must be a month written YYYY-MM")
    return datetime.strptime(value, "%Y-%m").date()


def period(text: str) -> tuple[date, date] | None:
    """"December 2026" or "July 2025 - December 2025" as its first and last day."""
    parts = re.split(r"\s*(?:-|–|—|\bto\b)\s*", text)
    try:
        ends = [datetime.strptime(part, "%B %Y").date() for part in parts]
    except ValueError:
        return None
    if len(ends) > 2 or ends[-1] < ends[0]:
        return None
    return ends[0], ends[-1].replace(day=calendar.monthrange(ends[-1].year, ends[-1].month)[1])


def columns(head: list[str]) -> dict[int, tuple[str, tuple[str, ...]]] | None:
    """What each due date column holds and for which products."""
    found = {}
    for at, name in enumerate(head[1:], 1):
        lower = name.casefold()
        if lower.startswith("entry due"):
            found[at] = ("entry_due", ())
        elif lower.startswith("payment due"):
            products = tuple(p for p in ("alcohol", "fuel", "tobacco") if p in lower) or ("alcohol",)
            found[at] = ("payment_due_" + "_".join(products), products)
        else:
            return None
    kinds = [kind for kind, _products in found.values()]
    return found if "entry_due" in kinds and any(k.startswith("payment") for k in kinds) and len(set(kinds)) == len(kinds) else None


def read_cycle(page: customs.Page, cycle: str) -> tuple[list[dict], list[str]]:
    """One calendar's rows, and a line for each row that could not be read."""
    tables = [t for label, body in page.accordions() if label.casefold().startswith(CYCLES[cycle])
              for t in body.walk() if t.tag == "table"]
    if len(tables) != 1:
        raise customs.Changed(f"the page no longer has one {cycle} calendar")
    lines = customs.grid(tables[0])
    held = columns(lines[0]) if lines and "removed" in lines[0][0].casefold() else None
    if held is None:
        raise customs.Changed(f"the {cycle} calendar has new columns")
    rows, skipped = [], []
    for cells in lines[1:]:
        if not any(cells):
            continue
        span = period(cells[0]) if len(cells) == len(lines[0]) else None
        if span is None:
            skipped.append(f"{cycle}: {' | '.join(cells)[:80]!r}")
            continue
        row = {"cycle": cycle, "goods_removed": cells[0], "removed_from": span[0].isoformat(), "removed_to": span[1].isoformat()}
        problems = []
        for at, (kind, _products) in held.items():
            row[kind], row[kind + "_date"] = cells[at] or None, None
            try:
                due = datetime.strptime(cells[at], "%d %B %Y").date()
            except ValueError:
                problems.append(f"{kind} is printed as {cells[at]!r}, which is not a date")
                continue
            if due <= span[1]:
                problems.append(f"{kind} is printed as {cells[at]}, which is before the end of the removal period ({cells[0]})")
            elif (due - span[1]).days > FAR:
                problems.append(f"{kind} is printed as {cells[at]}, which is over {FAR} days after the removal period ({cells[0]})")
            else:
                row[kind + "_date"] = due.isoformat()
        row["problems"] = problems
        rows.append(row)
    if not rows:
        raise customs.Changed(f"the {cycle} calendar has no rows")
    return rows, skipped


def dates(args):
    if args.product in ("fuel", "tobacco") and args.cycle in ("six-monthly", "annual"):
        raise customs.InputError(f"Customs publishes the {args.cycle} cycle for alcohol only")
    page, notes, rows, skipped, lost = customs.page(URL, TITLE), [], [], [], []
    wanted = [args.cycle] if args.cycle else ["monthly"] if args.product in ("fuel", "tobacco") else list(CYCLES)
    covers = {}
    for cycle in wanted:
        try:
            found, bad = read_cycle(page, cycle)
        except customs.Changed as exc:
            lost.append(str(exc))
            continue
        skipped += bad
        covers[cycle] = {"from": found[0]["removed_from"], "to": found[-1]["removed_to"]}
        if args.removed:
            found = [r for r in found if r["removed_from"] <= args.removed.isoformat() <= r["removed_to"]]
            if not found:
                notes.append(f"No {cycle} date is published for {args.removed:%B %Y}. That calendar covers goods removed "
                             f"from {covers[cycle]['from']} to {covers[cycle]['to']}.")
        rows += found
    if not covers:
        raise customs.Changed("; ".join(lost))
    notes += [f"Not read: {line}." for line in lost]
    if skipped:
        notes.append(f"{len(skipped)} row(s) could not be read and were left out: {'; '.join(skipped[:5])}.")
    if args.product:
        other = "payment_due_fuel_tobacco" if args.product == "alcohol" else "payment_due_alcohol"
        for row in rows:
            row["problems"] = [p for p in row["problems"] if not p.startswith(other + " ")]
            row.pop(other, None), row.pop(other + "_date", None)
    wrong = [f"{r['goods_removed']} ({r['cycle']}): {p}" for r in rows for p in r["problems"]]
    notes += [f"Printed date looks wrong. {line}. Check it with Customs." for line in wrong]
    facts = {"source_url": URL, "total": len(rows), "calendars": covers, "skipped": len(skipped),
             "partial": bool(skipped or lost), "notes": notes}
    facts.update(customs.dates(page, notes))
    return rows, facts


def rules(_args):
    page, notes = customs.page(URL, TITLE), []
    rows = [part for label, body in page.accordions() if not label.casefold().startswith(tuple(CYCLES.values()))
            for part in customs.sections(customs.lines_of(body, URL), label)]
    if not any("penalt" in row["heading"].casefold() for row in rows) or len(rows) < 3:
        raise customs.Changed("the page's rules are missing")
    facts = {"source_url": URL, "total": len(rows), "partial": False, "notes": notes}
    facts.update(customs.dates(page, notes))
    return rows, facts


def show(row: dict) -> str:
    if "heading" in row:
        links = "".join(f"\n  {link['text']}: {link['url']}" for link in row["links"])
        return " > ".join([*row["under"], row["heading"]]).upper() + "\n" + row["text"] + links
    names = {"entry_due": "Entry due", "payment_due_fuel_tobacco": "Payment due (fuel and tobacco)",
             "payment_due_alcohol": "Payment due (alcohol)"}
    lines = [f"  {names.get(key, key.replace('_', ' '))}: {value}" for key, value in row.items()
             if key.startswith(("entry_due", "payment_due")) and not key.endswith("_date")]
    return "\n".join([f"Goods removed {row['goods_removed']} ({row['cycle']})", *lines, *(f"  CHECK: {p}" for p in row["problems"])])


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    when = sub.add_parser("dates", help="published entry and payment due dates")
    when.add_argument("--removed", type=month, help="month the goods were removed, YYYY-MM")
    when.add_argument("--cycle", choices=tuple(CYCLES))
    when.add_argument("--product", choices=("alcohol", "fuel", "tobacco"))
    when.set_defaults(handler=dates)
    text = sub.add_parser("rules", help="published text on cycles, nil returns and penalties")
    text.set_defaults(handler=rules)
    for command in (when, text):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
