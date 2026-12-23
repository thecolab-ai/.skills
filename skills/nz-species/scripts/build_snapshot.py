#!/usr/bin/env python3
"""Maintainer tool: rebuild data/nztcs-current.json.gz from an NZTCS Excel export.

Get the export by hand: open https://nztcs.org.nz/, press "Export", and save the
file. This script reads that file and sends nothing to NZTCS.

    python3 build_snapshot.py "NZTCS Exported Data.xlsx" 2026-12-22T01:07:05Z
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
TARGET = Path(__file__).resolve().parents[1] / "data" / "nztcs-current.json.gz"
FIELDS = {
    "species_id": "Species ID", "name": "Current Name and Authority", "species": "Current Species Name",
    "common_name": "Preferred Common Name", "maori_name": "Preferred Māori Name", "category": "Category",
    "status": "Status", "qualifiers": "Qualifiers", "report_id": "Report ID", "year_assessed": "Year Assessed",
    "class": "Class", "phylum": "Phylum", "kingdom": "Kingdom", "bio_status": "Bio Status", "environment": "Environment",
}


def read_rows(path: str) -> list[dict[str, str]]:
    with zipfile.ZipFile(path) as book:
        strings = ["".join(t.text or "" for t in item.iter(NS + "t")) for item in ET.fromstring(book.read("xl/sharedStrings.xml")).iter(NS + "si")]
        rows = []
        for row in ET.fromstring(book.read("xl/worksheets/sheet1.xml")).iter(NS + "row"):
            cells = {}
            for cell in row.iter(NS + "c"):
                value = cell.findtext(NS + "v")
                if value is not None:
                    cells[re.sub(r"\d", "", cell.get("r"))] = strings[int(value)] if cell.get("t") == "s" else value
            rows.append(cells)
    header = {column: name.strip() for column, name in rows[0].items()}
    return [{header[c]: " ".join(re.sub(r"<[^>]+>", "", v).split()) for c, v in row.items() if c in header} for row in rows[1:]]


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    rows = read_rows(sys.argv[1])
    other_names: dict[str, set[str]] = {}
    for row in rows:
        names = {row.get("Assessment Name and Authority", ""), *re.split(r"[;|]", row.get("Alternative Names", ""))}
        other_names.setdefault(row["Species ID"], set()).update(n.strip() for n in names if n.strip())
    current = [row for row in rows if row["Report Published Status"] == "CURRENT"]
    reports = {int(float(row["Report ID"])): row["Report Name"] for row in current}
    taxa = []
    for row in current:
        record = [int(float(row.get(source) or 0)) if key in ("species_id", "report_id", "year_assessed") else row.get(source, "") for key, source in FIELDS.items()]
        taxa.append(record + [sorted(other_names[row["Species ID"]] - {row[FIELDS["name"]]})])
    if len({t[0] for t in taxa}) != len(taxa):
        raise SystemExit("a taxon has two current assessments; check the export")
    payload = {"exported_at": sys.argv[2], "reports": reports, "fields": [*FIELDS, "other_names"], "taxa": sorted(taxa)}
    TARGET.parent.mkdir(exist_ok=True)
    with gzip.GzipFile(TARGET, "wb", mtime=0) as out:
        out.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode())
    print(f"{len(taxa)} taxa, {len(reports)} reports, {TARGET.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
