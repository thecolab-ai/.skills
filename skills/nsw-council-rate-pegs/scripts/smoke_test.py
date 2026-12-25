#!/usr/bin/env python3
"""Check NSW rate peg workbooks."""
import io
import json
from contextlib import redirect_stdout
import zipfile
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://" + cli.HOST)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def archive(year, sample, skip=None):
    title, header, first, columns, _ = cli.LAYOUT[year]
    stop = first + len(sample) - 2
    table = [f'<worksheet><dimension ref="B2:{columns[-1]}{stop}"/><sheetData>']
    strings = []
    for index, row in zip([title, header, *range(first, stop)], sample):
        if index == skip:
            continue
        table.append(f'<row r="{index}">')
        for col, value in row.items():
            kind = "n"
            if index < first or col == "B":
                kind = "s"
                strings.append(f"<si><t>{value}</t></si>")
                value = len(strings) - 1
            table.append(f'<c r="{col}{index}" t="{kind}"><v>{value}</v></c>')
        table.append("</row>")
    table.append(f'<row r="{stop}"/></sheetData></worksheet>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="2026-27 Rate Pegs"/></sheets></workbook>')
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", "".join(table))
    return out.getvalue()


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for args in ((), ("--year", "2024-25"), ("--year", "2026-27", "--council", " "),
                     ("--year", "2027-28", "--page", "2")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for year, rows in sample.items():
            args = ["--year", year]
            url = cli.FILE + year + ".XLSX"
            fetch.return_value = (archive(year, rows), "", url)
            code, data = run(*args)
            assert code == 0 and data["meta"]["council_count"] == 2 and data["meta"]["paging_finished"]
            assert data["results"][1]["population_factor_percent"] == 0
            assert data["meta"]["financial_year"] == year
            code, data = run(*args, "--council", "alb")
            assert code == 0 and data["meta"]["total_count"] == 1
            assert data["results"][0]["final_peg_percent"] == (3.6 if year == "2026-27" else 4.3)
            assert run(*args, "--council", "not a council")[0] == 2
            col = cli.LAYOUT[year][3][-1]
            for bad in (b"", b"truncated", archive(year, rows[:2]),
                        archive(year, rows, cli.LAYOUT[year][2]), archive(year, rows + rows[-1:]),
                        archive(year, [dict(B="Wrong year"), *rows[1:]]),
                        archive(year, [rows[0], dict(rows[1], **{col: "Wrong"}), *rows[2:]]),
                        archive(year, [*rows[:-1], dict(rows[-1], **{col: "0.092"})])):
                fetch.return_value = (bad, "", url)
                assert run(*args)[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad data"), 6)):
            fetch.side_effect = error
            assert run(*args)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*args)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture both layouts, zero, percent units and changed data")
    code, data = run("--year", "2027-28")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return
    assert code == 0 and len(data["results"]) == data["meta"]["council_count"]
    assert any(r["council"] == "Sydney" for r in data["results"])
    print("[PASS] live complete council table")


if __name__ == "__main__":
    main()
