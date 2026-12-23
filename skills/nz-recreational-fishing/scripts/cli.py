#!/usr/bin/env python3
"""Read MPI recreational finfish tables, retaining merged cells, qualifications and notes."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

ROOT = "https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/fishing-rules"
OWNER = "Ministry for Primary Industries"
# Expected table sizes include headings and full-width notes. A changed table needs review.
AREAS = {
    "auckland-kermadec": ("Auckland and Kermadec area", [12, 18, 8, 2]),
    "central": ("Central area", [12, 14, 8, 2]),
    "challenger": ("Challenger area", [19, 12, 8, 2]),
    "chatham-rise": ("Chatham Rise area recreational", [42, 8, 2, 5]),
    "fiordland": ("Fiordland Marine Area", [44, 8, 2, 12]),
    "kaikoura": ("Kaikōura area", [34, 7, 8, 2]),
    "south-east": ("South-East area", [35, 9, 8, 2, 6]),
    "southland": ("Southland area", [32, 8, 8, 2]),
}
SLUGS = {"chatham-rise": "chatham-rise-area-recreational", "fiordland": "fiordland-marine-area"}
WARNING = ("Partial rules only. Local closures, special restrictions, updates and maps may override these tables. "
           "Check the linked MPI page and current notices. This does not establish permission to fish. "
           "Blank cells and dashes do not establish an unlimited catch.")
HEADERS = {"Finfish species", "Baitfish species", "Maximum daily limit per active fisher",
           "Min fish length (cm)", "Minimum fish length (cm)", "Min set net mesh size (mm)",
           "Min drag net mesh size (mm)", "Min net mesh size (mm)", "Min mesh size (mm)",
           "Minimum mesh size (mm)", "Rule", "Blue cod", "Blue cod...", "Restriction",
           "Fiordland Marine Area (outside fiord coastal waters) maximum daily limit per active fisher",
           "The Fiords maximum daily limit per active fisher"}


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def source(area):
    return ROOT + "/" + SLUGS.get(area, area) + "-fishing-rules"


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def text_lines(markup):
    # MPI uses paragraph and line breaks to align e.g. per-fisher and vessel values in one cell.
    pieces = re.split(r"<br\s*/?>|</(?:p|li|h[234])>", markup)
    return "\n".join(part for part in map(plain, pieces) if part)


def words(value):
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return set(re.findall("[a-z0-9]+", "".join(c for c in decomposed if not unicodedata.combining(c))))


def span(attrs, name):
    found = re.search(rf'\b{name}="([0-9]+)"', attrs)
    if found and 1 <= int(found[1]) <= 10:
        return int(found[1])
    if name in attrs:
        raise ValueError(f"unexpected {name}")
    return 1


def table_rows(table, expected):
    lines = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if len(lines) != expected or len(re.findall(r"<tr\b", table)) != expected:
        raise ValueError("finfish table row count changed")
    headers = [line for line in lines if re.search(r"<th\b", line)]
    if len(headers) != 1:
        raise ValueError("missing or duplicate finfish header")
    header = headers[0]
    labels = []
    for attrs, value in re.findall(r"<th\b([^>]*)>(.*?)</th>", header, re.S):
        labels.extend([plain(value)] * span(attrs, "colspan"))
    if (len(labels) < 2 or not set(labels) <= HEADERS
            or labels[0] not in ("Finfish species", "Baitfish species", "Restriction", "Blue cod", "Blue cod...")):
        raise ValueError("unrecognised finfish headings or units")
    lines.remove(header)
    # A merged cell can occupy several rows or columns. Keep one shared group per original cell.
    grid = [[None] * len(labels) for _ in lines]
    notes = []
    for i, line in enumerate(lines):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", line, re.S)
        if not cells or len(cells) != len(re.findall(r"<td\b", line)):
            raise ValueError("missing finfish cells")
        for attrs, markup in cells:
            col = grid[i].index(None)
            width, height = span(attrs, "colspan"), span(attrs, "rowspan")
            value = text_lines(markup) or None
            if i + height > len(lines) or col + width > len(labels):
                raise ValueError("invalid merged finfish cells")
            if width == len(labels):
                if not value or not value.startswith("*"):
                    raise ValueError("unexpected full-width note")
                notes.append(value)
            cell = (value, i, col, width, height)
            for row in grid[i:i+height]:
                for j in range(col, col+width):
                    if row[j] is not None:
                        raise ValueError("overlapping finfish cells")
                    row[j] = cell
        if None in grid[i]:
            raise ValueError("short finfish row")
    rows = []
    for row in grid:
        if row[0][3] == len(labels):
            continue
        if not row[0][0]:
            raise ValueError("missing species or restriction")
        values = {}
        shared = []
        for value, start, col, width, height in dict.fromkeys(row):
            label = " / ".join(dict.fromkeys(labels[col:col+width]))
            if label in values:
                # The Kaikōura species heading spans both the species and its subarea.
                if label != "Finfish species" or not value:
                    raise ValueError("ambiguous table heading")
                label = "Subarea"
            values[label] = value
            if height > 1 and col:
                shared.extend(dict.fromkeys(r[0][0] for r in grid[start:start+height]))
        rows.append({"cells": values, "shared_limit_rows": shared})
    return rows, notes


def parse(page, area, today, species=None):
    title = AREAS[area][0] + " fishing rules"
    dates = re.findall(r'Last reviewed:\s*<time datetime="([0-9-]+)"', page)
    if [plain(h) for h in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)] != [title] or len(dates) != 1:
        raise ValueError("unexpected area or missing MPI review date")
    if not 0 <= (today - date.fromisoformat(dates[0])).days <= 365:
        raise ValueError(f"stale or future MPI page review date {dates[0]}")
    parts = re.split(r"<h2\b[^>]*>", page)
    indexes = [i for i, part in enumerate(parts) if part.startswith("Finfish")]
    if len(indexes) != 1 or not any(p.startswith("Shellfish") for p in parts[indexes[0]+1:indexes[0]+2]):
        raise ValueError("missing or incomplete finfish section")
    section = parts[indexes[0]]
    tables = re.findall(r"<table\b.*?</table>", section, re.S)
    sizes = AREAS[area][1]
    if len(tables) != len(sizes) or len(re.findall(r"<table\b", section)) != len(tables):
        raise ValueError("changed number of finfish tables")
    intro = text_lines(" ".join(parts[1:indexes[0]]))
    if not intro.startswith("Checking the rules"):
        raise ValueError("missing area introduction and notices")
    context = text_lines(re.sub(r"<table\b.*?</table>", " ", section, flags=re.S))
    if "combined daily bag limit" not in context.casefold():
        raise ValueError("combined bag limit text missing")
    query = words(species) if species is not None else set()
    if species is not None and not query:
        raise InvalidInput("supply words in an MPI species name")
    results, notes, extra = [], [], []
    total = 0
    for i, (table, size) in enumerate(zip(tables, sizes), 1):
        rows, footnotes = table_rows(table, size)
        notes.extend(footnotes)
        for row in rows:
            key, label = next(iter(row["cells"].items()))
            if key not in ("Finfish species", "Baitfish species"):
                extra.append(row["cells"])
                continue
            total += 1
            if query <= words(label):
                results.append({"table": i, **row})
    if not results:
        raise InvalidInput("no explicit species row matched. Other rules may apply. " + WARNING)
    # Include notice headings from outside the table section without claiming to resolve closures.
    headings = [plain(h) for h in re.findall(r"<h[23]\b[^>]*>(.*?)</h[23]>", page, re.S)]
    notices = [h for h in headings if re.search(r"closure|closed|restriction|chang|prohibit|season|new daily|unlawful", h, re.I)]
    meta = provenance(source(area), OWNER, latest_data=dates[0], licence="CC BY 4.0 unless otherwise stated")
    meta.update(area=title, warning=WARNING, scope="MPI finfish section only", total=len(results),
                species_rows=total, tables_read=len(tables), paging_complete=True, context=context,
                area_introduction=intro,
                table_notes=notes, additional_rules=extra, related_page_headings=notices)
    return result_envelope(results, meta)


def display(data):
    meta = data["meta"]
    print(meta["area"], "| reviewed", meta["latest_data"])
    print(WARNING)
    print(f"{meta['total']} of {meta['species_rows']} species rows, all {meta['tables_read']} tables read")
    for row in data["results"]:
        print(f"Table {row['table']} | " + " | ".join(f"{k}: {v or 'blank'}" for k, v in row["cells"].items()))
        if row["shared_limit_rows"]:
            print("  Shared limit cell covering " + ", ".join(row["shared_limit_rows"]))
    print(meta["area_introduction"])
    print(meta["context"])
    for note in meta["table_notes"]:
        print(note)
    for rule in meta["additional_rules"]:
        print(" | ".join(f"{k}: {v or 'blank'}" for k, v in rule.items()))
    print("Other headings on this MPI page")
    print("\n".join(meta["related_page_headings"]))
    print(f"MPI, {meta['licence']} | {meta['source_url']} | retrieved {meta['retrieved_at']}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("area", choices=AREAS)
    parser.add_argument("--species", help="words in the MPI species row label")
    parser.add_argument("--json", action="store_true", help="return JSON")
    url, retry = ROOT, None
    try:
        args = parser.parse_args(argv)
        url = source(args.area)
        page = nzfetch.fetch_text(url, allowed_hosts=("www.mpi.govt.nz",), timeout=35)
        data = parse(page, args.area, datetime.now(NZ).date(), args.species)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except nzfetch.Blocked as exc:
        code, message, retry = 4, f"network error: blocked: {exc}", getattr(exc, "retry_after", None)
    except nzfetch.FetchError as exc:
        code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"MPI rules data error: {exc}"
    else:
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            display(data)
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
