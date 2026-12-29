#!/usr/bin/env python3
"""Check reporting years, counts, joins and missing records offline."""
from datetime import date, datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def reject(func, *args):
    try:
        func(*args)
    except ValueError:
        return
    raise AssertionError("Unexpected data accepted")


def damaged_sheet():
    buf = cli.io.BytesIO()
    with cli.zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("xl/workbook.xml", '<book><sheet/><sheet name="police_enforcement_2025"/></book>')
        archive.writestr("xl/sharedStrings.xml", "<strings/>")
        archive.writestr("xl/worksheets/sheet2.xml", """
            <worksheet><dimension ref="A1:A3"/>
            <row><c r="A1"><v>1</v></c></row>
            <row><c r="B2"><v>2</v></c></row>
            <row><c r="A3"><v>3</v></c></row></worksheet>""")
    assert cli.sheet(buf.getvalue(), 2025) == [["1"], [], ["3"]]


def fixtures():
    damaged_sheet()
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    page = "Release date: 18 Dec 2026 Reference period: 2025 to 2025 " + " ".join(
        f'href="/sites/default/files/documents/police_enforcement_2025_{k}_annual_0.xlsx"' for k in sample)
    now = date(2026, 12, 23)
    assert cli.release(page, now)[0] == "2026-12-18"
    reject(cli.release, page, date(2026, 1, 1))
    reject(cli.release, page[:-10], now)
    for key, rows in sample.items():
        for bad in ([], rows[:1], rows + rows[1:], [rows[0][:-1]] + rows[1:]):
            reject(cli.collect, bad, key, [2025])
        values, skipped = cli.collect(rows + [["bad"], ["2025", "ZZ", *rows[1][2:]]], key, [2025])
        assert len(values) == len(rows) - 1 and len(skipped) == 2 and "ZZ" in skipped[1]
        values, skipped = cli.collect(rows + [rows[1]], key, [2025])
        assert len(skipped) == 2 and (2025, *rows[1][1:3]) not in values
        assert len(values) == len(rows) - 2
    # A row address alone is not evidence that an annual series survived.
    key = "alcohol_drug_tests"
    rows = sample[key]
    reject(cli.collect, rows[:-1] + [rows[-1][:-1] + ["?"]], key, [2025])
    reject(cli.collect, rows + [rows[-1]], key, [2025])
    table = ("<table><tr><th>Year</th><th>{}</th><th>{}</th></tr>"
             "<tr><th>2024</th><td>12</td><td>1.0</td></tr>"
             "<tr><th><strong>2025</strong></th><td>{}</td><td>1.0</td></tr></table>")
    breath = table.format("Random breath tests conducted", "Positive RBT result (%)", "1,023")
    drug = table.format("Roadside drug tests conducted", "Positive roadside drug result (%)", "210")
    for bad in (drug + drug, drug.replace("210", "2,10"), drug.replace("2025", "2023"), "<!--" + drug + "-->",
                drug.replace("210", "<del>123</del>456"), drug.replace("210", "<s>210</s>"),
                drug.replace("210", "210<br>50")):
        skipped = []
        values = cli.national_counts(breath + bad, 2025, skipped)
        assert values["drug_tests_conducted"] is None and len(skipped) == 1
        assert values["breath_tests_conducted"] == 1023
    page += breath + drug
    index = (page.encode(), "", cli.URL)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, (b"data", "", cli.URL)]), \
            patch.object(cli, "sheet") as sheet:
        assert cli.lookup([])["error"]["code"] == 6
        sheet.assert_not_called()
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, \
            patch.object(cli, "read", return_value=page.encode()) as read:
        clock.now.return_value = datetime(2028, 12, 23)
        for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                          (cli.nzfetch.RateLimited("429", retry_after="15"), 4), (b"invalid", 6)):
            read.side_effect = [page.encode(), exc]
            assert cli.lookup([])["error"]["code"] == code
        read.side_effect = None
        for argv in (["--year", "2007"], ["--state", "bogus"], ["--page", "2"]):
            assert cli.lookup(argv)["error"]["code"] == 2
        with patch.object(cli, "sheet", side_effect=list(sample.values())):
            data = cli.lookup([])
            assert data["meta"]["national"] == dict(year=2025, breath_tests_conducted=1023, drug_tests_conducted=210)
            assert data["meta"]["skipped_count"] == 0
            assert "550 days" in data["meta"]["warning"]
            act, _, nt = data["results"][:3]
            assert data["meta"]["partial"] and act["positive_breath_tests"] == 0 and not act["unknown"]
            assert nt["positive_drug_tests"] == 1 and nt["unknown"] == ["drug_tests_conducted"]
        rows = sample["positive_drug_tests"]
        damaged = [rows[0], rows[1][:-1] + ["?"], rows[2], rows[2][:3] + ["No", "10"]]
        with patch.object(cli, "sheet", side_effect=list(sample.values())[:2] + [damaged]):
            data = cli.lookup(["--state", "“Āustralian Capital–Territory”"])
            assert "national" not in data["meta"] and data["meta"]["skipped_count"] == 2
            assert data["meta"]["partial"] and "row 2 (2025 ACT" in data["meta"]["skipped"][0]
            row, = data["results"]
            assert row["state"] == "ACT" and row["unknown"] == ["positive_drug_tests"]
            assert row["positive_breath_tests"] == 0


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
