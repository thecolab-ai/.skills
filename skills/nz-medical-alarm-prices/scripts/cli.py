#!/usr/bin/env python3
"""Weekly medical alarm prices from the suppliers accredited by New Zealand's Ministry of Social Development."""
from __future__ import annotations

import re
from typing import Any

import dom
import msd
from runtime import InputError, Parser, SourceChanged, given, plain, run

URL = msd.SITE + "/eligibility/health-and-disability/medical-alarms"
PUBLISHER = "Work and Income, Ministry of Social Development"
TYPES = {"in-home": "in home medical alarm price per week", "anywhere": "anywhere medical alarm price per week"}
PRICE_COLUMNS = ["accredited supplier", "one alarm", "extra alarm at the same address"]
CONTACT_COLUMNS = ["name", "phone number", "email address"]
RULES = ("who can get it", "medical alarm costs", "what you can get", "how to apply")
MIXED = ("Prices are NZ dollars per week. The source says the extra price may be different when one person has an "
         "in-home alarm and the other an anywhere alarm, and gives no figure for that.")


def price(cell: str) -> float:
    found = re.fullmatch(r"\$\s*(\d{1,3}\.\d\d)", cell.strip())
    if not found:
        raise ValueError(f"unreadable price {cell!r}")
    return float(found[1])


def read(page: msd.Page) -> tuple[list[dict], list[dict], dict[str, str]]:
    """One record per supplier, joined by name across the contact table and the two price tables."""
    suppliers: dict[str, dict[str, Any]] = {}
    skipped: list[dict] = []
    notes: dict[str, str] = {}
    seen: list[str] = []
    heading = ""

    def supplier(name: str) -> dict[str, Any]:
        return suppliers.setdefault(plain(name), {"supplier": name, "phone": None, "email": None, "website": None,
                                                  "prices": {kind: None for kind in TYPES}})

    for tag, text, node in page.blocks:
        if tag != "table":
            heading = text if re.fullmatch("h[2-6]", tag) else heading
            continue
        (head, _), *body = dom.row_nodes(node)
        columns = [plain(cell) for cell in head]
        if columns == CONTACT_COLUMNS:
            seen.append("contacts")
            for cells, row in body:
                if len(cells) != 3 or not cells[0]:
                    skipped.append({"record": " | ".join(cells)[:120], "reason": "unexpected contact row"})
                    continue
                site = next((link["url"] for link in msd.web_links(row, URL)), None)
                sent_to = next((href[7:].strip() for _text, href in row.links() if href.lower().startswith("mailto:")), cells[2])
                if sent_to.casefold() != cells[2].casefold():
                    notes[cells[0]] = (f"The page shows {cells[0]}'s email as {cells[2]}, but its link goes to {sent_to}. "
                                       "Phone to be sure.")
                supplier(cells[0]).update(phone=cells[1] or None, email=cells[2] or None, website=site)
        elif columns == PRICE_COLUMNS:
            kind = next((k for k, wanted in TYPES.items() if plain(heading) == wanted), None)
            if kind is None or kind in seen:
                raise SourceChanged(f"a price table sits under an unknown heading: {heading!r}")
            seen.append(kind)
            for cells, _row in body:
                if len(cells) != 3 or not cells[0]:
                    skipped.append({"record": f"{kind}: {' | '.join(cells)}"[:120], "reason": "unexpected price row"})
                    continue
                prices: dict[str, float | None] = {}
                for field, cell in zip(("one_alarm", "extra_alarm_same_address"), cells[1:]):
                    try:
                        prices[field] = price(cell)
                    except ValueError as exc:
                        prices[field] = None
                        skipped.append({"record": f"{cells[0]}, {kind}, {field}", "reason": str(exc)})
                supplier(cells[0])["prices"][kind] = prices
    missing = {"contacts", *TYPES} - set(seen)
    if missing:
        raise SourceChanged(f"table not found: {', '.join(sorted(missing))}")
    rows = list(suppliers.values())
    if not any(p and p["one_alarm"] is not None for row in rows for p in row["prices"].values()):
        raise SourceChanged("no prices could be read")
    for row in rows:
        for kind, prices in row["prices"].items():
            if prices is None:
                skipped.append({"record": f"{row['supplier']}, {kind}", "reason": "not in the price table"})
    return rows, skipped, notes


def rules(page: msd.Page) -> list[dict]:
    """The page's own sections, without the tables that the prices command reads."""
    found, current = [], None
    for section in page.sections():
        if section["level"] == 2:
            current = section["heading"]
        if plain(current) not in RULES:
            continue
        # The income limits stay; the contact and price tables belong to the prices command.
        kept = [b for b in section["blocks"]
                if b[0] != "table" or [plain(c) for c in dom.rows(b[2])[0]] not in (PRICE_COLUMNS, CONTACT_COLUMNS)]
        if kept:
            heading = section["heading"] if section["heading"] == current else f"{current}: {section['heading']}"
            found.append({"section": heading, "text": msd.lines(kept)})
    if not found:
        raise SourceChanged("the page's rules were not found")
    return found


def answer(args) -> tuple[list[dict], dict]:
    page = msd.get(URL)
    extra: dict[str, Any] = {"latest_data": page.updated}
    if args.command == "rules":
        extra["notes"] = ["Work and Income decides each application. This is its published text, not advice."]
        return rules(page), extra
    rows, skipped, notes = read(page)
    extra.update(currency="NZD", period="per week", total=len(rows), skipped=skipped, notes=[MIXED])
    if args.supplier:
        want = f" {plain(args.supplier)} "
        found = [row for row in rows if want in f" {plain(row['supplier'])} "]
        if not found:
            raise InputError(f"No accredited supplier called {args.supplier!r}. Accredited suppliers: "
                             + ", ".join(row["supplier"] for row in rows))
        rows = found
    extra["notes"] += [notes[row["supplier"]] for row in rows if row["supplier"] in notes]
    if args.type:
        rows = [{**row, "prices": {args.type: row["prices"][args.type]}} for row in rows]
    return rows, extra


def money(value: float | None) -> str:
    return "not given" if value is None else f"${value:.2f}"


def show(args, results: list[dict], meta: dict) -> None:
    if args.command == "rules":
        for section in results:
            print(f"\n{section['section']}\n" + "\n".join("  " + line for line in section["text"]))
        return
    for row in results:
        print(f"\n{row['supplier']}: {row['phone'] or 'no phone listed'}, {row['email'] or 'no email listed'}, {row['website'] or ''}")
        for kind, prices in row["prices"].items():
            if prices is None:
                print(f"  {kind}: no price listed")
            else:
                print(f"  {kind}: {money(prices['one_alarm'])} a week, extra alarm at the same address "
                      f"{money(prices['extra_alarm_same_address'])} a week")


def build() -> Parser:
    parser = Parser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    prices = commands.add_parser("prices", help="weekly price and contacts for each supplier", allow_abbrev=False)
    prices.add_argument("--supplier", type=given, help='supplier name, e.g. "St John"')
    prices.add_argument("--type", choices=sorted(TYPES), help="only one kind of alarm")
    published = commands.add_parser("rules", help="what the page says about getting help with the cost", allow_abbrev=False)
    for command in (prices, published):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(build, answer, show, name="nz-medical-alarm-prices", source_url=URL, publisher=PUBLISHER,
               licence=msd.LICENCE, argv=argv)


if __name__ == "__main__":
    raise SystemExit(main())
