#!/usr/bin/env python3
"""Exercise ACT workbook parsing using two published months."""
import io
import json
import zipfile
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 23)


def sample_book(error_cell=None):
    raw = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    district = deepcopy(raw[:20])
    district[0][0] = "Table 2: Test - Offences and other activities"
    raw[20][0] = raw[20][0].replace("10:", "3:")
    for i in range(5, 19):
        for j in (1, 2):
            district[i][j] = str(int(raw[i][j]) - int(raw[i+20][j]))
    strings, rows = [], []
    for n, row in enumerate(raw[:20] + district + raw[20:], 1):
        cols = "BC" if n % 20 == 5 else "ABC"
        cells = []
        for col, value in zip(cols, row):
            if f"{col}{n}" == error_cell:
                cells.append(f'<c r="{error_cell}" t="e"><v>#N/A</v></c>')
            elif value.isdecimal():
                cells.append(f'<c r="{col}{n}"><v>{value}</v></c>')
            else:
                cells.append(f'<c r="{col}{n}" t="s"><v>{len(strings)}</v></c>')
                strings.append(f"<si><t>{escape(value)}</t></si>")
        rows.append(f'<row r="{n}">' + "".join(cells) + "</row>")
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Offence Statistics"/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", "<sheet>" + "".join(rows) + "</sheet>")
    return blob.getvalue()


def fixtures():
    rows = cli.sheet(sample_book())
    [act], meta = cli.parse(rows, TODAY, "act", None)
    assert act["published_total"] == 2748 and act["counts"]["Assault"] == 249
    assert act["counts"]["Road Fatality"] == 0 and meta["month"] == "2026-11"
    [other], info = cli.parse(rows, date(2027, 5, 1), "Other–Áreas", "2026-10")
    assert "62 days" in info["note"]
    assert other["published_total"] == 77 and other["counts"]["Burglary"] == 2
    for area, month in (("bad", None), ("ACT", "2027-01")):
        try:
            cli.parse(rows, TODAY, area, month)
        except cli.InputError:
            continue
        raise AssertionError("Invalid query accepted")
    for pos, col, bad in [(2, "B", "Date"), (3, "C", "NOV26"), (17, "B", "0"), (4, "A", "Homicide")]:
        broken = deepcopy(rows)
        broken[pos][col] = bad
        try:
            cli.parse(broken, TODAY, "ACT", None)
        except ValueError:
            continue
        raise AssertionError("Invalid table accepted")
    changed = deepcopy(rows)
    changed[4]["B"], changed[5]["B"] = "248", "125"
    gap = deepcopy(rows)
    for i in (3, 21, 39):
        gap[i]["C"] = "SEP26"
    for table, today in ((gap, TODAY), (rows[:-1], TODAY), (changed, TODAY)):
        try:
            cli.parse(table, today, "ACT", None)
        except (ValueError, IndexError):
            continue
        raise AssertionError("Truncated or misallocated data accepted")
    page = '<a href="https://police.act.gov.au/__data/assets/excel_doc/1/a.xlsx">Download monthly data</a>'
    url = cli.download(page)
    for final, success in ((url + "?v=2", True), (url.replace("a.xlsx", "b.xlsx"), False)):
        reply = sample_book(), "application/octet-stream", final
        with (patch.object(cli.nzfetch, "fetch_text", return_value=page),
              patch.object(cli.nzfetch, "fetch_bytes", return_value=reply),
              patch.object(cli, "datetime", wraps=cli.datetime) as clock):
            clock.now.return_value = datetime(2026, 12, 23)
            result = cli.lookup(["--json", "--month", "2026–11"])
            if success:
                assert result["results"][0]["published_total"] == 2748
            else:
                assert result["error"]["code"] == 6 and not result["results"]
    for failure, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="15"), 4), ((b"invalid", "text/html", url), 6)):
        with patch.object(cli.nzfetch, "fetch_text", return_value=page), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[failure]):
            result = cli.lookup(["--json"])
            assert result["error"]["code"] == code and not result["results"]
    assert cli.lookup(["--page", "2"])["error"]["code"] == 2
    assert cli.lookup(["--area", " "])["error"]["code"] == 2
    assert cli.lookup(["--area", " ’ "])["error"]["code"] == 2


def partial_counts():
    rows = cli.sheet(sample_book())
    # Missing ACT assault and district burglary must not conceal a
    # contradiction between the known categories and the two totals.
    for delta in (0, 1, -1):
        broken = deepcopy(rows)
        del broken[4]["B"]
        del broken[23]["B"]
        broken[22]["B"] = str(int(broken[22]["B"]) + delta)
        if delta == 0:
            [row], meta = cli.parse(broken, TODAY, "Test", None)
            assert meta["skipped_count"] == 2 and "Burglary" not in row["counts"]
            continue
        try:
            cli.parse(broken, TODAY, "Test", None)
        except ValueError:
            continue
        raise AssertionError("Impossible partial area breakdown accepted")
    del rows[22]["C"]
    [row], meta = cli.parse(rows, TODAY, "ACT", None)
    assert not meta["partial"] and row["counts"]["Assault"] == 249
    [row], meta = cli.parse(rows, TODAY, "ACT", "2026-10")
    assert meta["skipped"] == ["Test | 2026-10 | Assault"] and row["counts"]["Assault"] == 275
    for pos, value in ((5, ""), (6, "-1")):
        broken = deepcopy(rows)
        broken[pos]["B"] = value
        [row], meta = cli.parse(broken, TODAY, "ACT", None)
        assert meta["partial"] and meta["skipped_count"] == 1 and rows[pos]["A"] in meta["skipped"][0]
        assert rows[pos]["A"] not in row["counts"] and row["published_total"] == 2748
        assert row["counts"]["Assault"] == 249 and "omitted" in meta["note"]
    broken = cli.sheet(sample_book("B6"))
    [row], meta = cli.parse(broken, TODAY, "ACT", None)
    assert "Assault" not in row["counts"] and meta["skipped"] == ["ACT | 2026-11 | Assault"]
    for total in ("2749", "2"):
        broken[17]["B"] = total
        try:
            cli.parse(broken, TODAY, "ACT", None)
        except ValueError:
            continue
        raise AssertionError("Inconsistent totals accepted on partial data")


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
        partial_counts()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
