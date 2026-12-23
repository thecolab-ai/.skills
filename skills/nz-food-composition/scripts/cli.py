#!/usr/bin/env python3
"""Read the 2021 Concise New Zealand Food Composition Tables (14th edition)."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import sys
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

SOURCE = "https://www.foodcomposition.co.nz/downloads/concise-14-edition.xlsx"
OWNER = "The New Zealand Institute for Bioeconomy Science Limited and the Ministry of Health (New Zealand)"
TERMS = ("Access, use and supply subject to https://www.foodcomposition.co.nz/terms "
         "Keep FOODfiles™ data unaltered and acknowledge its source.")
WARNING = ("Historical 2021 edition. Coverage may be partial. Found 1,280 foods and 34 nutrient "
           "columns. The download page describes 1,281 foods and 38 components.")
# Row numbers, layout and serving associations are specific to this edition.
DIGEST = "ff36e6f1251f95a1115af97e4f7b33488693a131dbd1634b106aa32f308ef319"


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def sheet(data):
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Changed or incomplete 2021 workbook. Recheck rows and units before use.")
    with zipfile.ZipFile(io.BytesIO(data)) as book:
        strings = ["".join(node.itertext()) for node in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        xml = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
    for row in xml.findall(".//{*}row"):
        values = {}
        for cell in row.findall("{*}c"):
            raw = cell.findtext("{*}v")
            if raw is not None:
                col = cell.attrib["r"].rstrip("0123456789")
                values[col] = strings[int(raw)] if cell.get("t") == "s" else float(raw)
        yield int(row.attrib["r"]), values


def foods():
    data, _, _ = nzfetch.fetch_bytes(SOURCE, timeout=16, max_bytes=2_000_000,
                                      allowed_hosts={"www.foodcomposition.co.nz"})
    rows = sheet(data)
    _, names = next(rows)
    next(rows)
    _, units = next(rows)
    columns = {c: f"{' '.join(names[c].split())} ({units[c]})"
               for c in names if c not in ("A", "B", "C")}
    items = []
    for row, values in rows:
        if not values:
            continue
        if "C" not in values:
            group = values["B"]
            continue
        # The two unnamed IDs still have separate 100 g rows. One tuber
        # measure repeats the preceding food's ID but has a different mass.
        if values["C"] == 100:
            items.append(dict(row=row, food_id=values.get("A"), name=values["B"],
                              group=group, measures=[]))
        items[-1]["measures"].append(dict(
            row=row, label=values["B"], measure_g=values["C"],
            nutrients={label: values.get(c) for c, label in columns.items()}))
    return items


def display(result):
    meta = result["meta"]
    print(WARNING)
    print(f'{meta["total"]} matching foods, whole worksheet read')
    for item in result["results"]:
        print(item["row"], item["food_id"] or "ID unknown", item["group"], item["name"], sep=" — ")
        for measure in item.get("measures", []):
            print(f'  {measure["label"]} | {measure["measure_g"]:g} g')
            for label, value in measure["nutrients"].items():
                print("   ", label, value if value is not None else "unknown")
    print(SOURCE, "retrieved", meta["retrieved_at"])
    print(OWNER, TERMS, sep="\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    search = subs.add_parser("search", help="find foods by name or FoodID")
    search.add_argument("term")
    food = subs.add_parser("food", help="get all measures for a food row from search")
    food.add_argument("row", type=int)
    for sub in (food, search):
        sub.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, OWNER, licence=TERMS, latest_data="2021")

    try:
        args = parser.parse_args(argv)
        if args.command == "search":
            term = fold(args.term.strip())
            if not any(c.isalnum() for c in term):
                raise InputError("Supply a food name or FoodID")
        items = foods()
        if args.command == "search":
            matches = [{k: v for k, v in item.items() if k != "measures"} for item in items
                       if term in fold(item["name"]) or term == fold(item["food_id"] or "")]
        else:
            matches = [item for item in items if args.row == item["row"]]
        if not matches:
            raise InputError("No matching food. Use a name in search and a food row in food.")
        result = result_envelope(matches, dict(meta(), total=len(matches), food_count=len(items),
                                                paging_complete=True, partial=True, warning=WARNING))
    except InputError as exc:
        result = error_envelope(2, str(exc), meta())
    except nzfetch.Blocked as exc:
        result = error_envelope(4, f"Blocked: {exc}", meta(), retry_after=getattr(exc, "retry_after", None))
    except nzfetch.FetchError as exc:
        result = error_envelope(5, f"Network error: {exc}", meta())
    except ValueError as exc:
        result = error_envelope(6, str(exc), meta())
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        display(result)
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
