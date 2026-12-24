#!/usr/bin/env python3
"""Exercise the two monthly stock sheets without a live download."""
from datetime import date
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape
from zipfile import ZipFile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
TODAY = date(2026, 12, 23)
PACKAGE = {"success": True, "result": {"name": cli.NAME, "resources": [
    {"name": SAMPLE["name"], "url": SAMPLE["url"]}]}}


def book(edit=None, date1904="0"):
    # Repack the source cells as a minimal XLSX with workbook relationships.
    buf = BytesIO()
    strings, sheets, links = [], [], []
    with ZipFile(buf, "w") as archive:
        for i, title in (("19", "Stock volume by product"), ("21", "Consumption cover")):
            sheets.append(f'<sheet name="{title}" r:id="rId{i}"/>')
            links.append(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>')
            rows = []
            for n, source in enumerate(SAMPLE[i], 1):
                cells = []
                for col, value in source.items():
                    value = (edit or {}).get((i, n, col), value)
                    if value is None:
                        continue
                    attr = ""
                    if n == 1:
                        strings.append(f"<si><t>{escape(value)}</t></si>")
                        value, attr = len(strings) - 1, ' t="s"'
                    cells.append(f'<c r="{col}{n}"{attr}><v>{value}</v></c>')
                rows.append(f'<row r="{n}">{"".join(cells)}</row>')
            archive.writestr(f"xl/worksheets/sheet{i}.xml",
                             f'<worksheet><sheetData>{"".join(rows)}</sheetData></worksheet>')
        archive.writestr("xl/workbook.xml", f'<workbook xmlns:r="urn:rels"><workbookPr date1904="{date1904}"/>'
                         f'<sheets>{"".join(sheets)}</sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels", f'<Relationships>{"".join(links)}</Relationships>')
        archive.writestr("xl/sharedStrings.xml", f'<sst>{"".join(strings)}</sst>')
    return buf.getvalue()


def run(code, *args, body=None, today=TODAY, error=None):
    reply = (book() if body is None else body, "application/octet-stream", SAMPLE["url"])
    with patch.object(cli.nzfetch, "fetch_json", return_value=PACKAGE, side_effect=error), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
        data = cli.lookup([*args, "--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    assert bool(data["results"]) == (code == 0)
    return data


def fixtures():
    data = run(0)
    assert len(data["results"]) == 9 and not data["meta"]["partial"]
    assert data["meta"]["latest_data"] == "2026-10" and data["meta"]["paging_complete"]
    assert data["results"][2]["stock_ml"] == 1279.4 and data["results"][2]["consumption_cover_days"] == 31
    diesel, = run(0, "--month", "2026-09", "--product", "diesel")["results"]
    assert diesel["stock_ml"] == 2073.4 and diesel["consumption_cover_days"] == 22
    print("[PASS] fixture monthly stock and cover aligned by product")
    data = run(0, body=book({("21", 3, "D"): None, ("19", 3, "C"): "0", ("19", 3, "B"): "na"}))
    assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 2
    assert data["results"][1]["stock_ml"] == 0 and data["results"][2]["consumption_cover_days"] is None
    assert data["results"][3]["consumption_cover_days"] == 104
    damaged = book({("21", 2, "A"): None})
    data = run(0, body=damaged)
    assert data["meta"]["partial"] and data["meta"]["skipped_rows"] == ["days row 2"]
    assert run(0, "--month", "2026-09", body=damaged)["results"][0]["consumption_cover_days"] is None
    for tab, unit in (("19", "ML"), ("21", "days")):
        damaged = book({(tab, 3, "A"): None})
        older = run(0, "--month", "2026-09", "--product", "diesel", body=damaged)
        assert older["results"] == [diesel] and older["meta"]["partial"]
        assert older["meta"]["skipped_rows"] == [unit + " row 3"]
        current = run(0, "--product", "diesel", body=damaged)
        row, = current["results"]
        assert current["meta"]["partial"] and current["meta"]["skipped_count"] == 2
        assert row["stock_ml"] == (None if unit == "ML" else 2465.4)
        assert row["consumption_cover_days"] == (None if unit == "days" else 27)
    run(6, body=book({("21", 3, "A"): None, ("19", 3, "A"): None}))
    run(6, body=book({("21", 3, col): None for col in "ABCDEFGHIJK"}))
    print("[PASS] fixture zero, missing and unreadable cells")
    for args in (["--month", "2026-00"], ["--month", "2020-01"], ["--month", "2026-11"],
                 ["--product", "unknown"]):
        run(2, *args)
    for bad in (b"", book()[:-50], book(date1904="1"), book({("21", 1, "G"): "Diesel (weeks)"}),
                book({("19", 3, "A"): "46266"}), book({("21", 3, "A"): "46235"})):
        run(6, body=bad)
    run(6, today=date(2027, 2, 1))
    run(6, today=date(2026, 10, 4))
    print("[PASS] fixture stale, wrong unit, unknown filters, truncated and changed tables")
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="25")
    assert run(4, error=limited)["error"]["retry_after"] == "25"
    print("[PASS] fixture upstream failures")


if __name__ == "__main__":
    result = audit_skill(ROOT)
    print(json.dumps(result))
    if not result["ok"]:
        raise SystemExit(1)
    fixtures()
