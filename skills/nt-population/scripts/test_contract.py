#!/usr/bin/env python3
"""Check both NT population layouts, completeness and estimate status offline."""
from datetime import datetime
import io
from contextlib import redirect_stdout, redirect_stderr
import json
from pathlib import Path
from unittest.mock import patch
import zipfile

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
LINK = "https://data.nt.gov.au/dataset/1/resource/2/download/pop.xlsx"


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 24, tzinfo=tz)


def workbook(series, change=None, cut=False, odd_ref=False):
    data = json.loads((SKILL / "tests/fixtures/source-sample.json").read_text())["rows"]
    if series == "districts":
        data[0][4:6] = ["Indigenous status", "District"]
        for i, row in enumerate(data[1:]):
            row[3], row[5] = "00-", f"District {chr(65+i)}"
    if change:
        change(data)
    xml = f'<worksheet><dimension ref="A1:G{len(data)}"/><sheetData>'
    for i, row in enumerate(data[:-1] if cut else data, 1):
        xml += f'<row r="{i}">'
        for key, value in zip("ABCDEFG", row):
            ref = key + str(i)
            if value is None:
                continue
            if key in "AG" and i > 1:
                xml += f'<c r="{ref}"><v>{value}</v></c>'
            else:
                xml += f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
        xml += "</row>"
    if odd_ref:
        xml = xml.replace('<row r="2">', '<row r="bad">')
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Sheet1"/></sheets></workbook>')
        z.writestr("xl/worksheets/sheet1.xml", xml + "</sheetData></worksheet>")
    return out.getvalue()


def invoke(*args, series="regions", page=None, code=0, age="0-4", output=None, suffix="", extra="", **kwargs):
    title, _, licence = cli.SERIES[series]
    if page is None:
        page = (f'<html>Population estimates for {title} (2025 to 2025) {licence}'
                f'<th>Last Updated</th><td class="dataset-details">17 February 2026</td><a href="{LINK}"></a>{extra}</html>')
    final = cli.URL[series] + suffix
    portal = page if isinstance(page, Exception) else (page.encode(), "text/html", final)
    with patch.object(cli.time, "sleep") as pause, \
            patch.dict(cli.SERIES, {series: (title, 2025, licence)}), patch.object(cli, "datetime", Clock), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[portal, (workbook(series, **kwargs), "", LINK)]):
        argv = [series, "--year", "2025", "--group", "Aboriginal", "--sex", "female",
                "--age-group", age, *args]
        if output is not None:
            with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                assert cli.main(argv + output) == code
            if code == 0:
                return out.getvalue()
            assert "Cannot verify requested area" in out.getvalue() + err.getvalue()
            if output:
                assert json.loads(out.getvalue())["results"] == []
            return
        data = cli.lookup(argv)
    if code == 0:
        pause.assert_called_once_with(10)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["retrieved_at"].endswith("Z")
    return data


def checks():
    invoke(extra="<a rel = 'next'>Next</a>", code=6)
    invoke(suffix="/")
    invoke(suffix="/other", code=6)
    for flags in (["--json"], []):
        invoke("--area", "Barkly", change=lambda r: r[1].__setitem__(5, None), code=6, output=flags)
    invoke(change=lambda r: r.__delitem__(slice(1, None)), code=6)
    d = invoke()
    assert d["meta"]["workbook_url"] == LINK and d["meta"]["source_url"] == cli.URL["regions"]
    assert d["meta"]["returned"] == 2 and not d["meta"]["partial"]
    assert [r["people"] for r in d["results"]] == [276, 529]
    assert invoke("--area", "barkly")["results"][0]["revision"] == "Preliminary"
    assert invoke(series="districts")["results"][1]["area"] == "District B"
    odd = invoke(odd_ref=True)
    assert [r["area"] for r in odd["results"]] == ["Big Rivers"]
    assert odd["meta"]["skipped_count"] == 1 and "Sheet1 row 2" in odd["meta"]["skipped"][0]
    assert invoke(change=lambda r: r[1].__setitem__(6, "0"))["results"][0]["people"] == 0
    for position in (1, 2):
        duplicate = invoke(change=lambda r: r.insert(position, r[1][:6] + [None]))
        assert [r["area"] for r in duplicate["results"]] == ["Big Rivers"], duplicate
        assert "Barkly" in duplicate["meta"]["skipped"][-1]
    for change in (lambda r: r.append(r[1]), lambda r: r[1].__setitem__(6, None),
                   lambda r: r[1].__setitem__(6, "-1"), lambda r: r[1].__setitem__(1, "Other")):
        d = invoke(change=change)
        assert d["meta"]["partial"] and [r["area"] for r in d["results"]] == ["Big Rivers"]
    def older(rows):
        rows[1:] = [["2025", "Revised", "Female", band, "Aboriginal", "Barkly", "2"]
                    for band in ("65-", "70-", "75-", "80-", "85+")]
    assert invoke(change=older, age="65+")["results"][0]["people"] == 10
    for band in ("65–69", "70-74", "75-79", "80–84", "85+"):
        row, = invoke(change=older, age=band)["results"]
        assert row["people"] == 2 and row["cells_summed"] == 1
    def non_aboriginal(rows):
        for row in rows[1:]:
            row[4] = "Non-Aboriginal"
    data = invoke("--group", "Non‑Aboriginal", "--sex", "‘Fēmāle’", "--area", "Big–Rīvers",
                  age="0–4", change=non_aboriginal)
    assert data["meta"]["aboriginal_status"] == "Non-Aboriginal"
    assert data["meta"]["age_group"] == "0-4" and data["results"][0]["people"] == 529
    output = invoke(change=lambda rows: rows[1].__setitem__(6, None), output=[])
    assert "Skipped 2" in output and "Sheet1 row 2" in output and "Barkly" in output
    invoke(change=lambda rows: (older(rows), rows.pop()), age="65+", code=6)
    invoke(change=lambda rows: (older(rows), rows[1].__setitem__(1, "Final")), age="65+", code=6)
    invoke(change=lambda rows: rows[0].reverse(), code=6)
    invoke(cut=True, code=6)
    for args in (("--area", "Unknown"), ("--year", "2026"), ("--page", "2"), ("--age-group", "80+")):
        invoke(*args, code=2)
    invoke(page="<html>missing</html>", code=6)
    with patch.object(Clock, "now", return_value=datetime(2028, 3, 5)):
        assert "400 days" in invoke()["meta"]["notice"]
    invoke(page=cli.nzfetch.RateLimited("429"), code=4)
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), code=5)


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    checks()
    raise SystemExit(run_contract_test(SKILL))
