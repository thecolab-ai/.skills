#!/usr/bin/env python3
"""Look up New Zealand ministers' quarterly travel and accommodation expenses."""
from __future__ import annotations

import re

import common
from common import InputError, Parser, SourceError, Unsupported, matches, plain, words
from workbook import sheets

ROOT = "https://www.dia.govt.nz/"
RECENT = ROOT + "Ministers-expense-releases-recent-disclosures"
EARLIER = ROOT + "Ministers-expense-releases---previous-disclosures"
PUBLISHER = "Department of Internal Affairs"
LICENCE = "CC BY 4.0 unless otherwise stated"
SOURCE = common.Source(RECENT, ("www.dia.govt.nz",))
MOST = 12
# Heading words of each expense column, in the order they are tried.
COLUMNS = (("out_of_wellington_accommodation", "out of wellington"), ("wellington_accommodation", "wellington accommodation"),
           ("domestic_air_travel", "domestic air travel"), ("surface_travel", "surface travel"),
           ("internal_subtotal", "sub total internal costs"), ("international_travel", "international travel"))
FIELDS = [name for name, _ in sorted(COLUMNS, key=lambda item: item[0] != "wellington_accommodation")]
MARK = r"\(\s*([A-Z])\s*\)"


def disclosures(address: str) -> list[dict]:
    """Every quarter an index page lists, with its files."""
    found: list[dict] = []
    for node in SOURCE.page(address).root.walk():
        if node.tag == "h2":
            text = words(node)
            ends = re.findall(r"([A-Za-z]{3,10})\s+(\d{4})", text)
            month = common.month_number(ends[-1][0]) if ends and re.match(r"Ministers.? Expenses", text) else None
            found.append({"ending": f"{ends[-1][1]}-{month:02d}" if month else None,
                          "heading": re.sub(r"^Ministers.? Expenses[\s\-\u2013]*", "", text), "files": {}})
        elif node.tag == "a" and found and found[-1]["ending"]:
            kind = re.search(r"\.(xlsx|xls|pdf|docx?)$", node.get("href").strip().casefold())
            for link in common.links(node, ROOT) if kind else []:
                found[-1]["files"].setdefault(kind[1], link["url"])
    if address == RECENT:
        for item in found:
            if item["ending"] and not set(item["files"]) & {"xlsx", "xls"}:
                raise SourceError(f"No spreadsheet found for the listed quarter ending {item['ending']}")
    found = [item for item in found if item["ending"] and set(item["files"]) & {"xlsx", "xls"}]
    if not found:
        raise SourceError("the page lists no quarterly expense spreadsheets")
    return found


def money(text: str) -> tuple[float | None, list[str]]:
    """A dollar value and any note letters typed beside it, such as "1,391 (D)" or "(6,904) (B)"."""
    notes = re.findall(MARK, text)
    bare = re.sub(MARK, "", text).replace("$", "").replace(",", "").strip()
    negative = re.fullmatch(r"\((.+)\)", bare)
    try:
        value = round(float(negative[1] if negative else bare), 2)
    except ValueError:
        return None, notes
    return -value if negative else value + 0.0, notes


def title_period(text: str) -> tuple[str | None, str | None]:
    days = re.findall(r"(\d{1,2})\s+([A-Za-z]{3,10})(?:\s+(\d{4}))?", text)[-2:]
    if len(days) != 2 or not days[1][2]:
        return None, None
    start, end = (common.written_day(f"{day} {month} {year or days[1][2]}") for day, month, year in days)
    return (start.isoformat(), end.isoformat()) if start and end and start <= end else (None, None)


def read_tables(data: bytes) -> tuple[list[dict], list[dict]]:
    """The expense tables on the visible sheets. A change of government puts two tables in one file."""
    tables: list[dict] = []
    skipped: list[dict] = []
    for sheet, rows in sheets(data):
        title, table, party = None, None, None
        for number, row in enumerate(rows, 1):
            cells = row["cells"]
            if not cells:
                continue
            texts = [cells[key] for key in sorted(cells)]
            if re.search(r"EXPENSES FROM", texts[0], re.I):
                title, table, party = texts[0], None, None
                continue
            heads = {}
            for key, text in cells.items():
                name = next((name for name, words_in in COLUMNS if words_in in plain(text)), None)
                if name and name not in heads.values() and len(text) < 120:
                    heads[key] = name
            if len(heads) >= 5:
                if len(heads) != len(COLUMNS) or not title:
                    raise SourceError(f"the expense headings on sheet {sheet!r} have changed")
                first = min(heads)
                split = [key for key in cells if key < first and "party" in plain(cells[key])] \
                    and [key for key in cells if key < first and "minister" in plain(cells[key])]
                start, end = title_period(title)
                table = {"title": title, "period_start": start, "period_end": end, "heads": heads, "first": first,
                         "party_column": min(cells) if split else None, "rows": [], "notes": [], "in_notes": False}
                tables.append(table)
                continue
            if table is None:
                continue
            if plain(texts[0]) in ("notes", "note"):
                table["in_notes"] = True
                continue
            values, printed, marks = {}, {}, []
            for key in sorted(cells):
                head = max((place for place in table["heads"] if place <= key), default=None)
                if head is None:
                    continue
                value, notes = money(cells[key])
                marks += notes
                field = table["heads"][head]
                if value is None and not re.fullmatch(MARK, cells[key]):
                    printed.setdefault(field, cells[key])
                elif value is not None and field not in values:
                    values[field] = value
            labels = [cells[key] for key in sorted(cells) if key < table["first"]]
            marks += [mark for text in labels for mark in re.findall(MARK, text)]
            labels = [" ".join(re.sub(MARK, "", text).split()) for text in labels]
            if table["party_column"] and cells.get(table["party_column"]) and "total" not in plain(labels[0]):
                party = labels[0]
                labels = labels[1:]
            label = next((text for text in labels if text), None)
            if table["in_notes"] and not (values and "total" in plain(label)):
                table["notes"].append(" ".join(texts))
                continue
            if not values and not printed:
                party = label or party
                continue
            if row["hidden"] and not any(values.values()):
                continue
            if not label:
                skipped.append({"sheet": sheet, "row": number, "text": " | ".join(texts)[:120], "reason": "figures without a name"})
                continue
            total = "total" in plain(label)
            whole = total and bool(re.search(r",| and |all parties|govt", label, re.I))
            of_party = re.sub(r"(?i)\btotals?\b", "", label).strip() if total else party
            if total and party and plain(of_party).startswith(plain(party)):
                of_party = party
            row_out = {"name": label, "party": None if whole else " ".join(of_party.split()) if of_party else None,
                       "total": total, "whole_executive": whole, "marks": sorted(set(marks)),
                       **{field: values.get(field) for field in FIELDS}}
            # Older files print "-", "N/A" or "Allocated Crown Owned Property" where there is no figure.
            row_out["no_figure"] = {field: printed.get(field, "blank") for field in FIELDS if field not in values}
            parts = [values[field] for field in FIELDS[:4] if field in values]
            if parts and abs(sum(parts) - values.get("internal_subtotal", 0)) > 2:
                row_out["check"] = (f"As published, the four categories add to {sum(parts):,.2f} but the subtotal is "
                                    f"{values.get('internal_subtotal', 'blank')}")
            table["rows"].append(row_out)
    tables = [table for table in tables if any(not row["total"] for row in table["rows"])]
    if not tables:
        raise SourceError("the workbook has no readable expense table")
    return tables, skipped


def quarter(item: dict) -> tuple[list[dict], dict, list[dict]]:
    """The rows of one quarter, its notes and conflicts, and any rows that could not be read."""
    if "xlsx" not in item["files"]:
        raise Unsupported(f"The quarter ending {item['ending']} is published only as an old .xls file, which this skill "
                          f"does not read. Open {item['files']['xls']}")
    url = item["files"]["xlsx"]
    tables, skipped = read_tables(SOURCE.data(url))
    records = []
    for table in tables:
        for row in table["rows"]:
            notes = [note for mark in row["marks"] for note in table["notes"] if re.match(rf"\(\s*{mark}\s*\)", note)]
            record = {key: value for key, value in row.items() if key != "marks"}
            records.append({"period_start": table["period_start"], "period_end": table["period_end"], **record,
                            "note_letters": row["marks"], "notes": notes, "file_url": url})
    ends = [table["period_end"] for table in tables if table["period_end"]]
    about = {"ending": item["ending"], "file_url": url, "titles": [table["title"] for table in tables],
             "notes": list(dict.fromkeys(note for table in tables for note in table["notes"]))}
    if not ends or max(ends)[:7] != item["ending"]:
        about["conflict"] = (f"DIA's page lists this file under the quarter ending {item['ending']}, "
                             f"but the workbook's own title is {tables[0]['title']!r}")
    return records, about, [{"quarter": item["ending"], **entry} for entry in skipped]


def wanted_quarters(ending: str | None, last: int) -> list[dict]:
    listed = disclosures(RECENT)
    if ending or last > len(listed):
        if not ending or ending not in [item["ending"] for item in listed]:
            listed += disclosures(EARLIER)
    unique = {item["ending"]: item for item in reversed(listed)}
    order = sorted(unique, reverse=True)
    if ending and ending not in unique:
        raise InputError(f"No disclosure is listed for a quarter ending {ending}. Listed: {order[-1]} to {order[0]}, "
                         "quarters end in months 03, 06, 09 and 12")
    order = [key for key in order if not ending or key <= ending]
    return [unique[key] for key in order[:last]]


def answer(args) -> tuple[list[dict], dict]:
    if args.command == "quarters":
        listed = {item["ending"]: item for item in reversed(disclosures(RECENT) + disclosures(EARLIER))}
        rows = [{"ending": key, "listed_as": listed[key]["heading"], "readable_here": "xlsx" in listed[key]["files"],
                 "files": listed[key]["files"]} for key in sorted(listed, reverse=True)]
        return rows, {"source_url": RECENT, "other_source_urls": [EARLIER], "latest_data": rows[0]["ending"],
                      "quarters": len(rows)}
    ending = args.ending
    if ending and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", ending):
        raise InputError("--ending takes the month a quarter ends in, such as 2026-09")
    name = " ".join(getattr(args, "name", None) or [])
    if args.command == "minister" and not plain(name):
        raise InputError("Give a minister's name")
    last = getattr(args, "last", 1)
    if last > MOST:
        raise InputError(f"--last can be at most {MOST} quarters")
    party = getattr(args, "party", None)
    results, abouts, skipped, listed_names = [], [], [], []
    for item in wanted_quarters(ending, last):
        try:
            rows, about, missed = quarter(item)
        except (SourceError, Unsupported) as exc:
            if last == 1:
                raise
            skipped.append({"quarter": item["ending"], "reason": str(exc)})
            continue
        abouts.append(about)
        skipped += missed
        people = [row for row in rows if not row["total"]]
        listed_names += [row["name"] for row in people]
        if args.command == "totals":
            results += [row for row in rows if row["total"]]
            continue
        if party:
            party = common.choose(party, [row["party"] for row in people if row["party"]], "Party")
            people = [row for row in people if row["party"] == party]
        results += [row for row in people if not name or matches(name, row["name"])]
    if not abouts:
        raise SourceError("none of the quarterly workbooks could be read")
    for row in results:
        if args.command != "totals":
            del row["total"], row["whole_executive"]
    details = {"source_url": abouts[0]["file_url"], "other_source_urls": [about["file_url"] for about in abouts[1:]],
               "latest_data": abouts[0]["ending"], "currency": "NZD",
               "basis": "excludes GST, fringe benefit tax and depreciation as applicable; may include costs from earlier quarters",
               "quarters": abouts, "returned": len(results),
               "partial": bool(skipped), "skipped_count": len(skipped), "skipped": skipped}
    if name and not results:
        details["listed_names"] = list(dict.fromkeys(listed_names))
    return results, details


def show(results: list[dict], meta: dict) -> None:
    if results and "listed_as" in results[0]:
        for row in results:
            print(f"{row['ending']}  {row['listed_as']}{'' if row['readable_here'] else '  (old .xls, open it by hand)'}")
            print(f"    {row['files'].get('xlsx') or row['files'].get('xls')}")
        return
    period = None
    for row in results:
        if (row["period_start"], row["period_end"]) != period:
            period = (row["period_start"], row["period_end"])
            print(f"\n{period[0]} to {period[1]}, NZ dollars, excluding GST")
            print(f"{'':38}{'Wgtn accom':>12}{'Other accom':>12}{'Flights':>12}{'Surface':>12}{'Subtotal':>13}{'Overseas':>13}")
        money_text = [f"{row[field]:,.2f}" if row[field] is not None else "-" for field in FIELDS]
        label = row["name"] + (f" ({row['party']})" if row["party"] and not row.get("total") else "")
        label += "".join(f" [{mark}]" for mark in row["note_letters"])
        print(f"{label[:37]:38}" + "".join(text.rjust(width) for text, width in zip(money_text, (12, 12, 12, 12, 13, 13))))
        for field, text in row["no_figure"].items():
            if text != "-":
                print(f"    {field.replace('_', ' ')}: printed as {text!r}")
        if row.get("check"):
            print(f"    CHECK: {row['check']}")
    if not results:
        print("No minister of that name is listed. Listed: " + ", ".join(meta.get("listed_names", [])))
    for about in meta["quarters"]:
        print(f"\nQuarter ending {about['ending']}")
        for note in about["notes"]:
            print(f"  {note}")
        if about.get("conflict"):
            print(f"  CHECK: {about['conflict']}")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    everyone = sub.add_parser("ministers", help="every minister's figures for one quarter")
    everyone.add_argument("--party", help="only one party, such as National")
    minister = sub.add_parser("minister", help="one minister's figures")
    minister.add_argument("name", nargs="+")
    totals = sub.add_parser("totals", help="party totals and the whole Executive's total")
    for command in (minister, totals):
        command.add_argument("--last", type=common.count, default=1, metavar="N", help=f"newest N quarters, up to {MOST}")
    quarters = sub.add_parser("quarters", help="list the published quarters and their files")
    for command in (everyone, minister, totals):
        command.add_argument("--ending", metavar="YYYY-MM", help="month the quarter ends in; the newest if left out")
    for command in (everyone, minister, totals, quarters):
        command.add_argument("--json", action="store_true", help="print machine-readable JSON")
    return common.run(parser, argv, SOURCE, PUBLISHER, LICENCE, answer, show)


if __name__ == "__main__":
    raise SystemExit(main())
