#!/usr/bin/env python3
"""Read Genesis Energy's published bottled gas prices and gas service fees."""
import html
import json
import re
from datetime import datetime

from source import Changed, Invalid, Parser, fetch, note_skipped, nztime, plain, run

HOSTS = ("www.genesisenergy.co.nz",)
PRICES = "https://www.genesisenergy.co.nz/for-home/products/bottled-gas/plans-pricing"
FEES = "https://www.genesisenergy.co.nz/terms/special-fees"
PUBLISHER = "Genesis Energy Limited"
DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
MONEY = re.compile(r"\$(\d{1,3}(?:,\d{3})*|\d+)(\.\d{2})?")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)%(?: of [\w ]+)?")
LIST = "Pricing list - Gas and LPG"


def today():
    return nztime.now().date()


def words(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", re.sub(r"</?b>", "", str(markup)))).split())


def content(markup):
    """The page's own content parts, in order, from the data it is drawn from."""
    found = DATA.findall(markup)
    if len(found) != 1:
        raise Changed("the page data is missing")
    try:
        parts = json.loads(found[0])["props"]["pageProps"]["page"]["zones"]["Content"]
        return [p["item"] for p in parts if (p.get("item") or {}).get("fields")]
    except (KeyError, TypeError, AttributeError) as exc:
        raise Changed("the page data has a new layout") from exc


def blocks(item):
    held = item["fields"].get("blockEditor")
    return json.loads(held)["blocks"] if held else []


def tables(items, wanted):
    """[(item, rows of words)] for each table that `wanted(item, rows)` accepts."""
    found = []
    for item in items:
        for block in blocks(item):
            if block["type"] == "table":
                lines = [[words(c) for c in row] for row in block["data"]["content"]]
                if lines and wanted(item, lines):
                    found.append((item, lines))
    return found


def edited(item):
    """The day this part of the page was last changed on the website."""
    # Only the day is used. Python 3.10 cannot read the time, which has one to three decimals.
    return datetime.strptime(item["properties"]["modified"][:10], "%Y-%m-%d").date().isoformat()


def money(text):
    parts = MONEY.fullmatch(text)
    return float((parts[1] + (parts[2] or "")).replace(",", "")) if parts else None


def paragraphs(items):
    """Each printed line of the page's text parts."""
    return [line for item in items for block in blocks(item) if block["type"] == "paragraph"
            for line in map(words, re.split(r"<br\s*/?>", block["data"]["text"])) if line]


def prices(markup):
    items = content(markup)
    found = tables(items, lambda _, rows: any("bottle refill" in plain(c) for c in rows[0]))
    if len(found) != 1:
        raise Changed(f"expected one bottle price table, found {len(found)}")
    item, (head, *lines) = found[0]
    text = paragraphs(items)
    notes = {"**": [t.lstrip("* ") for t in text if t.startswith("**")],
             "*": [t.lstrip("* ") for t in text if re.match(r"\*[^*]", t)]}
    good, skipped = [], []
    for line in lines:
        for name, cell in zip(head[1:], line[1:]):
            unit = re.search(r"\(\$/(\w+)\)", name)
            title = re.sub(r"\(\$/\w+\)|\*", "", name).strip()
            label = f"{title} ({line[0]})" if plain(line[0]) != "price" else title
            if money(cell) is None or not unit or len(line) != len(head):
                skipped.append(f"{label}: {cell or 'no price'}")
                continue
            good.append({"kind": "price", "item": label, "amount_nzd": money(cell), "per": unit[1], "gst": "included",
                         "conditions": notes["*"] if "*" in name else [], "page_part_changed": edited(item)})
    if not any("refill" in plain(r["item"]) for r in good):
        raise Changed("no readable refill price" + (f" ({skipped[0]})" if skipped else ""))
    if not any("rental" in plain(c) for c in head):
        skipped.append("bottle rental: no longer in the price table")
    if not any("inclusive of gst" in plain(t) for t in text):
        skipped.append("GST: the page no longer says that prices include GST")
        for r in good:
            r["gst"] = "not stated"
    for part in items:
        for card in part["fields"].get("snippet") or []:
            if not isinstance(card, dict) or not card.get("fields") or not card.get("properties"):
                continue
            for line in re.split(r"(?<=[.!?*])\s+", words(card["fields"].get("description") or "")):
                offer = MONEY.search(line)
                if offer and "credit" in line:
                    good.append({"kind": "conditional credit", "item": line.rstrip("*"), "amount_nzd": money(offer[0]),
                                 "per": None, "gst": None, "conditions": notes["**"] if "**" in line else [],
                                 "page_part_changed": edited(card)})
    meta = {"source_url": PRICES, "latest_data": edited(item), "page_text": text, "notes": [
        "Genesis gives no start date for these prices. latest_data is the day the price table was last changed on its website."]}
    return good, skipped, meta


def fees(markup):
    items = content(markup)

    def ours(item, _):
        return any(b["type"] == "header" and plain(words(b["data"]["text"])) == plain(LIST) for b in blocks(item))

    found = tables(items, ours)
    if len(found) != 1:
        raise Changed(f"expected one gas and LPG fee table, found {len(found)}")
    item, lines = found[0]
    text = paragraphs(items)
    starred = [t.lstrip("* ") for t in text if t.startswith("**")]
    good, skipped, section = [], [], None
    for line in lines:
        if len(line) != 2:
            skipped.append(" | ".join(line)[:160] + ": not two cells")
            continue
        name, charge = line
        if not charge or plain(charge) == "amount":
            section = name or section
            continue
        percent = PERCENT.fullmatch(charge)
        good.append({"kind": "fee", "section": section, "item": name.rstrip("*"), "charge_printed": charge,
                     "amount_nzd": money(charge), "percent": float(percent[1]) if percent else None,
                     "conditions": starred if name.endswith("**") else [], "page_part_changed": edited(item)})
        if "$" in charge and money(charge) is None:
            good.pop()
            skipped.append(f"{name}: {charge}")
    if not any(r["amount_nzd"] is not None for r in good):
        raise Changed("no readable fee in the gas and LPG table")
    other = [words(e["content"]) for b in blocks(item) if b["type"] == "list" for e in b["data"]["items"]]
    meta = {"source_url": FEES, "page_text": other, "notes": []}
    start = next((m[1] for t in other if (m := re.search(r"effective (\d{1,2} \w+ \d{4})", t))), None)
    try:
        meta["latest_data"] = datetime.strptime(start or "", "%d %B %Y").date().isoformat()
        meta["notes"].append(f"Genesis says these fees are effective {start}. It last changed the fee table on its website "
                             f"on {edited(item)}.")
    except ValueError:
        meta["latest_data"] = edited(item)
        meta["notes"].append("The page gives no start date. latest_data is the day the fee table was last changed.")
    if not any("gst" in plain(t) and "inclu" in plain(t) for t in text + other):
        skipped.append("GST: the page no longer says that fees include GST")
    return good, skipped, meta


def reading(reader, markup):
    try:
        return reader(markup)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise Changed(f"the page data has a new layout ({exc!r})") from exc


def answer(args):
    if args.command == "prices":
        good, skipped, meta = reading(prices, fetch(PRICES, HOSTS))
    else:
        if args.match is not None and not plain(args.match):
            raise Invalid("--match needs a word")
        good, skipped, meta = reading(fees, fetch(FEES, HOSTS))
        if args.match:
            held = good
            good = [r for r in held if plain(args.match) in plain(f"{r['section']} {r['item']}")]
            if not good:
                unread = [t for t in skipped if plain(args.match) in plain(t)]
                meta["notes"].append("A fee with those words is on the page but could not be read as an amount: "
                                     + "; ".join(unread) if unread else
                                     "No fee matches those words. Run fees without --match to see every fee.")
    if meta["latest_data"] > today().isoformat():
        meta["notes"].append(f"These take effect in the future, on {meta['latest_data']}.")
    note_skipped(meta, skipped)
    meta.update(currency="NZD", total=len(good))
    return good, meta


def show(args, found, meta):
    section = None
    for r in found:
        if r["kind"] == "fee":
            if r["section"] != section:
                section = r["section"]
                print(section)
            print(f"  {r['item']}: {r['charge_printed']}")
        elif r["kind"] == "price":
            print(f"{r['item']}: ${r['amount_nzd']:.2f} per {r['per']}, GST {r['gst']}")
        else:
            print(f"Conditional credit: {r['item']}")
        for line in r["conditions"]:
            print(f"    Condition: {line}")
    if not found:
        print("No fees matched.")


def build():
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("prices", help="45kg refill price, bottle rental and any credit offer")
    two = sub.add_parser("fees", help="gas and LPG service fees, such as urgent delivery")
    two.add_argument("--match", help="words in a fee or section name, such as delivery")
    for command in (one, two):
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    return parser


def main(argv=None):
    return run(argv, build(), answer, show, PRICES, PUBLISHER, None)


if __name__ == "__main__":
    raise SystemExit(main())
