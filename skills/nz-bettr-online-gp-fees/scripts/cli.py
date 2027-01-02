#!/usr/bin/env python3
"""Read the prices and opening hours that Bettr Online Doctors publishes."""
import re
from datetime import datetime

from source import Changed, Parser, fetch, note_skipped, nzfetch, nztime, plain, run

import empty_page  # lib/, put on the path by source.py

HOSTS = ("www.bettr.co.nz",)
PRICES = "https://www.bettr.co.nz/pricing/"
CHILDREN = "https://www.bettr.co.nz/pricing/free-for-under-14s/"
HOURS = "https://www.bettr.co.nz/online-doctors/opening-hours/"
SITEMAP = "https://www.bettr.co.nz/sitemap.xml"
PUBLISHER = "Bettr Online Doctors (Tāmaki Health)"
CELL = re.compile(r"(free|\$(\d+(?:\.\d{2})?))(?: \((no )?csc\))?", re.I)
CARDS = {"with csc": "with CSC", "without csc": "without CSC", "no csc": "without CSC"}
OPEN = re.compile(r"\d+ hours (?:a|per) day|\d+ days (?:a|per) (?:week|year)|nationwide\b", re.I)
KEEP = ("network (which includes", "payment is required", "face time", "same price")  # rules worth repeating


def today():
    return nztime.now().date()


def load(url):
    markup = fetch(url, HOSTS)
    empty_page.loaded(markup)
    return empty_page.read(markup)


def table(page):
    """({(patient, card, age): printed price}, skipped cells)."""
    found = []
    for node in page.find("table"):
        lines = [[page.lines(c) for c in row.children if getattr(c, "tag", "") in ("td", "th")]
                 for row in node.walk() if row.tag == "tr"]
        if page.displayed(node) and lines and lines[0] and plain(" ".join(lines[0][0])) == "patient type":
            found.append(lines)
    if len(found) != 1:
        raise Changed(f"expected one price table, found {len(found)}")
    head, *body = found[0]
    ages = [" ".join(c) for c in head[1:]]
    if not ages or not all(ages):
        raise Changed("the price table has no age headings")
    held, skipped = {}, []
    for row in body:
        label = " ".join(row[0]) if row else ""
        name = re.fullmatch(r"(.+?)(?: \((.+)\))?", label)
        card = CARDS.get(plain(name[2])) if name and name[2] else None
        if not name or len(row) != len(head) or (name[2] and not card):
            skipped.append(f"row {' | '.join(' '.join(c) for c in row)[:160] or 'blank'}")
            continue
        for age, cell in zip(ages, row[1:]):
            prices = [CELL.fullmatch(line) for line in cell]
            if not prices or None in prices:
                skipped.append(f"{label}, {age}: {' '.join(cell) or 'no price'}")
                continue
            for line, one in zip(cell, prices):
                printed = one[1]
                holder = card or (("without CSC" if one[3] else "with CSC") if "(" in line else None)
                held[name[1], holder, age] = printed
    if not held:
        raise Changed("no readable price" + (f" ({skipped[0]})" if skipped else ""))
    return held, skipped


def amount(printed):
    return 0.0 if printed.casefold() == "free" else float(printed.lstrip("$"))


def surcharges(page):
    return [line for line in page.lines() if "surcharge" in plain(line) and "$" in line]


def edited():
    """{address: New Zealand date of the last change}, from the sitemap."""
    pairs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>\s*<lastmod>\s*([^<\s]+)\s*</lastmod>", fetch(SITEMAP, HOSTS))
    days = {}
    for url, stamp in pairs:
        try:  # Python 3.10 cannot read "Z". One odd stamp costs only its own page the date.
            when = datetime.fromisoformat(re.sub(r"Z$", "+00:00", stamp))
        except ValueError:
            continue
        if when.tzinfo:
            when = when.astimezone(nztime.NZ)
        days[url] = when.date().isoformat()
    return days


def dated(meta, url):
    """Add the page's change date. A sitemap that cannot be read leaves the date unknown and does not stop the answer."""
    try:
        days = edited()
    except (nzfetch.FetchError, ValueError) as exc:
        days = {}
        meta["notes"].append(f"The date of the page is unknown because the sitemap could not be read ({exc}).")
    else:
        if url not in days:
            meta["notes"].append("The date of the page is unknown. The sitemap has no readable date for it.")
    meta["latest_data"] = days.get(url)
    if days.get(url):
        meta["notes"].append("latest_data is the day the page was last changed.")
    return days


def compare(good, extra, notes, days):
    """Bettr repeats its prices on a page about children. Say where that page disagrees."""
    page = load(CHILDREN)
    other, _ = table(page)
    alone = []
    for r in good:
        # A price printed for every card is compared with the price for each card.
        there = [printed for (patient, card, age), printed in other.items()
                 if (patient, age) == (r["patient"], r["age"]) and (card == r["card"] or None in (card, r["card"]))]
        differs = [printed for printed in there if amount(printed) != r["amount_nzd"]]
        if differs:
            r["other_page_price"] = " or ".join(dict.fromkeys(differs))
        elif not there:
            alone.append(", ".join(filter(None, (r["patient"], r["card"], r["age"]))))
    if alone:
        notes.append(f"Not compared, because {CHILDREN} has no readable price for: {'; '.join(alone)}")
    if any("other_page_price" in r for r in good):
        notes.append(f"CONFLICT: Bettr's page {CHILDREN} (changed {days.get(CHILDREN, 'on an unknown date')}) shows other "
                     "prices, given in other_page_price. Its main price page is used here. Check the price when booking.")
    lines = surcharges(page)
    if extra and lines and [plain(t) for t in lines] != [plain(r["text"]) for r in extra]:
        notes.append("That page words the surcharge differently: " + " ".join(lines))


def prices(args):
    page = load(PRICES)
    held, skipped = table(page)
    good = [{"kind": "price", "patient": patient, "card": card, "age": age, "printed": printed, "amount_nzd": amount(printed)}
            for (patient, card, age), printed in held.items()]
    extra = [{"kind": "surcharge", "text": line, "amount_nzd": float(re.search(r"\$(\d+(?:\.\d{2})?)", line)[1])}
             for line in surcharges(page) if re.search(r"\$\d", line)]
    if not extra:
        skipped.append("surcharge: the page no longer states one in words this skill can read")
    if args.patient:
        good = [r for r in good if plain(r["patient"]).startswith(args.patient)]
        if not good:
            raise Changed(f"the price table has no readable row for {args.patient} patients")
    meta = {"source_url": PRICES, "currency": "NZD", "timezone": "Pacific/Auckland",
            "page_text": list(dict.fromkeys(
                line for line in page.lines() if any(k in plain(line) for k in KEEP) and not line.endswith("?"))),
            "notes": ["Bettr gives no start date for its prices."]}
    days = dated(meta, PRICES)
    note_skipped(meta, skipped)
    try:
        compare(good, extra, meta["notes"], days)
    except (nzfetch.FetchError, ValueError) as exc:
        if getattr(exc, "status", None) not in (404, 410):  # a page that was taken down cannot disagree
            meta["partial"] = True
            meta["notes"].append(f"Bettr's second price page could not be compared ({exc}): {CHILDREN}")
    return good + extra, meta


def hours(_args):
    page = load(HOURS)
    lines = page.lines()
    start = next((i for i, line in enumerate(lines) if "were open" in plain(line)), None)
    after = lines[start + 1:] if start is not None else []
    # The whole list is given, so that an exception such as a closed day is not lost.
    told = next((items for items in (page.lines(node) for node in page.find("ul") if page.displayed(node))
                 if items and items == after[:len(items)]), [])
    if not told or not OPEN.match(told[0]):
        raise Changed("the page no longer lists opening hours the way it did")
    meta = {"source_url": HOURS, "partial": False, "notes": [
        "These are the hours of the service. They do not show if an appointment is free now."]}
    dated(meta, HOURS)
    return [{"kind": "opening hours", "text": line} for line in told], meta


def answer(args):
    return prices(args) if args.command == "prices" else hours(args)


def show(args, found, meta):
    for r in found:
        if r["kind"] != "price":
            print(r["text"])
            continue
        other = f"  [other Bettr page: {r['other_page_price']}]" if "other_page_price" in r else ""
        print(f"{r['patient']}{', ' + r['card'] if r['card'] else ''}, {r['age']}: {r['printed']}{other}")
    for line in meta.get("page_text", []):
        print("  " + line)


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("prices", help="appointment prices and the surcharge")
    one.add_argument("--patient", choices=("enrolled", "casual", "visitors"), help="only this kind of patient")
    two = sub.add_parser("hours", help="opening hours of the service")
    for command in (one, two):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, PRICES, PUBLISHER, None)


if __name__ == "__main__":
    raise SystemExit(main())
