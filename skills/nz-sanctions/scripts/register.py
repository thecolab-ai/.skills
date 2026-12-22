"""Read the Russia Sanctions Register workbook and match names, ships and product codes in it.

Raises ValueError when a sheet, column or value no longer looks as expected.
"""
from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from datetime import date, timedelta
from difflib import SequenceMatcher
from xml.etree import ElementTree

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
BLANK_RUN = 5000  # one sheet is padded to a million empty rows
MEASURES = {"Travel Ban": "travel_ban", "Asset Freeze": "asset_freeze", "Aircraft Ban": "aircraft_ban", "Ship Ban": "ship_ban",
            "Service Prohibition": "service_prohibition", "Dealing with Securities": "securities_dealing_ban"}
KINDS = {"Entity": "organisation", "Bank": "organisation", "Individual": "person", "Asset": "general measure"}
# Legal-form words say nothing about identity, so they never decide a match on their own.
FORM_WORDS = set("limited ltd llc llp jsc pjsc ojsc cjsc zao oao ooo pao ao joint stock company co corp corporation inc plc public private the of and".split())
MINIMUMS = {"organisations": 100, "people": 100, "ships": 20, "trade": 100}


# ---- workbook -----------------------------------------------------------------------------


def sheet_rows(book: zipfile.ZipFile, path: str, strings: list[str]):
    blank = 0
    with book.open(path) as stream:
        for _, node in ElementTree.iterparse(stream):
            if node.tag != MAIN + "row":
                continue
            row = {}
            for cell in node:
                value = cell.find(MAIN + "v")
                text = value.text if value is not None else "".join(t.text or "" for t in cell.iter(MAIN + "t"))
                if text:
                    text = strings[int(text)] if cell.get("t") == "s" else text
                    text = " ".join(text.replace("\xa0", " ").split())
                    if text:
                        row[re.sub(r"\d", "", cell.get("r", ""))] = text
            node.clear()
            if row:
                blank = 0
                yield row
            else:
                blank += 1
                if blank > BLANK_RUN:
                    return


def tables(body: bytes) -> dict[str, list[dict]]:
    """{sheet name: rows keyed by column heading}."""
    try:
        book = zipfile.ZipFile(io.BytesIO(body))
        root = ElementTree.fromstring(book.read("xl/sharedStrings.xml"))
        strings = ["".join(t.text or "" for t in item.iter(MAIN + "t")) for item in root]
        targets = {r.get("Id"): r.get("Target", "") for r in ElementTree.fromstring(book.read("xl/_rels/workbook.xml.rels"))}
        output = {}
        for sheet in ElementTree.fromstring(book.read("xl/workbook.xml")).iter(MAIN + "sheet"):
            path = "xl/" + targets[sheet.get(REL)].removeprefix("/xl/")
            headings, rows = None, []
            for row in sheet_rows(book, path, strings):
                if headings is None:
                    if {"Type", "Unique Identifier"} <= set(row.values()) or {"Type", "Country"} <= set(row.values()) \
                            or "Date Exemption Granted" in row.values():
                        headings = row
                    continue
                rows.append({headings[c]: v for c, v in row.items() if c in headings})
            if headings is None:
                raise ValueError(f"no heading row on the {sheet.get('name')!r} sheet")
            output[sheet.get("name").strip()] = rows
            output[sheet.get("name").strip() + " headings"] = list(headings.values())
        return output
    except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError) as exc:
        raise ValueError(f"the register workbook could not be read: {exc}") from exc


def need(book: dict, sheet: str, *columns: str) -> list[dict]:
    missing = [c for c in columns if c not in book.get(sheet + " headings", [])]
    if missing:
        raise ValueError(f"the {sheet!r} sheet is missing columns: {', '.join(missing)}")
    return book[sheet]


def day(value: str | None) -> str | None:
    """Excel day number to ISO date. Text such as 'dd/mm/1985' or 'unknown' is kept as published."""
    if value and re.fullmatch(r"\d{4,5}(\.0+)?", value):
        return (date(1899, 12, 30) + timedelta(days=int(float(value)))).isoformat()
    return value


def sanction_day(value: str | None, required: bool = False) -> str | None:
    result = day(value)
    if (required and not result) or (result and not re.fullmatch(r"\d{4}-\d\d-\d\d", result)):
        raise ValueError(f"unexpected sanction date: {value!r}")
    return result


def compact(record: dict) -> dict:
    return {key: value for key, value in record.items() if value not in (None, [], {})}


def split(value: str | None) -> list[str]:
    return [part.strip() for part in (value or "").split(";") if part.strip()]


def common(row: dict) -> dict:
    measures = {}
    for column, field in MEASURES.items():
        value = row.get(column, "").casefold()
        if value not in {"", "yes", "no"}:
            raise ValueError(f"unexpected {column} value: {row[column]!r}")
        measures[field] = {"yes": True, "no": False, "": None}[value]
    if not row.get("Unique Identifier") or not row.get("Sanction Status"):
        raise ValueError(f"a register row has no identifier or status: {row}")
    return {"id": row["Unique Identifier"], "status": row["Sanction Status"],
            "sanctioned_from": sanction_day(row.get("Date of Sanction"), required=True),
            "additional_sanction_date": sanction_day(row.get("Date of Additional Sanction")), "measures": compact(measures)}


def parse(body: bytes) -> dict[str, list[dict]]:
    book = tables(body)
    output: dict[str, list[dict]] = {k: [] for k in ("organisations", "people", "ships", "general", "trade", "exemptions")}
    for row in need(book, "Russia Sanctions Register", "First name", "Middle name(s)", "Last name", "Name of Asset", "DOB",
                    "Title", "Alias/Alternate Spellings", "Address", "Place of Birth", "Citizenship", "Passport Number",
                    "Sanction Status", "Date of Sanction", "General Rationale for Sanction", *MEASURES):
        if row.get("Type") == "Total":
            continue
        kind = KINDS.get(row.get("Type", ""))
        if not kind:
            raise ValueError(f"unknown record type on the register: {row.get('Type')!r}")
        record = {"kind": kind, **common(row), "reason": row.get("General Rationale for Sanction")}
        if kind == "general measure":
            output["general"].append(compact({**record, "name": row.get("Name of Asset")}))
            continue
        name = " ".join(row[c] for c in ("First name", "Middle name(s)", "Last name") if row.get(c))
        if not name:
            raise ValueError(f"register row {record['id']} has no name")
        record.update(name=name, aliases=split(row.get("Alias/Alternate Spellings")), description=row.get("Title"),
                      associates=row.get("Associates/Relatives"))
        if kind == "person":
            record.update(date_of_birth=day(row.get("DOB")), place_of_birth=row.get("Place of Birth"),
                          citizenships=[row[c] for c in ("Citizenship", "Citizenship 2", "Citizenship 3") if row.get(c)],
                          passport_number_on_register=True if row.get("Passport Number") else None)
            output["people"].append(compact(record))
        else:
            output["organisations"].append(compact({**record, "bank": True if row["Type"] == "Bank" else None, "address": row.get("Address")}))
    for row in need(book, "Ships", "IMO Number", "Name of Ship as of Date of Sanction", "Alias/Alternate Names", "Sanction Status",
                    "Date of Sanction", "Record Deleted Flag", *MEASURES):
        if not valid_imo(row.get("IMO Number", "")):
            raise ValueError(f"unexpected ship number on the register: {row.get('IMO Number')!r}")
        output["ships"].append(compact({
            "kind": "ship", **common(row), "name": row.get("Name of Ship as of Date of Sanction") or "(no name given)",
            "imo": row["IMO Number"], "aliases": split(row.get("Alias/Alternate Names")),
            "deleted_from_register": row.get("Record Deleted Flag"), "deleted_reason": row.get("Reason for Deletion")}))
    output["trade"] = [*trade(need(book, "Trade Measures", "Type of Trade Measure", "Country", "Expiry of Measure",
                                   "Harmonised System (HS) Chapter", "Harmonised System (HS) Code")),
                       *trade(need(book, "Trade Measures - Oil Price Cap", "Type of Trade Measure", "Country", "Expiry of Measure",
                                   "Harmonised System (HS) Chapter", "Harmonised System (HS) Code", "Price Cap (USD per barrel)"))]
    for row in need(book, "Exemptions", "Date Exemption Granted", "Description of Exemption"):
        output["exemptions"].append(compact({
            "granted": sanction_day(row.get("Date Exemption Granted"), required=True), "regulations": row.get("Related Regulation(s)"),
            "description": row.get("Description of Exemption"), "deleted_from_register": row.get("Record Deleted Flag")}))
    for key, minimum in MINIMUMS.items():
        if len(output[key]) < minimum:
            raise ValueError(f"the register lists only {len(output[key])} {key}; the file may be incomplete")
    return output


# ---- product codes ------------------------------------------------------------------------


def trade(rows: list[dict]) -> list[dict]:
    output = []
    for row in rows:
        code, chapter = row.get("Harmonised System (HS) Code", ""), row.get("Harmonised System (HS) Chapter", "")
        description = next((v for k, v in row.items() if k.startswith("Summary of the Products")), None)
        applies_to_all = code.casefold().startswith("all items")
        span = None if applies_to_all else code_span(code, chapter)
        output.append(compact({
            "measure": row.get("Type of Trade Measure"), "description": row.get("Description of Measure"), "country": row.get("Country"),
            "code_as_published": code, "applies_to_all_goods": applies_to_all or None,
            "from_code": span and span[0], "to_code": span and span[1], "unreadable_code": True if not span and not applies_to_all else None,
            "goods": description, "price_cap_usd_per_barrel": float(row["Price Cap (USD per barrel)"]) if row.get("Price Cap (USD per barrel)") else None,
            "in_force_from": sanction_day(row.get("Date Trade Measure Implemented") or row.get("Date of Trade Measure Implemented"), required=True),
            "expires": sanction_day(row.get("Expiry of Measure")), "note": row.get("Additional Information")}))
        if not output[-1].get("measure") or not output[-1].get("country"):
            raise ValueError(f"a trade measure row is incomplete: {row}")
    return output


def code_digits(text: str, chapter: str) -> str | None:
    """Digits of one HS code. The workbook stores many codes as numbers, which drops zeros:
    3.06 is 0306, 27.1 is 2710, 2801.3 is 2801.30 and 2402.1999999999998 is 2402.20."""
    text = re.sub(r"\(.*?\)", "", text).strip()
    if re.fullmatch(r"\d+\.\d{4,}", text):
        text = f"{float(text):.2f}"
    if match := re.fullmatch(r"(\d{1,2})\.(\d{1,2})", text):
        digits = match[1].zfill(2) + match[2].ljust(2, "0")
    elif re.fullmatch(r"\d{4}\.\d", text):
        digits = text.replace(".", "") + "0"
    else:
        digits = re.sub(r"[.\s]|[A-Z]$", "", text)
    if not re.fullmatch(r"(\d\d){2,5}", digits) or (chapter.isdigit() and not digits.startswith(chapter.zfill(2))):
        return None
    return digits


def code_span(text: str, chapter: str) -> tuple[str, str] | None:
    ends = [code_digits(part, chapter) for part in text.split("-")]
    if len(ends) not in (1, 2) or None in ends or len(ends[0]) != len(ends[-1]) or ends[0] > ends[-1]:
        return None
    return ends[0], ends[-1]


def goods_by_code(rows: list[dict], code: str) -> list[dict]:
    found = []
    for row in rows:
        if row.get("applies_to_all_goods"):
            found.append({"match": "applies to all goods", **row})
        elif row.get("from_code"):
            size = min(len(code), len(row["from_code"]))
            if row["from_code"][:size] <= code[:size] <= row["to_code"][:size]:
                found.append({"match": "covers this code" if len(code) >= len(row["from_code"])
                              else "covers part of this code", **row})
    return found


def goods_by_words(rows: list[dict], words: list[str]) -> list[dict]:
    return [{"match": "words in the description", **row} for row in rows
            if all(any(have.startswith(word) for have in tokens(row.get("goods", ""))) for word in words)]


# ---- names --------------------------------------------------------------------------------


def valid_imo(value: str) -> bool:
    return bool(re.fullmatch(r"\d{7}", value)) and sum(int(d) * w for d, w in zip(value, range(7, 1, -1))) % 10 == int(value[6])


def tokens(text: str) -> list[str]:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    return re.findall(r"[^\W_]+", plain.replace("'", "").replace("’", ""))


def name_words(text: str) -> list[str]:
    words = tokens(text)
    return [w for w in words if w not in FORM_WORDS] or words


def near(word: str, choices: set[str]) -> bool:
    return any(abs(len(word) - len(c)) <= 3 and SequenceMatcher(None, word, c).ratio() >= 0.8 for c in choices if len(c) > 3)


def holds_register_name(kind: str, variants: list[list[str]], wanted: set[str]) -> bool:
    """'Sberbank of Russia' should find 'Sberbank', and 'Vladimir V Putin' should find Putin."""
    if kind == "person":
        return {variants[0][0], variants[0][-1]} <= wanted
    return any(set(v) <= wanted and any(len(w) > 3 for w in v) for v in variants)


def match_names(records: list[dict], query: str) -> list[dict]:
    """Closest first: exact names, then records holding every word, then near spellings. Each result says which."""
    wanted = name_words(query)
    found = []
    for record in records:
        variants = [name_words(v) for v in [record["name"], *record.get("aliases", [])]]
        words = {w for variant in variants for w in variant}
        if any(sorted(variant) == sorted(wanted) for variant in variants):
            rank, label = 0, "exact name or alias"
        elif record["kind"] == "person" and wanted == [variants[0][0], variants[0][-1]]:
            rank, label = 1, "first and last name"
        elif all(w in words for w in wanted):
            rank, label = 2, "every word found"
        elif all(w in words or (len(w) > 3 and any(c.startswith(w) for c in words)) for w in wanted):
            rank, label = 3, "start of a word"
        elif holds_register_name(record["kind"], variants, set(wanted)):
            rank, label = 4, "register name within the name given"
        elif all(w in words or (len(w) > 3 and near(w, words)) for w in wanted):
            rank, label = 5, "similar spelling"
        else:
            continue
        found.append((rank, record["name"].casefold(), {"match": label, **record}))
    return [item for _, _, item in sorted(found, key=lambda f: f[:2])]
