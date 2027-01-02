#!/usr/bin/env python3
"""Quarterly travel and accommodation expenses of New Zealand MPs, as published by Parliament."""
from __future__ import annotations

import calendar
import math
from datetime import date
import re
import sys

from source import Invalid, Parser, Source, add_json, clean, day, emit, has, plain, within, words
from workbook import Workbook

HOST = "www.parliament.nz"
URL = "https://www.parliament.nz/en/mps-and-electorates/mps-expenses/"
SOURCE = Source(URL, "New Zealand Parliament (Parliamentary Service and Office of the Clerk)", {HOST},
                "CC BY 4.0, https://www.parliament.nz/Copyright")
PAGE = re.compile(r"/en/mps-and-electorates/mps-expenses/members?-?s?-expense-disclosure-[a-z0-9-]+/")
PERIOD = re.compile(r"(?:from )?1 (\w+)(?: (\d{4}))? to (\d{1,2}) (\w+) (\d{4})")
MIN_MEMBERS = 100  # Parliament has at least 120 seats, so a shorter list was cut off
FIELDS = {
    "accommodation_wellington": "Wellington accommodation",
    "accommodation_other": "Non-Wellington accommodation",
    "travel_international": "International travel",
    "travel_domestic": "Domestic travel",
    "travel_air": "Air travel",
    "travel_surface": "Surface travel",
    "vip_transport": "VIP transport",
    "parliamentary_service_total": "Parliamentary Service total",
    "inter_parliamentary_clerk": "Inter-parliamentary travel (Office of the Clerk)",
}
BASIS = ("NZD, excluding GST and fringe benefit tax. Costs are those paid in the quarter, so credits and earlier "
         "quarters' invoices can appear. The Office of the Clerk column is separate from the Parliamentary Service "
         "total. Null means the source prints a dash or leaves the cell blank.")
MINISTERS = ("Ministerial travel and accommodation is not included: Internal Affairs releases it separately, so "
             "dashes against a minister do not mean that nothing was spent.")


def disclosures(tree) -> tuple[list[dict], list[str]]:
    """Every quarter in the index, newest first."""
    out, skipped, seen = [], [], set()
    for table in tree.find("table.table--list"):
        for row in within(table, "tr"):
            cells = within(row, "td")
            links = within(row, "a")
            if len(cells) != 2 or not links or "disclosure" not in links[0].get("href"):
                if "disclosure" in plain(words(row)) or PERIOD.search(words(row)):
                    skipped.append(f"index entry {words(row)}")
                continue
            title, link = words(links[0]), links[0].get("href")
            when = PERIOD.search(title)
            months = {name: number for number, name in enumerate(calendar.month_name)}
            if not when or not PAGE.fullmatch(link) or when[1] not in months or when[4] not in months:
                skipped.append(f"index entry {title or link}")
                continue
            if link in seen:
                continue
            seen.add(link)
            try:
                end = date(int(when[5]), months[when[4]], int(when[3]))
                start = date(int(when[2] or when[5]), months[when[1]], 1)
            except ValueError:
                skipped.append(f"index entry {title}")
                continue
            out.append(dict(quarter=f"{end:%Y-%m}", period_start=start.isoformat(), period_end=end.isoformat(),
                            title=title, listed_date=day(words(cells[1])), page_url=f"https://{HOST}{link}"))
    if not out:
        raise ValueError("no quarterly disclosures in the index")
    return sorted(out, key=lambda q: q["period_end"], reverse=True), skipped


def amount(value):
    """A published amount in dollars, None for a dash or blank, ValueError for anything else."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.replace("$", "").replace(",", "").strip()
        if re.fullmatch(r"[-\u2010-\u2015\u2212]*", text):
            return None
        negative = re.fullmatch(r"\((\d+(?:\.\d+)?)\)", text)
        value = float(f"-{negative[1]}" if negative else text)
    if not math.isfinite(value):
        raise ValueError('non-finite amount')
    return int(value) if value == int(value) else round(value, 2)


def columns(rows) -> tuple[int, int, int, dict[str, int]]:
    """Where the heading ends, and the party, member and amount columns."""
    for index, (_, top) in enumerate(rows[:12]):
        names = {plain(v): c for c, v in top.items() if isinstance(v, str)}
        if {"party", "member", "accommodation", "travel"} <= names.keys():
            break
    else:
        raise ValueError("no Party, Member, Accommodation and Travel headings in the workbook")
    below, found = rows[index + 1][1], {}
    for col in sorted(set(top) | set(below)):
        if col <= names["member"]:
            continue
        own, label = plain(below.get(col, "")), plain(f"{top.get(col, '')} {below.get(col, '')}")
        if "clerk" in label or label.startswith("inter"):
            field = "inter_parliamentary_clerk"
        elif "grand total" in label or "subtotal" in label:
            field = "parliamentary_service_total"
        elif label.startswith("vip") or own == "vip transport":
            field = "vip_transport"
        elif own in ("non wellington", "out of wellington"):
            field = "accommodation_other"
        elif own == "wellington":
            field = "accommodation_wellington"
        elif own in ("air", "surface", "international", "domestic"):
            field = "travel_" + own
        else:
            raise ValueError(f"unknown expense column {label!r}")
        if field in found:
            raise ValueError(f"expense column {field} appears twice")
        found[field] = col
    needed = {"accommodation_wellington", "accommodation_other", "parliamentary_service_total", "inter_parliamentary_clerk"}
    if not needed <= found.keys() or sum(name.startswith("travel_") for name in found) != 2:
        raise ValueError("expense columns are missing from the workbook")
    return index + 2, names["party"], names["member"], found


def parse(data: bytes, quarter=None) -> dict:
    """Members, party totals, the grand total and the numbered notes of one workbook."""
    book = Workbook(data)
    rows = book.rows(next(iter(book.sheets)))
    start, party_col, member_col, fields = columns(rows)
    for _, cells in rows[:start - 2]:
        title = plain(" ".join(map(str, cells.values())))
        period = re.search(r"\bto (\w+) (20\d\d)\b", title)
        if quarter and period and period[1] in [month.lower() for month in calendar.month_name]:
            if period[1] != calendar.month_name[int(quarter[-2:])].lower() or period[2] != quarter[:4]:
                raise ValueError("the workbook heading disagrees with the selected quarter")
    members, parties, notes, totals, skipped, party = [], [], {}, [], [], None
    for number, cells in rows[start:]:
        label, name = clean(cells.get(party_col, "")), clean(cells.get(member_col, ""))
        values, bad = {}, False
        for field, col in fields.items():
            try:
                values[field] = amount(cells.get(col))
            except ValueError:
                bad = True
        # Some workbooks keep the note number and its text in two cells.
        note = re.match(r"\(?(\d+)[).]\s*(\S.*)", f"{label} {name}".strip())
        if note and all(value is None for value in values.values()) and not bad:
            notes[note[1]] = note[2]
            continue
        total = re.fullmatch(r"(.*?)\s*\b(?:sub)?totals?:?", label or name, re.I)
        if plain(label) == "check" and not name:
            continue  # the publisher's own arithmetic check, left in some workbooks
        if total and label and name:  # a one-member party whose member row carries the total label
            label, total = total[1], None
        if name:
            party = label or party  # printed on the first row of the party only
        if bad:
            skipped.append(f"row {number} ({name or label})")
        elif total:
            if plain(total[1]) in ("grand", "", "overall"):
                totals.append(values)
            else:
                parties.append(dict(party=total[1], **values))
            party = None
            continue
        elif name:
            marks = re.findall(r"\(([\d, &]+)\)", name)
            refs = [ref for mark in marks for ref in re.findall(r"\d+", mark)]
            members.append(dict(member=clean(re.sub(r"\([\d, &]+\)", "", name)), party=party, note_refs=refs, **values))
        elif any(values.values()):  # a stray zero without a label is not a record
            skipped.append(f"row {number} ({label or 'no name'})")
    if len(members) < MIN_MEMBERS or not parties:
        raise ValueError(f"only {len(members)} members and {len(parties)} party totals in the workbook")
    if len(totals) != 1:
        raise ValueError(f"{len(totals)} grand totals in the workbook")
    for row in members:
        row["notes"] = [f"{ref}) {notes.get(ref, 'not explained in the workbook')}" for ref in row.pop("note_refs")]
    return dict(members=members, parties=parties, total=totals[0], notes=notes, skipped=skipped,
                fields={name: FIELDS[name] for name in fields})


def load(wanted: str | None) -> tuple[dict, dict]:
    """One quarter's workbook, the newest when none is named."""
    listed, unread = disclosures(SOURCE.page(URL))
    if wanted is None:
        chosen = listed[0]
        if unread:
            raise ValueError("cannot tell which quarter is newest: unreadable " + "; ".join(unread))
    else:
        matches = [q for q in listed if q["quarter"] == wanted]
        if not matches:
            if unread:
                raise ValueError("cannot rule out the requested quarter: " + "; ".join(unread))
            raise Invalid(f"No disclosure for a quarter ending {wanted}. Quarters end in 03, 06, 09 or 12, "
                          f"from {listed[-1]['quarter']} to {listed[0]['quarter']}. Run quarters to list them.")
        chosen = matches[0]
    tree = SOURCE.page(chosen["page_url"])
    files = [a.get("href") for a in tree.find("a[href]") if a.get("href").startswith("/media/")]
    books = sorted({f for f in files if f.endswith(".xlsx")})
    if not books:
        if files:
            raise Invalid(f"The {wanted} disclosure has no .xlsx workbook, only "
                          + ", ".join(f"https://{HOST}{f}" for f in sorted(set(files))) + ". Workbooks start at 2014-09.")
        raise ValueError(f"no downloads on {chosen['page_url']}")
    if len(books) > 1:
        raise ValueError(f"{len(books)} workbooks on {chosen['page_url']}")
    text = words(tree.root)
    first = re.search(r"Originally published: (\d+ \w+ \d{4})", text)
    last = re.search(r"Last updated: (\d+ \w+ \d{4})", text)
    url = f"https://{HOST}{books[0]}"
    data = parse(SOURCE.get(url), chosen["quarter"])
    info = dict(source_url=url, latest_data=chosen["period_end"], quarter=chosen["quarter"],
                period_start=chosen["period_start"], period_end=chosen["period_end"],
                published=day(first[1]) if first else None, updated=day(last[1]) if last else None,
                page_url=chosen["page_url"], currency="NZD", columns=data["fields"], basis=BASIS,
                skipped=data["skipped"])
    return data, info


def quarters(args):
    listed, skipped = disclosures(SOURCE.page(URL))
    return listed, dict(source_url=URL, latest_data=listed[0]["period_end"], skipped=skipped,
                        notice="Amounts can be read from 2014-09 on. Earlier quarters are .xls or PDF files on their page.")


def member(args):
    if not plain(args.name):
        raise Invalid("Give an MP's name")
    data, info = load(args.quarter)
    rows = [r for r in data["members"] if has(args.name, r["member"])]
    if not rows and data["skipped"]:
        raise ValueError(f"cannot confirm that {args.name} is not listed: unreadable " + "; ".join(data["skipped"]))
    info["notice"] = MINISTERS
    if not rows:
        info["notice"] = f"No member label in this quarter contains {args.name!r}. {len(data['members'])} were searched."
    return rows, info


def party(args):
    data, info = load(args.quarter)
    # Independents have no published subtotal, so the parties are those of the total rows.
    names = [p["party"] for p in data["parties"]]
    rows = data["parties"]
    if args.name:
        rows = [p for p in rows if plain(p["party"]) == plain(args.name)] or [p for p in rows if has(args.name, p["party"])]
        if len(rows) != 1:
            raise Invalid(f"Choose one party with a published total in this quarter: {', '.join(names)}")
        if args.members:
            rows = [m for m in data["members"] if plain(m["party"]) == plain(rows[0]["party"])]
            if not rows:
                raise ValueError("no members are listed under this party's label")
    elif args.members:
        raise Invalid("Name a party with --members")
    info["notice"] = MINISTERS
    return rows, info


def totals(args):
    data, info = load(args.quarter)
    info["notice"] = MINISTERS
    return [dict(row="Grand Total", **data["total"], members_listed=len(data["members"]),
                 notes=[f"{k}) {v}" for k, v in data["notes"].items()])], info


def quarter(value: str) -> str:
    if not re.fullmatch(r"20\d\d-(03|06|09|12)", value):
        raise Invalid("--quarter is the month the quarter ends, such as 2026-09 for July to September 2026")
    return value


def show(row):
    if "page_url" in row:
        print(row["quarter"], row["title"], "listed", row["listed_date"], row["page_url"])
        return
    print(row.get("member") or row.get("party") or row["row"], f"({row['party']})" if row.get("member") else "")
    for field, label in FIELDS.items():
        if field in row:
            print(f"  {label}: " + ("-" if row[field] is None else f"${row[field]:,}"))
    for note in row.get("notes", []):
        print("  Note", note)


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    one = sub.add_parser("member", help="one MP's published expenses for a quarter")
    one.add_argument("name", help="surname, or first name and surname")
    group = sub.add_parser("party", help="published party totals, or the members of one party")
    group.add_argument("name", nargs="?", help="party label such as Labour, omit for all")
    group.add_argument("--members", action="store_true", help="list the party's members instead of its total")
    every = sub.add_parser("totals", help="the published grand total and explanatory notes")
    for command in (one, group, every):
        command.add_argument("--quarter", type=quarter, metavar="YYYY-MM", help="month the quarter ends, newest when omitted")
    index = sub.add_parser("quarters", help="list the published quarters")
    for command, call in ((one, member), (group, party), (every, totals), (index, quarters)):
        command.set_defaults(call=call)
    add_json(one, group, every, index)
    return parser


def lookup(argv):
    return SOURCE.run(argv, build())


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return emit(lookup(argv), "--json" in argv, show)


if __name__ == "__main__":
    raise SystemExit(main())
