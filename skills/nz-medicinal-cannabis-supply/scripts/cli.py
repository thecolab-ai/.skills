#!/usr/bin/env python3
"""Read monthly packs of unapproved medicinal cannabis products supplied in New Zealand."""
import calendar
from datetime import date
import re
import sys

import reader as r

HOST = "www.health.govt.nz"
URL = ("https://" + HOST + "/regulation-legislation/medicinal-cannabis/information-for-industry/"
       "data-on-the-supply-of-unapproved-medicinal-cannabis-products")
OWNER = "Ministry of Health"
LICENCE = "CC BY 4.0 unless otherwise specified"
PRODUCTS = {"cbd": ["cannabidiol", "cbd only"], "thc": ["tetrahydrocannabinol", "thc only"], "both": ["combined", "cbd and thc", "thc and cbd", "cbd/thc", "thc/cbd"]}
LABELS = {"cbd": "CBD as the only primary active ingredient", "thc": "THC as the only primary active ingredient", "both": "both THC and CBD as active ingredients"}
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NOTE = ("Packs that suppliers reported under section 29 of the Medicines Act 1981 (unapproved medicines). The Ministry says packs cannot be "
        "turned into numbers of prescriptions, patients or doses, that earlier months may change, and that approved products (such as Sativex and "
        "Epidyolex) and section 25 named-patient imports are left out. A null is a dash or blank in the source, not a zero.")


def product(caption):
    """CBD, THC or both. The page misspells THC ("tetrahydrocannabidiol") in some years."""
    text = r.plain(caption)
    if not text.startswith("number of packs of products reported as containing"):
        return None
    cbd, thc = re.search(r"\bcannabidiol\b", text), "tetrahydrocannabi" in text
    if "both" in text:
        return "both" if cbd and thc else None
    return "cbd" if cbd and not thc else "thc" if thc and not cbd else None


def parse(page):
    tree = r.html_tree(page)
    rows, bad, seen = [], [], set()
    for section in tree.all("details"):
        title = section.first("summary")
        years = set(re.findall(r"\b20\d\d\b", title.text())) if title else set()
        if len(years) != 1:
            if any(product(c.text()) for c in section.all("caption")):  # pack tables with no year must not vanish unseen
                bad.append((None, None, None, f"section {title.text() if title else 'without a title'!r}"))
            continue
        year = int(years.pop())
        for table in section.all("table"):
            caption, lines = table.first("caption"), r.grid(table)
            kind = product(caption.text() if caption else "")
            name = f"{year} table {caption.text() if caption else 'without a caption'!r}"
            head = [r.plain(c)[:3] for c in lines[0][1:]] if lines else []
            body = [x for x in lines[1:] if r.plain(x[0]).startswith("no. of packs")]
            if not kind or (year, kind) in seen or len(body) != 1 or len(body[0]) != len(lines[0]) \
                    or len(set(head)) != len(head) or not set(head) <= set(MONTHS) or not head:
                bad.append((year, kind, None, name))
                continue
            seen.add((year, kind))
            for label, cell in zip(head, body[0][1:]):
                month = MONTHS.index(label) + 1
                packs = None
                if cell and not re.fullmatch("[-\u2010-\u2015]+", cell):
                    try:
                        packs = r.number(cell)
                        if isinstance(packs, float):
                            raise ValueError("not a count")
                    except ValueError:
                        bad.append((year, kind, month, f"{year}-{month:02d} {kind} {cell!r}"))
                        continue
                rows.append({"month": f"{year}-{month:02d}", "product": kind, "contains": LABELS[kind], "packs": packs,
                             "source_cell": "figure" if packs is not None else "dash" if cell else "blank"})
        bad += [(year, kind, None, f"{year} {kind} table is missing") for kind in PRODUCTS
                if (year, kind) not in seen and not any(b[0] == year and b[1] in (kind, None) for b in bad)]
    if not any(x["packs"] is not None for x in rows):
        raise ValueError("No monthly pack tables could be read.")
    rows.sort(key=lambda x: (x["month"], list(PRODUCTS).index(x["product"])))
    changed = tree.first(cls="block--moh-last-changed-date")
    stamp = changed.first("time") if changed else None
    try:
        updated = r.long_date(stamp.text()).isoformat() if stamp else None
    except ValueError:  # a detail only: the figures do not depend on it
        updated = None
    return rows, bad, updated


def month_arg(value, name):
    if value is None:
        return None
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", value):
        raise r.Invalid(f"{name} must look like 2026-09.")
    return value


def answer(args, meta):
    kind = r.choose(args.product, PRODUCTS, "product") if args.product else None
    start, end = (month_arg(getattr(args, k, None), "--" + k) for k in ("start", "end"))
    if start and end and start > end:
        raise r.Invalid("--start is after --end.")
    rows, bad, changed = parse(r.fetch_page(URL, HOST))
    if changed:
        meta["page_updated"] = changed
    first, newest = rows[0]["month"], max(x["month"] for x in rows if x["packs"] is not None)
    year, month = map(int, newest.split("-"))
    ended = date(year, month, calendar.monthrange(year, month)[1])
    meta["latest_data"] = ended.isoformat()
    if args.command == "latest":
        start = end = newest
    if (start and start > rows[-1]["month"]) or (end and end < first):
        raise r.Invalid(f"No data for those months. Published: {first} to {newest}.")
    start, end = start or first, end or max(newest, start or first)
    picked = [x for x in rows if start <= x["month"] <= end and kind in (None, x["product"])]
    lost = [text for y, _, _, text in bad if y is None]
    bad = [b for b in bad if b[0] is not None]
    skipped = lost + [text for y, k, m, text in bad if (k is None or kind in (None, k)) and
               (start <= f"{y}-{m:02d}" <= end if m else start[:4] <= str(y) <= end[:4])]
    if args.command == "latest":  # an unreadable newer month must not pass for the newest one
        skipped += [text for y, k, m, text in bad if (f"{y}-{m:02d}" > newest if m else y > year)
                    and (k is None or kind in (None, k))]
    note, old = NOTE, (r.nztime.now().date() - ended).days
    if old > 230:
        meta["stale"] = f"The newest month ended {old} days ago."
        note += " STALE: " + meta["stale"]
    return r.finish(meta, picked, skipped, note, listed=len(rows))


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    for name, text in (("latest", "newest published month"), ("months", "monthly figures since 2017, up to the newest month unless --end is given")):
        sub = commands.add_parser(name, help=text, description=text)
        sub.add_argument("--product", help="cbd, thc or both (default: all three)")
        if name == "months":
            sub.add_argument("--start", help="first month, such as 2025-01")
            sub.add_argument("--end", help="last month, such as 2026-09")
        sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    packs = f"{row['packs']:,} packs" if row["packs"] is not None else f"no figure ({row['source_cell']} in the source)"
    return f"{row['month']} {row['product'].upper()}: {packs}, {row['contains']}"


def run(argv):
    return r.run(argv, parser, answer, url=URL, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
