#!/usr/bin/env python3
"""Fixture check, then one bounded live look at the regional figures (two requests, ten seconds apart)."""
import io
import json
import zipfile
from xml.sax.saxutils import escape

import cli
from testkit import FIXTURES, ask, live


def make_xlsx(sheets: dict[str, dict[str, str]]) -> bytes:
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


def replies(url: str, old: str = "", new: str = ""):
    if not url.endswith(".zip"):
        return (FIXTURES / "release.html").read_bytes()
    table = (FIXTURES / "survey.csv").read_text(encoding="utf-8")
    assert old in table
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as files:
        files.writestr("a/data.csv", "\ufeff" + (table.replace(old, new, 1) if old else table))
        files.writestr("a/descriptions.xlsx", make_xlsx(
            json.loads((FIXTURES / "descriptions.json").read_text(encoding="utf-8"))["sheets"]))
    return out.getvalue()


def fixture() -> None:
    data = ask("figures", "--topic", "crime", "--group", "auckland", replies=replies)
    (row,) = data["results"]
    assert (row["estimate"], row["margin_95"], row["group"], row["flag"]) == (17.6, 2.4, "Auckland", None)
    assert "2024" in data["meta"]["latest_data"]


def main() -> int:
    fixture()
    print("[PASS] fixture: Auckland crime experience")
    data = live("figures", "--topic", "crime", "--topic", "police-trust", "--by", "region")
    if data:
        assert len(data["results"]) == 72 and not data["meta"]["partial"], data["meta"]
        assert all(r["estimate"] is not None for r in data["results"])
        print("[PASS] live: 12 regions, 6 figures each")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
