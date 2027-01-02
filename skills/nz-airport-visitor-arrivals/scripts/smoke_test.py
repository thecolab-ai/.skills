#!/usr/bin/env python3
"""Fixture check, then one bounded live look at the latest month (three requests, ten seconds apart)."""
import io
import json
import zipfile
from xml.sax.saxutils import escape

import cli
from testkit import FIXTURES, ask, live


def workbook(change=None) -> bytes:
    """The saved cells as a real .xlsx file."""
    sheets = json.loads((FIXTURES / "workbook.json").read_text(encoding="utf-8"))["sheets"]
    if change:
        change(sheets)
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as book:
        book.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{office}"><sheets>' + "".join(
            f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(sheets, 1)) + "</sheets></workbook>")
        book.writestr("xl/_rels/workbook.xml.rels", "<Relationships>" + "".join(
            f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1)) + "</Relationships>")
        for i, cells in enumerate(sheets.values(), 1):
            book.writestr(f"xl/worksheets/sheet{i}.xml", f'<worksheet xmlns="{main}">' + "".join(
                f'<c r="{at}" t="inlineStr"><is><t>{escape(text)}</t></is></c>' for at, text in cells.items()) + "</worksheet>")
    return out.getvalue()


def replies(url: str, change=None):
    if url.endswith(".xlsx"):
        return workbook(change)
    return (FIXTURES / ("index.html" if "?" in url else "release.html")).read_bytes()


def fixture() -> None:
    data = ask("visitors", "Hamilton", "DUD", "ZQN", replies=replies)
    assert data["meta"]["latest_data"] == "2026-10" and data["meta"]["released"] == "2026-12-10"
    assert [(r["month"]["visitors"], r["year_ended"]["visitors"]) for r in data["results"]] == [
        (1971, 28897), (548, 9432), (39679, 527839)]


def main() -> int:
    fixture()
    print("[PASS] fixture: three airports, month and year")
    data = live("visitors")
    if data:
        ports = {r["port"]: r for r in data["results"]}
        assert ports["Auckland airport"]["month"]["visitors"] > 10_000 and not data["meta"]["partial"], data["meta"]
        print("[PASS] live:", data["meta"]["latest_data"], len(ports), "ports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
