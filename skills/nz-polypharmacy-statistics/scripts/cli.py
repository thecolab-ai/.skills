#!/usr/bin/env python3
"""Read how many older New Zealanders are dispensed five or more long-term medicines, from the national atlas page."""
from datetime import datetime
import re
import sys

import reader as r

HOST = "www.hqsc.govt.nz"
URL = "https://" + HOST + "/our-data/atlas-of-healthcare-variation/polypharmacy-in-people-aged-65-and-over/full-atlas/"
OWNER = "Te Tāhū Hauora Health Quality & Safety Commission"
LICENCE = "HQSC copyright: may be reproduced accurately with attribution, not sold or used to promote anything. Provided without warranty of accuracy"
AGES = {"65+": ["all", "total", "65 and over", "65 years and over", "over 65"], "65-74": ["65 to 74", "65-74 years"],
        "75-84": ["75 to 84", "75-84 years"], "85+": ["85 and over", "85 years and over", "over 85", "age 85+"]}
GROUPS = {"All": ["total", "everyone"], "Māori": [], "Pacific peoples": ["pacific", "pasifika"], "Asian": [], "European/Other": ["european", "other", "pakeha", "european other"]}
BANDS = {"5+": ["5 or more", "five or more"], "5-7": ["5 to 7"], "8-10": ["8 to 10"], "11+": ["11 or more"]}
TABLES = [("age and ethnic group", r"table \d+ people dispensed five or more long term medicines by age group and ethnic group (20\d\d)"),
          ("age", r"table \d+ people aged 65 years and over receiving five or more long term medicines by age .*(20\d\d)"),
          ("ethnic group", r"table \d+ people aged 65 years and over receiving five or more long term medicines by ethnic group (20\d\d)")]
SIZES = {"age and ethnic group": 12, "age": 16, "ethnic group": 16}
NOTE = ("Share of people aged 65 and over enrolled with a primary health organisation who were dispensed the same medicines in two quarters in a row "
        "during the calendar year. Subsidised medicines from community pharmacies only. Being dispensed a medicine does not show that it was taken, and "
        "these figures cannot show whether it was right for the person. The method changed in the December 2026 edition: do not compare with earlier editions.")


def key(text, options, what):
    try:
        return r.choose(text, options, what)
    except r.Invalid as exc:
        raise ValueError(str(exc)) from None


def percent(cell):
    value = r.number(cell)
    if not 0 <= value <= 100:
        raise ValueError(f"not a percentage: {cell!r}")
    return float(value)


def measure(head):
    """What a column holds: ("%" or "count", its label without the unit)."""
    match = re.fullmatch(r"(.+?) ?\((%|count)\)", head)
    if not match:
        raise ValueError(f"unknown column {head!r}")
    return match[2], match[1]


def medicine_band(text):
    words = r.plain(text)
    if words.startswith("total dispensed five or more") or words.startswith("five or more long term"):
        return "5+"
    match = re.match(r"(5 7|8 10|11 or more) long term medicines", words)
    if not match:
        raise ValueError(f"unknown number of medicines {text!r}")
    return {"5 7": "5-7", "8 10": "8-10", "11 or more": "11+"}[match[1]]


def read_table(kind, year, table):
    """(rows, problems). Each problem names the age, group and band it is about, where known."""
    lines = r.grid(table)
    if len(lines) < 2:
        raise ValueError("the table is empty")
    out, bad, columns = {}, [], []
    for head in lines[0][1:]:
        try:
            unit, label = measure(head)
            columns.append((unit, {"age_group": key(label, AGES, "age group")} if kind != "ethnic group" else {"medicines": medicine_band(label)}))
        except ValueError as exc:
            columns.append(None)
            bad.append(({}, f"{kind} table: {exc}"))
    for line in lines[1:]:
        try:
            if len(line) != len(lines[0]):
                raise ValueError(f"row {line} has {len(line)} cells under {len(lines[0])} headings")
            side = {"medicines": medicine_band(line[0])} if kind == "age" else {"ethnic_group": key(line[0], GROUPS, "ethnic group")}
        except ValueError as exc:
            bad.append(({}, f"{kind} table: {exc}"))
            continue
        for column, cell in zip(columns, line[1:]):
            if column is None:
                continue
            unit, top = column
            where = {"year": year, "age_group": "65+", "ethnic_group": "All", "medicines": "5+", **side, **top}
            row = out.setdefault((where["age_group"], where["ethnic_group"], where["medicines"]), {**where, "percent": None, "table": kind})
            name = f"{where['ethnic_group']} aged {where['age_group']}, {where['medicines']} medicines"
            try:
                if unit == "%":
                    row["percent"] = percent(cell)
                else:
                    row["people"] = None
                    if not re.fullmatch(r"\d{1,3}(,\d{3})+|\d{1,3}", cell):
                        raise ValueError("not a clear whole number")
                    row["people"] = r.number(cell)
            except ValueError as exc:
                if unit == "count":
                    row["people_as_printed"] = cell
                bad.append((where, f"{name}: the {'percentage' if unit == '%' else 'number of people'} is printed as {cell!r} ({exc})"))
    good = [x for x in out.values() if x["percent"] is not None or x.get("people") is not None]
    if len(out) != SIZES[kind]:
        bad.append(({}, f"{kind} table: {len(out)} figures where {SIZES[kind]} were expected"))
    return good, bad


def edition(tree, meta):
    """The page's own dates."""
    for name in ("published", "modified"):
        node = tree.first(cls="page-utilities__last-updated--" + name)
        found = re.search(r"\d{1,2} \w{3} 20\d\d", node.text()) if node else None
        if found:
            meta["published" if name == "published" else "page_updated"] = datetime.strptime(found[0], "%d %b %Y").date().isoformat()
    released = re.search(r"Data for (20\d\d\W20\d\d); released (\w+ 20\d\d)", tree.text())
    if released:
        meta["edition"] = f"Data for {released[1]}, released {released[2]}"


def tables(tree):
    """Each table with the caption paragraph just above it."""
    caption, out = "", []
    for node in tree.all("p", "table"):
        if node.tag == "p" and node.text():
            caption = node.text()
        elif node.tag == "table":
            out.append((r.plain(caption), node))
            caption = ""
    return out


def rates(tree, args, meta):
    wanted = {name: r.choose(value, options, what) for name, value, options, what in (
        ("age_group", args.age, AGES, "age group"), ("ethnic_group", args.ethnicity, GROUPS, "ethnic group"),
        ("medicines", args.medicines, BANDS, "number of medicines")) if value}
    rows, bad, years, found = [], [], set(), tables(tree)
    for kind, pattern in TABLES:
        match = [(m, t) for caption, t in found if (m := re.fullmatch(pattern, caption))]
        try:
            if len(match) != 1:
                raise ValueError(f"found {len(match)} times")
            year = int(match[0][0][1])
            got, trouble = read_table(kind, year, match[0][1])
        except ValueError as exc:
            bad.append(({}, f"{kind} table: {exc}"))
            continue
        years.add(year)
        rows += got
        bad += trouble
    if not rows:
        raise ValueError("None of the national tables could be read. " + "; ".join(t for _, t in bad))
    meta["latest_data"] = f"{max(years)}-12-31"
    picked = [x for x in rows if all(x[k] == v for k, v in wanted.items())]
    skipped = [text for where, text in bad if all(where.get(k, v) == v for k, v in wanted.items())]
    note = NOTE
    if not picked and not skipped:
        note += (" The tables have no figure for that combination. They publish 5+ by age and ethnic group together, and the 5-7, 8-10 and 11+ bands by age "
                 "or by ethnic group, not both. Check findings for examples in the text.")
    if any("people_as_printed" in x for x in picked):
        note += " One or more numbers of people are misprinted in the source. Their percentages are given, and the number is left null."
    return picked, skipped, note, max(years)


def findings(tree, args, meta):
    """The page's own sentences under "What the data shows", by heading."""
    start, section, rows = False, None, []
    for node in tree.all("h2", "h3", "p", "li"):
        text = node.text()
        if node.tag == "h2":
            start = r.plain(text) == "what the data shows"
        elif start and node.tag == "h3":
            section = text
        elif start and section and text and not re.match(r"(Table|Figure) \d+:|For age-specific rates", text):
            rows.append({"topic": section, "finding": text})
    if not rows:
        raise ValueError("The findings section was not found.")
    words = r.plain(args.about).split() if args.about else []
    if args.about and not words:
        raise r.Invalid("--about needs a word to look for.")
    picked = [x for x in rows if all(w in r.plain(x["topic"] + " " + x["finding"]) for w in words)]
    # A bullet may rely on the year in its section introduction.
    topics = {x["topic"] for x in picked}
    years = {int(y) for y in re.findall(r"(?i)\bin (20\d\d)\b", " ".join(x["finding"] for x in rows if x["topic"] in topics))}
    newest = max(years) if years else None
    if newest:
        meta["latest_data"] = f"{newest}-12-31"
    note = ("Quoted from the page. Read the year, age group and measure inside each sentence: some use 2024 data, and medicines are counted in different "
            "ways. Being dispensed a medicine does not show that it was taken or whether it was right for the person. The method changed in the December "
            "2026 edition: do not compare with earlier editions." + ("" if picked else " No finding on the page uses all those words."))
    return picked, [], note, newest


def answer(args, meta):
    tree = r.html_tree(r.fetch_page(URL, HOST))
    edition(tree, meta)
    rows, skipped, note, newest = (rates if args.command == "rates" else findings)(tree, args, meta)
    if newest and r.nztime.now().year - newest > 3:
        meta["stale"] = f"The newest figures are for {newest}."
        note += " STALE: " + meta["stale"]
    return r.finish(meta, rows, skipped, note)


def parser():
    top = r.Parser(description=__doc__)
    commands = top.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("rates", help="national percentages", description="national percentages by age, ethnic group and number of medicines")
    sub.add_argument("--age", help="65+, 65-74, 75-84 or 85+")
    sub.add_argument("--ethnicity", help="All, Māori, Pacific peoples, Asian or European/Other")
    sub.add_argument("--medicines", help="5+, 5-7, 8-10 or 11+ long-term medicines")
    sub.add_argument("--json", action="store_true", help="machine-readable output")
    sub = commands.add_parser("findings", help="the page's own findings, with triple whammy, antipsychotics, sleeping pills and aged care",
                              description="the page's own findings")
    sub.add_argument("--about", help="words to look for, such as 'triple whammy', benzodiazepine or 'aged residential care'")
    sub.add_argument("--json", action="store_true", help="machine-readable output")
    return top


def line(row):
    if "finding" in row:
        return f"[{row['topic']}] {row['finding']}"
    share = "no figure" if row["percent"] is None else f"{row['percent']}%"
    people = f" ({row['people']:,} people)" if row.get("people") is not None else ""
    if "people_as_printed" in row:
        people = f" (number of people misprinted as {row['people_as_printed']!r})"
    return f"{row['year']} aged {row['age_group']}, {row['ethnic_group']}, {row['medicines']} long-term medicines: {share}{people}"


def run(argv):
    return r.run(argv, parser, answer, url=URL, publisher=OWNER, licence=LICENCE)


def main(argv):
    return r.show(run(argv), line, "--json" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
