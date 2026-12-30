#!/usr/bin/env python3
"""Offline quarterly release and Excel checks."""
import io
import json
import zipfile
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((SKILL / "tests/fixtures/sample.json").read_text(encoding="utf-8"))
CATALOGUE = (SKILL / "tests/fixtures/catalogue.html").read_text(encoding="utf-8")


def workbook(rows):
    strings = []
    content = []
    for i, row in enumerate(rows, 1):
        content.append(f'<row r="{i}">')
        for col, value in zip("ABCDEFGHIJ", row):
            ref = f'{col}{i}'
            if isinstance(value, str):
                strings.append(f"<si><t>{escape(value)}</t></si>")
                content.append(f'<c r="{ref}" t="s"><v>{len(strings)-1}</v></c>')
            else:
                content.append(f'<c r="{ref}"><v>{value}</v></c>')
        content.append("</row>")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="quarterly-list-of-venues-and-gm"/></sheets></workbook>')
        archive.writestr("xl/sharedStrings.xml", "<sst>" + "".join(strings) + "</sst>")
        archive.writestr("xl/worksheets/sheet1.xml", f'<worksheet><dimension ref="A1:J{len(rows)}"/><sheetData>'
                         + "".join(content) + "</sheetData></worksheet>")
    return stream.getvalue()


def invoke(*args, sample=SAMPLE, failure=None, year=2026, trim=0, page=CATALOGUE):
    raw = workbook(sample["rows"])
    catalogue = page.replace("94681", str(len(raw))).encode()
    with patch.object(cli, "download", side_effect=[failure or catalogue, raw[:len(raw)-trim]]) as fetch, \
            patch.object(cli.time, "sleep"), patch.object(cli.nztime, "now", return_value=datetime(year, 12, 23)):
        result = cli.run([*args, "--json"])
    if fetch.called:
        assert fetch.call_args_list[0].args[0] == "https://catalogue.data.govt.nz/dataset/" + cli.SLUG
    if fetch.call_count > 1:
        assert fetch.call_args_list[1].args[0].endswith("september-2026.xlsx")
    return result


def fixtures():
    out = invoke("--area", "sample district", "--limit", "1")
    info = out["meta"]
    assert info["total"] == 2 and info["machines_in_matches"] == 8 and info["next_offset"] == 1
    assert info["partial"] and not info["paging_complete"] and info["latest_data"] == "2026-09-30"
    assert out["results"][0]["machines"] == 0 and out["results"][0]["address"] == "1 Sample Road Sampletown"
    assert out["results"][0]["jackpots"] == 1
    assert info["skipped_count"] == 0
    out = invoke("--offset", "1")
    assert out["meta"]["paging_complete"] and out["meta"]["partial"] and out["meta"]["next_offset"] is None
    assert out["results"][0]["licence_number"] == "GM00001"
    assert invoke("--venue", "ple B")["meta"]["total"] == 1


def area_and_skips():
    sample = deepcopy(SAMPLE)
    sample["rows"][1][7] = "Auckland Council - Mangere - Otahuhu"
    sample["rows"][2][7] = "Auckland Council - Howick"
    for area in ("Auckland", "auckland council"):
        assert invoke("--area", area, sample=sample)["meta"]["total"] == 2
    assert invoke("--area", "Auckland Council – Māngere–Ōtāhuhu", sample=sample)["meta"]["total"] == 1
    assert invoke("--area", "Auckland", "--venue", "Example B", sample=sample)["meta"]["total"] == 1
    for col, value in [(8, ""), (8, -1), (9, "bad"), (4, "bad"), (0, "")]:
        data = deepcopy(SAMPLE)
        data["rows"][1][col] = value
        out = invoke(sample=data)
        info = out["meta"]
        assert info["partial"] and info["skipped_count"] == 1 and info["workbook_venues"] == 2
        assert info["skipped"][0]["name"] == "Example A"
        assert info["total"] == 1 and info["machines_in_matches"] == 8
        assert out["results"][0]["venue"] == "Example B"
        assert invoke("--venue", "Example A", sample=data)["error"]["code"] == 6
    data = deepcopy(SAMPLE)
    data["rows"].append(data["rows"][1])
    assert invoke(sample=data)["meta"]["skipped_count"] == 2
    for index in (1, 3):
        data = deepcopy(SAMPLE)
        data["rows"].append(data["rows"][1].copy())
        data["rows"][index][9] = "bad"
        out = invoke(sample=data)
        assert [r["venue"] for r in out["results"]] == ["Example B"]
        assert out["meta"]["skipped_count"] == 2
        assert invoke("--venue", "Example A", sample=data)["error"]["code"] == 6
    sample["rows"][1][7] = "Auckland Council"
    assert invoke("--area", "Auckland Council", sample=sample)["meta"]["total"] == 2


def hostile():
    swapped = CATALOGUE.replace("September", "TEMP", 1).replace("June", "September", 1).replace("TEMP", "June")
    assert invoke(page=swapped)["error"]["code"] == 6
    assert invoke(page=CATALOGUE.replace("</html>", "<a rel='next'>Next</a></html>"))["error"]["code"] == 6
    index = deepcopy(SAMPLE)
    index["rows"] = index["rows"][:1]
    assert invoke(sample=index)["error"]["code"] == 6
    for flags in (["--area", "Sample"], ["--venue", "unknown"], ["--limit", "0"], ["--offset", "2"]):
        assert invoke(*flags)["error"]["code"] == 2
    for i, j, value in [(0, 8, "Revenue"), (2, 4, 70001)]:
        data = deepcopy(SAMPLE)
        data["rows"][i][j] = value
        assert invoke(sample=data)["error"]["code"] == 6
    for before, after in (("September", "October"), ("https://catalogue", "https://other"),
                          ("Department of Internal Affairs", "Other"), ('"XLSX"', 'null'),
                          ('class="resource-item"', 'class="other"'), ('href=', 'missing='),
                          ('</html>', ''), ('</html>', 'Load more</html>'),
                          ('schema:distribution', 'unknown'), ('@graph', 'unknown')):
        assert invoke(page=CATALOGUE.replace(before, after, 1))["error"]["code"] == 6
    assert invoke(page="<html>Service unavailable</html>")["error"]["code"] == 6
    assert "185 days" in str(invoke(year=2027))
    for bad in (invoke(year=2025), invoke(trim=25)):
        assert bad["error"]["code"] == 6 and bad["results"] == []
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        failure = invoke(failure=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert failure["error"]["retry_after"] == "45"


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/")):
        assert cli.download(url, allowed_hosts={cli.HOST}, timeout=15) == b'{}'
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', "", url + "/other")):
        error = cli.run([])["error"]
        assert error["code"] == 6 and "Redirect" in error["message"]


if __name__ == "__main__":
    check_redirects()
    assert not cli.age_warning(185)
    assert "The quarterly list is over 185 days old" in cli.age_warning(186)
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    fixtures()
    area_and_skips()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
