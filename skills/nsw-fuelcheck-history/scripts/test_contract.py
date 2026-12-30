#!/usr/bin/env python3
"""Offline repository and FuelCheck contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_results():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    from smoke_test import workbook
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    sample["rows"] = sample["rows"][:1]
    body = workbook(sample, ("A1:H3", "A1:H1"))
    package = dict(name="fuel-check", license_id="cc-by-sa", resources=[dict(sample, size=len(body))])
    catalogue = dict(success=True, result=package)
    for data in (body, workbook(sample)):
        package["resources"][0]["size"] = len(data)
        with patch.object(cli, "fetch_catalogue", return_value=catalogue), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, "", sample["url"])), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["2026-11", "2161", "--json"]) == 6

    from smoke_test import run
    package["resources"] = []
    for final in (cli.CATALOGUE, cli.CATALOGUE.split("?")[0]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(catalogue).encode(), "", final)):
            assert run("2026-11", "2161")[0] == 6


def check_monthly_formats():
    import cli
    from unittest.mock import patch
    from smoke_test import workbook, run

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def lookup(content, label="CSV", fuel="b20", name=sample["name"]):
        url = sample["url"].replace(".xlsx", "." + label.lower())
        item = dict(name=name, format=label, url=url, size=len(content))
        package = dict(name="fuel-check", license_id="cc-by-sa", resources=[item])
        with patch.object(cli, "fetch_catalogue", return_value=dict(success=True, result=package)), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(content, "", url)):
            return run("2026-11", "2161", "--fuel", fuel)

    header = ",".join(cli.HEADER) + "\r\n"
    line = 'Example,"1 Road, Town",Town,2161,Example,B20,2026-11-12 13:15:00,189.5'
    raw = header + line + "\r\nshort,row\r\n" + line.replace("11-12", "11-01")
    code, data = lookup(raw.encode("utf-8-sig"))
    assert not code and data["meta"]["file_format"] == "CSV"
    assert data["meta"]["skipped_rows"] == [3] and data["meta"]["workbook_updates"] == 3
    assert data["results"][0]["price_updated"] == "2026-11-01T13:15:00"
    assert data["results"][1]["address"] == "1 Road, Town" and data["results"][1]["fuel_code"] == "B20"
    # Python's float accepts underscores as digit separators. The CSV does not.
    code, data = lookup((header + line + "\n" + line.replace("189.5", "1_89.5")).encode())
    assert not code and data["meta"]["skipped_rows"] == [3] and len(data["results"]) == 1
    for bad in (header, "unavailable", raw.replace("Address", "Link"),
                header + line.replace("11-12", "10-12"), header + '"truncated'):
        assert lookup(bad.encode())[0] == 6

    for change in (('r="B3"', 'r="C3"'), ('<c r="B3" t="s"><v>9</v></c>', '')):
        code, data = lookup(workbook(sample, change), "XLSX", "U91")
        assert not code and data["meta"]["skipped_rows"] == [3] and len(data["results"]) == 1

    # Legacy report with text clock times and a vertically merged postcode.
    sample["banner"][0] = "Price History Checks"
    sample["rows"][1][6] = "1/11/2026 12:03:29 AM"
    sample["rows"][2][6] = "1/11/2026 1:15:00 PM"
    sample["rows"][2][3] = ""
    for ref, expected in (("D5:D6", 0), ("A5:D6", 6), ("D5:D9", 6), ("", 6)):
        merge = f'<mergeCells><mergeCell ref="{ref}"/></mergeCells>' if ref else ""
        body = workbook(sample, ("</sheetData>", "</sheetData>" + merge), banner=True)
        code, data = lookup(body, "XLSX", "E10", "Service Station & Price History Nov 2026.xlsx")
        assert code == expected
        if not code:
            assert data["results"][0]["price_updated"] == "2026-11-01T13:15:00"
            assert data["meta"]["file_format"] == "XLSX" and not data["meta"]["partial"]
    # August 2019 merges the timestamp as well as the fuel across two price rows.
    sample["rows"][2][5:7] = ["", ""]
    merges = ('<mergeCells><mergeCell ref="D5:D6"/><mergeCell ref="F5:F6"/>'
              '<mergeCell ref="G5:G6"/></mergeCells>')
    body = workbook(sample, ("</sheetData>", "</sheetData>" + merges), banner=True)
    code, data = lookup(body, "XLSX", "U91")
    assert not code and [r["cents_per_litre"] for r in data["results"]] == [224.5, 222.5]
    assert all(r["price_updated"] == "2026-11-01T00:03:29" for r in data["results"])
    sample["rows"][2][6] = "2/11/2026 1:15:00 PM"
    body = workbook(sample, ("</sheetData>", "</sheetData>" + merges), banner=True)
    assert lookup(body, "XLSX", "U91")[0] == 6
    sample["rows"][2] = [""] * 8
    footer = '<mergeCells><mergeCell ref="A6:H6"/></mergeCells>'
    body = workbook(sample, ("</sheetData>", "</sheetData>" + footer), banner=True)
    code, data = lookup(body, "XLSX", "U91")
    assert not code and data["meta"]["workbook_updates"] == 1
    assert data["results"][0]["price_updated"] == "2026-11-01T00:03:29"


if __name__ == "__main__":
    check_empty_results()
    check_monthly_formats()
    result = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
