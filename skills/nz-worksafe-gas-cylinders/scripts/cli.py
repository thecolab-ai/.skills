#!/usr/bin/env python3
"""WorkSafe's records of approved gas cylinders, LPG cylinder fittings, inspection agencies and cylinder standards.

The files are found on the records page each time. Every answer carries source_url, publisher, licence and retrieved_at,
added in worksafe.py.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime
from typing import Any
from urllib.parse import urljoin

import worksafe as ws
from workbook import Workbook

PAGE = ("/tools-registers-resources/registers/"
        "records-of-cylinders-fittings-and-containers-for-gases-under-pressure/")
FILES = {"standard": "record-of-gas-cylinders", "special": "public-record-of-special-gas-cylinders",
         "fittings": "approved-lpg-cylinder-fittings", "agencies": "recognised-and-withdrawn-cylinder-inspection-agencies",
         "approved": "approved-cylinder-design-standards", "withdrawn": "withdrawn-cylinder-design-standards",
         "fitting": "approved-cylinder-fitting-standards"}
# The first words of each column heading, as WorkSafe writes them. The two cylinder records word some of them differently.
CYLINDER = {"number": "approval or", "registration_date": "registration or", "manufacturer": "manufacturer",
            "country": "country of manufacture", "manufacture_date": "manufacture date", "inspection_agency": "inspection agency",
            "design_standard": "design standard", "gas": "gas traffic", "fill_ratio_or_charging_pressure": "fill ratio or",
            "test_pressure": "test pressure", "water_capacity": "nominal water capacity|water capacity", "neck_thread": "neck thread",
            "outer_diameter": "outer diameter", "wall_thickness": "wall thickness", "length": "length", "tare_weight": "tare weight",
            "empty_weight": "empty weight", "material_and_construction": "material and method", "serial_numbers": "serial number",
            "expiry_date": "expiry date", "pre_commissioning_certificate_issued": "pre comissioning|pre commissioning",
            "authority_conditions": "authority conditions", "certifier_conditions": "certifier conditions", "comments": "comments",
            "changes_introduced": "date changes introduced"}
FITTING = {"register_number": "register number", "registration_date": "date of registration", "model": "cylinder fitting",
           "design_standard": "design standard", "manufacturer": "name of manufacturer", "country": "country of manufacture",
           "material_and_construction": "fitting material", "gas": "gas or gases", "connection": "thread or connection",
           "inspection_agency": "name and country of recognised", "test_certificate_number": "test certificate number",
           "conditions": "authority special conditions", "amended_withdrawn_or_suspended": "specification amended"}
ACTIVE = {"agency": "name of inspection agency", "record_number": "record number", "registered": "date of registration",
          "locations": "locations of operation", "scope": "inspection scope", "mark": "mark", "comments": "comments"}
INACTIVE = {**ACTIVE, "registration_expired": "date of registration expiry", "locations": "domicile of agency", "comments": "special conditions"}
STANDARD = {"standard": "standard", "title": "description|title", "notes": "notes", "regulation": "regulatory reference"}
DATES = ("registration_date", "manufacture_date", "expiry_date", "pre_commissioning_certificate_issued", "changes_introduced",
         "registered", "registration_expired")
FREE = ("changes_introduced", "regulation")  # Columns that not every file has.
SHORT = ("number", "register", "marking", "comments", "authority_conditions", "certifier_conditions", "registration_date",
         "expiry_date", "manufacturer", "country", "manufacture_date", "inspection_agency", "design_standard", "gas",
         "test_pressure", "water_capacity", "serial_numbers", "data_notes")
NUMBER = re.compile(r"(LA[BS])?\s*(DEC)?\s*0*(\d{1,6})\s*(SP|[A-Z])?", re.I | re.S)
CYLINDER_NOTE = ("A cylinder may have no record and still be allowed. WorkSafe keeps no record of UN cylinders. A record is the "
                 "design's or batch's approval, not proof that one cylinder is in test, safe or genuine.")


# -- files --------------------------------------------------------------------------------------

def open_files(names: list[str]) -> tuple[dict[str, Workbook], dict[str, dict]]:
    """Read the named files, each through its present link on the records page."""
    page = ws.empty_page.read(ws.fetch_page(ws.BASE + PAGE))
    links = [node.get("href") for node in page.find("a.document")]
    books, sources = {}, {}
    for name in names:
        found = [link for link in links if re.fullmatch(rf"/dmsdocument/\d+-{FILES[name]}/latest/", link)]
        if len(found) != 1:
            raise ValueError(f"the records page has {len(found)} links to {FILES[name]!r}")
        url = urljoin(ws.BASE, found[0])
        time.sleep(ws.PAUSE)
        books[name] = Workbook(ws.fetch(url))
        sources[name] = {"url": url, "file_last_saved": books[name].modified}
    return books, sources


def stated_date(title: str) -> str:
    """'... as of 4 November 2026', 'as at March 2025' or 'Updated July 2026' as an ISO day or month."""
    found = re.search(r"(?:as of|as at|updated)\s+(?:(\d{1,2})\s+)?([A-Z][a-z]+)\s+(\d{4})", title, re.I)
    if not found:
        raise ValueError(f"no date in the title {title[:80]!r}")
    day = datetime.strptime(f"{found[1] or 1} {found[2]} {found[3]}", "%d %B %Y").date().isoformat()
    return day if found[1] else day[:7]


def columns(row: dict[int, Any], wanted: dict[str, str]) -> dict[str, int]:
    """Column number of each wanted field, by the start of its heading. The most exact heading wins."""
    heads = {number: ws.plain(str(value)) for number, value in row.items()}
    places = {}
    for name, starts in wanted.items():
        fits = [n for n, head in heads.items() if any(head.startswith(start) for start in starts.split("|"))]
        exact = [n for n in fits if heads[n] in starts.split("|")] or fits
        if len(exact) == 1:
            places[name] = exact[0]
        elif exact or name not in FREE:
            raise ValueError(f"{len(exact)} columns are headed {starts!r}")
    return places


def dated(value: Any, notes: list[str], name: str) -> str | None:
    """ISO date when the cell plainly holds one. Other text, such as 'Not available', stays as published."""
    if isinstance(value, str) and re.fullmatch(r"[34]\d{4}", value):
        notes.append(f"{name}: the file holds the day number {value}, read here as a date")
        value = date.fromordinal(date(1899, 12, 30).toordinal() + int(value))
    if isinstance(value, str) and (found := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)):
        try:
            value = date(int(found[3]), int(found[2]), int(found[1]))
        except ValueError:
            return value
    if value == "1001-01-01" or isinstance(value, date) and not 1920 < value.year < 2100:
        notes.append(f"{name}: the file holds {value}, which is not a real date")
        return None
    return value.isoformat() if isinstance(value, date) else value


def table(book: Workbook, sheet: str, head: int, wanted: dict[str, str]) -> list[dict[str, Any]]:
    """Every row below the headings as {field: text or None}, with data_notes for odd cells."""
    held = book.read(sheet)
    places = columns(held.rows.get(head, {}), wanted)
    out = []
    for line in sorted(n for n in held.rows if n > head):
        cells = held.rows[line]
        notes: list[str] = []
        row: dict[str, Any] = {"line": line, "heading": line in held.headings}
        for name, place in places.items():
            value = cells.get(place)
            if name in DATES:
                value = dated(value, notes, name)
            elif isinstance(value, date):
                notes.append(f"{name}: the file holds this as the date {value}, so the text WorkSafe typed is not known")
                value = None
            elif value == "1001-01-01":
                notes.append(f"{name}: the file holds {value}, which is not a real date")
                value = None
            row[name] = value
        row["data_notes"] = notes
        out.append(row)
    if not out:
        raise ValueError(f"sheet {sheet!r} has no rows")
    return out


def title(book: Workbook, sheet: str, line: int = 1) -> str:
    return " ".join(str(v) for v in book.read(sheet).rows.get(line, {}).values())


def meta_for(sources: dict[str, dict], latest: str | None) -> dict[str, Any]:
    meta = ws.base_meta(ws.BASE + PAGE, latest)
    meta.update(files=sources, partial=False, skipped_count=0, skipped=[])
    return meta


def skip(meta: dict[str, Any], what: str) -> None:
    meta["skipped"].append(what)
    meta.update(partial=True, skipped_count=len(meta["skipped"]))


# -- cylinders ------------------------------------------------------------------------------------

def code(value: str) -> tuple[int, str] | None:
    found = NUMBER.fullmatch(value.strip())
    if not found:
        return None
    prefix, declaration, digits, suffix = found.groups()
    return int(digits), ((prefix or "LAB") + (declaration or "") + (suffix or "")).upper()


def cylinder_rows(registers: list[str]) -> tuple[list[dict], dict[str, Any]]:
    books, sources = open_files(registers)
    rows, stated, general, unnumbered = [], {}, [], 0
    for name in registers:
        stated[name] = stated_date(title(books[name], "Sheet1", 2))
        sources[name]["register_date"] = stated[name]
        for row in table(books[name], "Sheet1", 3, CYLINDER):
            texts = {k for k in CYLINDER if row.get(k)}
            number = row["number"] or ""
            if texts == {"number"} and len(number) > 60:
                general.append(number)
            elif texts:
                parts = re.split(r"\s*-\s*", number, maxsplit=1)
                rows.append({**row, "register": name, "number": parts[0] or None, "marking": parts[1] if len(parts) > 1 else None})
                unnumbered += code(parts[0]) is None
    if unnumbered * 10 > len(rows):
        raise ValueError(f"{unnumbered} of {len(rows)} cylinder entries have no readable LAB number")
    # The older of the two dates, because the answer is only as fresh as that.
    meta = meta_for(sources, min(stated.values()))
    if general:
        meta["register_notes"] = general
    meta["note"] = CYLINDER_NOTE
    return rows, meta


def public(row: dict, fields: tuple[str, ...] | None = None) -> dict:
    kept = {k: row.get(k) for k in fields} if fields else {k: v for k, v in row.items() if k not in ("line", "heading", "_same")}
    if not kept.get("data_notes"):
        kept.pop("data_notes", None)
    return kept


def cylinder(args) -> tuple[list, dict]:
    asked = code(" ".join(args.number))
    if not asked:
        raise ws.InputError("give a LAB number such as LAB1234, LAB 139a or LAB5488SP")
    rows, meta = cylinder_rows(["standard", "special"])
    keys = [code(r["number"] or "") for r in rows]
    found = [r for r, key in zip(rows, keys) if key == asked]
    near = sorted({f"{r['number']} ({r['register']})" for r, key in zip(rows, keys) if key and key[0] == asked[0] and key != asked})
    naming = [{k: r[k] for k in ("number", "register", "serial_numbers", "comments", "authority_conditions")} for r in rows
              if any(code(m) == asked for m in re.findall(r"LAB\s?(?:DEC)?\d+(?:SP|[a-z])?\b", f"{r['comments']} {r['authority_conditions']}"))]
    shown = ws.limited(found, args.limit, meta)
    meta["other_approvals_with_the_same_digits"] = near
    if naming:
        meta["entries_that_mention_this_number"] = naming
    if not found:
        meta["no_match_note"] = "Neither record has this exact LAB number. That alone does not show that a cylinder is unapproved."
    elif len(found) > 1:
        meta["several_note"] = "This number covers several entries. Match the serial number, maker and manufacture date."
    order = ("number", "register", "marking", "comments", "authority_conditions", "certifier_conditions")
    return [{**{k: r[k] for k in order}, **{k: v for k, v in public(r).items() if k not in order}} for r in shown], meta


def cylinders(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text))
    rows, meta = cylinder_rows([args.register] if args.register else ["standard", "special"])
    texts = ("number", "marking", "manufacturer", "country", "design_standard", "gas", "inspection_agency", "serial_numbers",
             "authority_conditions", "certifier_conditions", "comments")
    found = [r for r in rows if ws.hits(asked, *(r[k] for k in texts)) == len(asked)]
    shown = ws.limited(found, args.limit, meta)
    if not found:
        meta["no_match_note"] = "No record holds all of these words. Try the maker's name or one serial number alone."
    return [public(r, SHORT) for r in shown], meta


# -- fittings, agencies and standards -----------------------------------------------------------------

def fittings(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    books, sources = open_files(["fittings"])
    if "Approved LPG Cylinder Fittings" not in title(books["fittings"], "Sheet1"):
        raise ValueError("the fittings register has a new title")
    meta = meta_for(sources, books["fittings"].modified)
    rows = []
    for row in table(books["fittings"], "Sheet1", 2, FITTING):
        if row["register_number"] or row["model"]:
            rows.append(row)
        elif any(row[k] for k in FITTING):
            skip(meta, f"row {row['line']}: no register number or model")
    texts = [k for k in FITTING if k not in DATES]
    found = [r for r in rows if ws.hits(asked, *(r[k] for k in texts)) == len(asked)]
    def registered(row):
        try:
            return date.fromisoformat(row["registration_date"] or "")
        except ValueError:
            return date.min

    shown = ws.limited(sorted(reversed(found), key=registered, reverse=True), args.limit, meta)
    meta["date_note"] = "The register shows no date of its own. latest_data is the day WorkSafe last saved the file."
    meta["note"] = ("LPG cylinder fittings of a type cleared for import, newest first. Read conditions and "
                    "amended_withdrawn_or_suspended before relying on an entry.")
    if not found:
        meta["no_match_note"] = "No listed fitting holds all of these words. Try the maker or the model alone."
    return [public(r) for r in shown], meta


def agencies(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    books, sources = open_files(["agencies"])
    book = books["agencies"]
    stated = stated_date(title(book, "Active RIAs"))
    sources["agencies"]["register_date"] = stated
    meta = meta_for(sources, stated)
    rows = []
    for state, sheet, head, wanted in (("active", "Active RIAs", 4, ACTIVE), ("inactive", "Inactive RIAs", 2, INACTIVE)):
        if args.state in (None, state):
            for row in table(book, sheet, head, wanted):
                if row["agency"]:
                    rows.append({"agency": row.pop("agency"), "state": state, **row})
                elif any(row[k] for k in wanted):
                    skip(meta, f"{state} list, row {row['line']}: no agency name")
    found = [r for r in rows if ws.hits(asked, r["agency"], r["record_number"], r["locations"], r["scope"], r["mark"], r["comments"]) == len(asked)]
    # A name match comes before a match in the small print.
    found.sort(key=lambda r: ws.hits(asked, r["agency"]) < len(asked))
    shown = ws.limited(found, args.limit, meta)
    meta["register_notes"] = [str(book.read("Active RIAs").rows[3][2])]
    meta["note"] = ("One row per listed scope. Expiry dates of current recognitions are in comments. A null mark means WorkSafe "
                    "shows it as a picture or not at all: open the file. Do not use an inactive agency for new cylinders.")
    if not found:
        meta["no_match_note"] = "No listed agency holds all of these words. Try part of the name."
    return [public(r) for r in shown], meta


def standards(args) -> tuple[list, dict]:
    asked = ws.words(" ".join(args.text)) if args.text else []
    kinds = {"approved": ("Cylinder standards", 2), "withdrawn": ("Sheet1", 2), "fitting": ("Sheet1", 2)}
    chosen = [args.list] if args.list else list(kinds)
    books, sources = open_files(chosen)
    meta = meta_for(sources, min(books[name].modified for name in chosen))
    rows, notes = [], {}
    for name in chosen:
        group = None
        for row in table(books[name], *kinds[name], STANDARD):
            if row["heading"]:
                group = row["standard"]
            elif row["standard"] and ws.plain(row["standard"]).startswith("general register note"):
                notes[name] = row["title"]
            elif row["standard"] and (rows[-1:] or [{}])[0].get("_same") == (row["standard"], row["title"], row["notes"]):
                continue  # One entry merged over two rows.
            elif row["standard"]:
                row["_same"] = (row["standard"], row["title"], row["notes"])
                rows.append({"standard": " ".join(row.pop("standard").split()), "list": name, "group": group, **row})
            elif row["title"] or row["notes"]:
                skip(meta, f"{name} list, row {row['line']}: no standard number")
    found = [r for r in rows if ws.hits(asked, r["standard"], r["title"], r["notes"]) == len(asked)]
    found.sort(key=lambda r: ws.hits(asked, r["standard"]) < len(asked))
    shown = ws.limited(found, args.limit, meta)
    meta["register_notes"] = notes
    meta["date_note"] = "These lists show no date of their own. latest_data is the day WorkSafe last saved the oldest file read."
    meta["note"] = "Lists: approved = usable for new cylinders, withdrawn = not for new cylinders, fitting = for cylinder fittings."
    if not found:
        meta["no_match_note"] = "No listed standard holds all of these words. Try the number alone, without the year."
    return [public(r) for r in shown], meta


def build() -> ws.Parser:
    parser = ws.Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, run, about: str, words: str, nargs: str = "*", dest: str = "text") -> Any:
        command = sub.add_parser(name, help=about)
        command.add_argument(dest, nargs=nargs, help=words)
        command.add_argument("--limit", type=ws.count, default=10, help="entries to show, 0 for all (default 10)")
        command.add_argument("--json", action="store_true", help="machine-readable output")
        command.set_defaults(run=run)
        return command

    add("cylinder", cylinder, "everything recorded for one LAB number", "for example LAB1234, 'LAB 139a' or LAB5488SP", "+", "number")
    add("cylinders", cylinders, "search both cylinder records", "maker, standard, gas or serial number. All must match", "+").add_argument(
        "--register", choices=("standard", "special"), help="standard designs, or special (SP) cylinders")
    add("fittings", fittings, "approved LPG cylinder fittings", "maker, model, standard or CYF number. All must match")
    add("agencies", agencies, "recognised and withdrawn cylinder inspection agencies", "name, place, mark or scope words").add_argument(
        "--state", choices=("active", "inactive"), help="default: both")
    add("standards", standards, "approved and withdrawn cylinder standards, and fitting standards", "standard number or title words").add_argument(
        "--list", choices=("approved", "withdrawn", "fitting"), help="default: all three")
    return parser


def main(argv: list[str] | None = None) -> int:
    return ws.main(build(), argv, ws.BASE + PAGE)


if __name__ == "__main__":
    raise SystemExit(main())
