#!/usr/bin/env python3
"""Verify the public link and synthetic workbook based on the register layout."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/register.html").read_text(encoding="utf-8")
HEAD = ["LEGAL_ENTITY_NAME", "PREMISES_NAME", "STREET_ADDRESS", "HEALTHNZ_DISTRICT", "HEALTHNZ_REGION"]
ARGS = ["--premises", "pharmacy"]


def workbook(old="", new="", empty=False):
    data = [HEAD, ["Sample Ltd", "Example Pharmacy", "1 Example St", "Test District", "Test Region"],
            ["Second Ltd", "Other Pharmacy", "2 Example St", "Test District", None]]
    if empty:
        data = data[:1]
    strings, rows = [], []
    for i, values in enumerate(data, 1):
        cells = []
        for col, value in zip("ABCDE", values):
            if value is None:
                cells.append(f'<c r="{col}{i}"/>')
            else:
                cells.append(f'<c r="{col}{i}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{value}</t></si>")
        rows.append(f'<row r="{i}">' + "".join(cells) + "</row>")
    columns = "".join(f'<tableColumn name="{x}"/>' for x in HEAD)
    files = {
        "docProps/core.xml": "<properties><modified>2026-11-18T21:39:07Z</modified></properties>",
        "xl/workbook.xml": "<workbook><sheets><sheet/></sheets></workbook>",
        "xl/tables/table1.xml": f'<table ref="A1:E{len(rows)}"><tableColumns>{columns}</tableColumns></table>',
        "xl/worksheets/sheet1.xml": f'<worksheet><dimension ref="A1:E{len(rows)}"/><sheetData>' + "".join(rows)
                                    + '</sheetData></worksheet>',
        "xl/sharedStrings.xml": "<sst>" + "".join(strings) + "</sst>",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for path, content in files.items():
            archive.writestr(path, content.replace(old, new))
    return out.getvalue()


def check(args=ARGS, page=PAGE, data=None, code=0, final=cli.PAGE):
    stream = io.StringIO()
    if data is None:
        data = workbook()
    reply = data if isinstance(data, Exception) else (data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", cli.FILE)
    landing = (page.encode(), "text/html", final) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, reply]), redirect_stdout(stream):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(stream.getvalue())
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    empty = workbook(empty=True)
    doc = check(data=empty)
    assert doc["results"] == [] and "No pharmacies listed" in doc["meta"]["note"]
    replies = [(PAGE.encode(), "text/html", cli.PAGE), (empty, "", cli.FILE)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()) as out:
        assert cli.main(ARGS) == 0 and "No pharmacies listed" in out.getvalue()
    check(data=workbook("PREMISES_NAME", "other", empty=True), code=6)
    check(code=6, final=cli.ROOT)
    check(final=cli.PAGE + "#register")
    check(data=workbook("A1:E1", "A1:E3", empty=True), code=6)
    m = check([*ARGS, "--limit", "1"])["meta"]
    assert m["partial"] and m["returned"] == 1 and m["rows_checked"] == m["total"] == 2
    assert m["latest_data"] == "2026-10-30" and m["workbook_modified"].startswith("2026-11-18")
    row, = check(["--address", "example", "--operator", "SECOND"])["results"]
    assert row["row"] == 3 and row["premises"] == "Other Pharmacy" and row["region"] is None
    assert row["district"] == "Test District"
    assert check(["--district", "Tēst–District"])["meta"]["total"] == 2
    assert check(["--region", "Test Region", "--district", "test"])["results"][0]["row"] == 2
    check(["--region", "test", "--operator", "second"], code=2)
    for old, new, bad in (('r="B2"', 'r="C2"', 2), ("<v>5", "<v>899", 2),
                          ("<v>6", "<f>1</f><v>6", 2), ("Second Ltd", "", 3),
                          ("<v>6</v>", "<v>6</v><v>11</v>", 2)):
        damaged = workbook(old, new)
        result = check(data=damaged)
        meta = result["meta"]
        assert meta["skipped"] == [f"row {bad}"] and meta["skipped_count"] == 1
        assert meta["partial"] and meta["rows_checked"] == 2 and meta["total"] == 1
        assert result["results"][0]["row"] == 5 - bad
        assert check(["--operator", "missing"], data=damaged, code=6)["meta"]["skipped_count"] == 1
    old = check(page=PAGE.replace("2026", "2020"))["meta"]
    assert old["over_31_days"] and "historical" in old["note"]


def hostile():
    for args in ([], ["--operator", ""], ["--address", "unmatched"], [*ARGS, "--limit", "0"],
                 [*ARGS, "--page", "2"], [*ARGS, "--address", "2", "--operator", "Sample"]):
        check(args, code=2)
    for page in ("", PAGE[:-10], PAGE.replace("2026", "2999"), PAGE.replace(".xlsx", ".csv")):
        check(page=page, code=6)
    for old, new in (("A1:E3", "A1:E4"), ("LEGAL_ENTITY_NAME", "UNKNOWN"), ("2026-11", "2999-11"),
                     ("T21:39:07Z", "Z"), ('r="B1"', 'r="C1"'), ('r="3"', 'r="3" hidden="1"')):
        check(data=workbook(old, new), code=6)
    check(data=workbook()[:-40], code=6)
    check(page=cli.nzfetch.Blocked("403"), code=4)
    check(data=cli.nzfetch.FetchError("timeout"), code=5)
    limited = check(data=cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
