#!/usr/bin/env python3
"""Exercise real cell values in a miniature workbook and one live month."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def workbook(sample, change=None, banner=False):
    ns = cli.NS[1:-1]
    buf = io.BytesIO()
    labels = sample["strings"] + (sample["banner"] if banner else [])
    strings = "".join(f"<si><t>{s}</t></si>" for s in labels)
    header = 4 if banner else 1
    sheet = f'<worksheet xmlns="{ns}"><dimension ref="A1:H{header + 2}"/><sheetData>'
    if banner:
        for i in (1, 2):
            index = len(sample["strings"]) + i - 1
            sheet += f'<row r="{i}"><c r="A{i}" t="s"><v>{index}</v></c></row>'
    for i, row in enumerate(sample["rows"], header):
        sheet += f'<row r="{i}">'
        for column, value in zip("ABCDEFGH", row):
            kind = "s" if i == header or column in "ABCEF" else "n"
            sheet += f'<c r="{column}{i}" t="{kind}"><v>{value}</v></c>'
        sheet += "</row>"
    sheet += "</sheetData></worksheet>"
    if change:
        sheet = sheet.replace(*change)
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("xl/workbook.xml", f'<workbook xmlns="{ns}"/>')
        archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{ns}">{strings}</sst>')
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    query = ["2026-11", "2161"]
    package = dict(name="fuel-check", license_id="cc-by-sa", resources=[sample])
    body = json.dumps(dict(success=True, result=package)).encode()
    for final, expected in ((cli.CATALOGUE.replace("www.", ""), 2), (cli.CATALOGUE.split("?")[0], 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "", final)):
            assert run("2026-10", "2161")[0] == expected
    with patch.object(cli, "fetch_catalogue") as catalogue, patch.object(cli.nzfetch, "fetch_bytes") as download:
        def reply(body, **metadata):
            item = dict(sample, size=len(body), **metadata)
            package = dict(name="fuel-check", license_id="cc-by-sa", resources=[item])
            catalogue.return_value = dict(success=True, result=package)
            download.return_value = (body, "", sample["url"])

        assert run(*query, "--fuel", "xyz")[0] == 2
        assert run("2026-14", "2161")[0] == 2
        catalogue.assert_not_called()
        reply(workbook(sample))
        code, data = run(*query)
        assert code == 0 and data["meta"]["workbook_updates"] == 2
        assert data["meta"]["latest_data"] == "2026-11-01T02:29:18"
        assert data["results"][0]["cents_per_litre"] == 224.5
        download.return_value = (workbook(sample), "", sample["url"].replace("nov2026", "oct2026"))
        assert run(*query)[0] == 6
        reply(workbook(sample))
        assert run(*query, "--fuel", "e10")[1]["results"][0]["cents_per_litre"] == 222.5
        assert run("2026-11", "9999")[0] == 2
        assert run("2026-10", "2161")[0] == 2
        for index, value in ((7, 0), (7, ""), (7, "bad"), (6, "inf"), (6, 46326),
                             (0, 999), (3, ""), (5, "")):
            rows = [row.copy() for row in sample["rows"]]
            rows[2][5] = 12  # A second U91 update with one unreadable cell.
            rows[2][index] = value
            reply(workbook(dict(sample, rows=rows)))
            code, mixed = run(*query)
            assert code == 0 and mixed["results"] == data["results"], mixed
            meta = mixed["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped_rows"] == [3]
            assert meta["workbook_updates"] == 2 and meta["returned"] == 1 and meta["paging_complete"]
        assert not data["meta"]["partial"] and data["meta"]["skipped_rows"] == []
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main(query) == 0
        assert "Partial" in output.getvalue() and "224.5" in output.getvalue()
        for label in ("", "excel (xlsx)", "excel (.xlsx)", "excel-xlsx"):
            reply(workbook(sample), format=label)
            code, result = run(*query)
            assert code == 0 and result["results"] == data["results"], repr(label)
        download.reset_mock()
        reply(workbook(sample), format="CSV")
        assert run(*query)[0] == 2
        reply(workbook(sample), format="", url=sample["url"].replace(".xlsx", ".csv"))
        assert run(*query)[0] == 2
        reply(workbook(sample), format="", url="https://example.org/data/dataset/file.xlsx")
        assert run(*query)[0] == 6
        download.assert_not_called()
        for change in (("H3", "H4"), ("46327", "46326"), ("224.5", "nan"), ("D2", "E2"),
                       ("<v>0</v>", "<v>2</v>")):
            reply(workbook(sample, change))
            assert run(*query)[0] == 6
        reply(workbook(sample, banner=True))
        code, banner_data = run(*query)
        assert not code and banner_data["results"] == data["results"]
        assert banner_data["meta"]["workbook_updates"] == 2
        for change in (('r="5"', 'r="6"'), ('r="D4"', 'r="E4"'), ("H6", "H7"),
                       ("<v>0</v>", "<v>2</v>"), ('r="A2"', 'r="B2"')):
            reply(workbook(sample, change, banner=True))
            assert run(*query)[0] == 6
        reply(b"invalid")
        assert run(*query)[0] == 6
        download.return_value = (b"", "", sample["url"])
        assert run(*query)[0] == 6
        download.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "15"
        catalogue.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(*query)[0] == 4
        catalogue.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


def main():
    fixtures()
    print("[PASS] fixture cell values, dates, selection and failures")
    code, data = run("2026-10", "2077", "--fuel", "PDL")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["postcode"] == "2077" and r["fuel_code"] == "PDL"
                                   for r in data["results"])
    print("[PASS] live 2077 PDL updates", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
