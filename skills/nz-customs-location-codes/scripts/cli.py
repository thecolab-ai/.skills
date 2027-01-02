#!/usr/bin/env python3
"""Look up Customs Location of Goods codes for ports, depots and other approved premises."""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import Counter
from datetime import datetime

import customs

URL = customs.SITE + "/business/trade-single-window-tsw/location-of-goods-codes"
FIELDS = {"Premises Name": "premises", "Physical Address": "address", "City": "city",
          "TF Code/Port Authority Code": "tf_or_port_authority_code", "CCA Code/Port Code": "cca_or_port_code",
          "Notification Type": "notification"}
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
OLD_DAYS = 180


def sheet_rows(blob: bytes) -> list[tuple[int, dict[str, str]]]:
    """The first sheet as (row number, {column letter: text})."""
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as book:
            if sum(item.file_size for item in book.infolist()) > 60_000_000:
                raise customs.Changed("the workbook is far larger than expected")
            sheets = ET.fromstring(book.read("xl/workbook.xml")).findall(f".//{MAIN}sheet")
            targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
            if len(sheets) != 1:
                raise customs.Changed(f"expected one sheet in the workbook, found {len(sheets)}")
            sheet = ET.fromstring(book.read("xl/" + targets[sheets[0].get(LINK)].removeprefix("/xl/")))
            shared = ["".join(t.text or "" for t in item.iter(MAIN + "t"))
                      for item in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        rows = []
        for row in sheet.iter(MAIN + "row"):
            cells = {}
            for cell in row.findall(MAIN + "c"):
                value = cell.findtext(MAIN + "v")
                if cell.get("t") == "s" and value is not None:
                    value = shared[int(value)]
                elif cell.get("t") == "inlineStr":
                    value = "".join(t.text or "" for t in cell.iter(MAIN + "t"))
                if value and customs.squash(value):
                    cells[re.match("[A-Z]+", cell.get("r"))[0]] = customs.squash(value)
            rows.append((int(row.get("r")), cells))
        return rows
    except (zipfile.BadZipFile, zlib.error, ET.ParseError, KeyError, IndexError, TypeError, AttributeError, EOFError) as exc:
        raise customs.Changed(f"the workbook could not be read ({type(exc).__name__})") from exc


def parse_workbook(blob: bytes) -> tuple[list[dict], str, list[str]]:
    """Every premises, the as-at date and a line for each row that had to be left out."""
    rows = sheet_rows(blob)
    heads = [(number, cells) for number, cells in rows if set(FIELDS) <= set(cells.values())]
    if len(heads) != 1:
        raise customs.Changed("the workbook's column headings are missing or repeated")
    start, head = heads[0]
    columns = {letter: FIELDS[name] for letter, name in head.items() if name in FIELDS}
    above = " ".join(text for number, cells in rows if number < start for text in cells.values())
    dates = re.findall(r"as at ([A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2} [A-Z][a-z]+ \d{4})", above, re.I)
    if len(dates) != 1:
        raise customs.Changed("the workbook no longer prints one as-at date")
    records, skipped = [], []
    for number, cells in rows:
        if number <= start or not cells:
            continue
        record = {name: cells.get(letter) for letter, name in columns.items()}
        if not record["premises"] or not (record["tf_or_port_authority_code"] or record["cca_or_port_code"]):
            skipped.append(f"row {number} ({record['premises'] or 'no name'})")
            continue
        records.append(record)
    if not records:
        raise customs.Changed("the workbook lists no premises")
    return records, as_date(dates[0]), skipped


def as_date(text: str) -> str:
    for pattern in ("%B %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            pass
    raise customs.Changed(f"unreadable as-at date {text!r}")


def load() -> tuple[list[dict], dict]:
    page = customs.page(URL, "Location of goods codes")
    books = [link for link in customs.links_of(page.main, URL) if re.search(r"\.xlsx?(\?|$)", link["url"], re.I)]
    if len({link["url"] for link in books}) != 1:
        raise customs.Changed(f"expected one workbook on the page, found {len(books)}")
    url = books[0]["url"]
    try:
        records, as_at, skipped = parse_workbook(customs.fetch(url))
    except customs.Changed as exc:
        exc.url = url
        raise
    notes = []
    printed = re.search(r"As at (\d{1,2} [A-Z][a-z]+ \d{4})", customs.text_of(page.main))
    if printed and as_date(printed[1]) != as_at:
        notes.append(f"The web page says as at {as_date(printed[1])}, the workbook says {as_at}.")
    age = (customs.nz_now().date() - datetime.fromisoformat(as_at).date()).days
    if age > OLD_DAYS:
        notes.append(f"This edition is {age} days old.")
    if skipped:
        notes.append(f"{len(skipped)} incomplete record(s) left out: {'; '.join(skipped[:10])}.")
    return records, {"source_url": url, "landing_page": URL, "latest_data": as_at, "published": len(records),
                     "skipped": len(skipped), "partial": bool(skipped), "notes": notes}


def one_of(value: str, published: list[str | None], label: str, start: bool = False) -> set[str]:
    """The published spellings a filter value stands for, or an error that lists them."""
    names = {name for name in published if name}
    wanted = customs.fold(value)
    found = {n for n in names if customs.fold(n) == wanted or (start and (customs.fold(n) + " ").startswith(wanted + " "))}
    if not found:
        raise customs.InputError(f"{label} {value!r} is not in the workbook. Published: " + ", ".join(sorted(
            {n.title() if n.isupper() else n for n in names})))
    return found


def find(args):
    if not (args.words or args.code or args.city or args.notification):
        raise customs.InputError("give words from the name or address, --code, --city or --notification")
    rows, facts = load()
    if args.city:
        names = one_of(args.city, [r["city"] for r in rows], "city")
        rows = [r for r in rows if r["city"] in names]
    if args.notification:
        names = one_of(args.notification, [r["notification"] for r in rows], "notification type", start=True)
        rows = [r for r in rows if r["notification"] in names]
    if args.code:
        code = args.code.strip().upper()
        rows = [r for r in rows if code in ((r["tf_or_port_authority_code"] or "").upper(), (r["cca_or_port_code"] or "").upper())]
        if len(rows) > 1:
            facts["notes"].append(f"{len(rows)} published premises share this code.")
    if args.words:
        query = " ".join(args.words)
        rows = [r for r in rows if customs.has_words(query, f"{r['premises']} {r['address'] or ''}")]
    if not rows:
        facts["notes"].append(f"Nothing in the list as at {facts['latest_data']} matches. That does not show a premises is unapproved.")
    return customs.capped(rows, args.limit, facts), facts


def cities(args):
    rows, facts = load()
    counts, names = Counter(), {}
    for row in rows:
        key = customs.fold(row["city"] or "not stated")
        counts[key] += 1
        names.setdefault(key, (row["city"] or "not stated").title())
    out = [{"city": names[key], "premises": counts[key]} for key in sorted(counts)]
    facts["total"] = len(out)
    return out, facts


def show(row: dict) -> str:
    if "premises" in row and "address" not in row:
        return f"{row['city']}: {row['premises']} premises"
    return (f"{row['premises']} ({row['city'] or 'city not stated'})\n  {row['address'] or 'address not stated'}\n"
            f"  TF/port authority code: {row['tf_or_port_authority_code'] or 'none'} | CCA/port code: "
            f"{row['cca_or_port_code'] or 'none'} | Notification: {row['notification'] or 'not stated'}")


def main(argv=None) -> int:
    parser = customs.Parser(prog="cli.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("find", help="find premises by name, address, code, city or notification type")
    ask.add_argument("words", nargs="*", type=customs.words, help="words in the premises name or address")
    ask.add_argument("--code", type=customs.words, help="exact TF, CCA, port authority or port code")
    ask.add_argument("--city", type=customs.words, help="a published city, in any case")
    ask.add_argument("--notification", type=customs.words, help="email, messaging or 'not set up'")
    ask.add_argument("--limit", type=customs.positive, default=50)
    ask.set_defaults(handler=find)
    every = sub.add_parser("cities", help="published cities and how many premises each has")
    every.set_defaults(handler=cities)
    for command in (ask, every):
        command.add_argument("--json", action="store_true")
    return customs.run(argv, parser, URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
