#!/usr/bin/env python3
"""Check SDA table selection, both encodings and live aggregation."""
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli


def xlsx(records):
    values, rows = [], []
    for n, record in enumerate(records, 1):
        cells = []
        for i, v in enumerate(record):
            ref = f"{chr(65+i)}{n}"
            attr = ""
            if not v.isdecimal():
                attr = ' t="s"'
                values.append(v)
                v = str(len(values)-1)
            cells.append(f'<c r="{ref}"{attr}><v>{v}</v></c>')
        rows.append(f'<row r="{n}">' + "".join(cells) + '</row>')
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        z.writestr("xl/workbook.xml", f'<book xmlns:r="{ns}"><workbookPr/><sheets>'
                   '<sheet r:id="rId1"/></sheets></book>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="rId1" Target="worksheets/sheet1.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<sst>" + "".join(f"<si>{v}</si>" for v in values) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet><dimension ref="A1:K{len(rows)}"/><sheetData>'
                   + "".join(rows) + "</sheetData></worksheet>")
    return data.getvalue()


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "source-sample.json"
    files = json.loads(sample.read_text(encoding="utf-8"))
    day = date(2026, 9, 30)
    link = cli.ROOT + "/media/4619/download?attachment"
    page = ('<h3 id="dwelling-datasets">SDA Dwellings</h3><p>Data current as at 30 September 2026</p>'
            '<ul><li><a href="/media/4619/download?attachment">Future SDA dwellings data</a> (CSV 188KB)</li>'
            '</ul></html>')
    assert cli.release(page, "pipeline", day)[:2] == (day, link)
    for when in (date(2026, 9, 29), date(2027, 5, 1)):
        try:
            cli.release(page, "pipeline", when)
        except ValueError:
            continue
        raise AssertionError("Future or stale date accepted")

    def check(code, mode, *args, data=None, failure=None):
        if data is None:
            data = files[mode]
        if mode == "enrolled":
            s = io.StringIO()
            cli.csv.writer(s).writerows(data)
            blob = s.getvalue().encode()
        else:
            blob = xlsx(data)
        with patch.object(cli, "release", return_value=(day, link, len(blob))), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or
                             [(page.encode(), "", cli.PAGE), (blob, "", link)]):
            doc = cli.lookup([mode, *args, "--json"])
            assert doc.get("error", {}).get("code", 0) == code, doc
            return doc

    for mode, rows in files.items():
        doc = check(0, mode, "--sa3", "belconnen")
        assert doc["meta"]["dwellings"] == 13 and doc["meta"]["total"] == 3
        assert check(2, mode, "--sa4", "absent")["meta"]["dwellings"] is None
        check(6, mode, data=rows[:-1])
        check(6, mode, data=rows + [rows[1]])
        for pos in (1, 4):
            damaged = rows + [rows[-1]]
            damaged[pos] = ["", *rows[pos][1:]]
            meta = check(0, mode, data=damaged)["meta"]
            assert meta["partial"] and meta["first_skipped_rows"] == [pos + 1]
            assert meta["dwellings"] == (12 if pos == 1 else 13)
            assert meta["total"] == (2 if pos == 1 else 3)
        check(6, mode, data=[["wrong"], *rows[1:]])
        meta = check(0, mode, data=[rows[0], rows[1], *rows[1:]])["meta"]
        assert meta["partial"] and meta["skipped_count"] == 2 and meta["dwellings"] == 12
        bad = [rows[0], rows[1][:-1]+["x"], *rows[2:]]
        assert check(0, mode, data=bad)["meta"]["first_skipped_rows"] == [2]
    check(4, "enrolled", failure=cli.nzfetch.Blocked("403"))
    check(5, "enrolled", failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, "pipeline", failure=cli.nzfetch.RateLimited("429", retry_after="40"))["error"]["retry_after"] == "40"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture totals, snapshots, partial results and errors")
    for mode in ("enrolled", "pipeline"):
        doc = cli.lookup([mode])
        assert doc.get("results") and doc["meta"]["dwellings"] == sum(r["dwellings"] for r in doc["results"])
        print("[PASS] live", mode, doc["meta"]["dwellings"], "skipped", doc["meta"]["skipped_count"])
