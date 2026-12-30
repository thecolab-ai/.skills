#!/usr/bin/env python3
"""Check NSW cohort headings, missing counts and annual table integrity offline."""
from datetime import date
import io
import zipfile
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def reject(fn, *args):
    try:
        fn(*args)
    except (ValueError, KeyError):
        return
    raise AssertionError("Invalid source accepted")


def fixtures():
    # One missing worksheet must leave the other indexed tables readable.
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("xl/workbook.xml", '<book xmlns:r="urn:id"><sheet name="2. Example" r:id="r2"/></book>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="r2" Target="sheet.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<sst/>")
        z.writestr("xl/sheet.xml", '<sheet><c r="AA8"><v>113</v></c><c r="AA13"><v>4</v></c>'
                   '<c r="AA14" t="s"><v>999</v></c><c r="AA18"><v>9</v></c>'
                   '<c r="AA16"><v>3</v></c><c r="AA16"><v>8</v></c></sheet>')
    # A bad shared string in a new subgroup must not erase the old total.
    tab = cli.worksheets(raw.getvalue())["2"]
    assert tab["AA8"] == "113" and tab["AA13"] == "4" and tab["AA18"] == "9"
    assert tab["AA14"] == tab["AA16"] == "unknown"
    tables = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    for cells in tables.values():
        cells.update({chr(68 + i) + "6": str(2001 + i) for i in range(23)})
    rows = [cli.cohort(tables[t], t, 2024, 2024) for t in cli.GROUPS]
    assert [r["percent"] for r in rows] == [31.6, 66.1, 25.0, 52.4]
    assert [r["reoffended"] for r in rows] == [2203, 113, 20010, 5217]
    assert all(not r["partial"] for r in rows)
    first = tables["1"]
    for change in ({"C6": "2024"}, {"B6": "Reoffended within 24 months"}, {"A7": "Male"},
                   {"AB6": "2025"}, {"B10": "Age"}, {"A186": ""}):
        reject(cli.cohort, first | change, "1", 2024, 2024)
    for change in ({"AA9": ""}, {"AA9": "na"}, {"AA9": "0.850"}):
        row = cli.cohort(first | change, "1", 2024, 2024)
        assert row["partial"] and row["percent"] is None and row["people"] == 6977
    page = ('Last updated: </span><time datetime="2026-10-23"> '
            'href="/content/dam/dcj/bocsar/documents/topic-areas/re-offending/Reoffending_in_NSW_2025.xlsx"')
    reject(cli.release, page, date(2026, 2, 1))
    assert cli.release(page, date(2028, 8, 1))
    reject(cli.release, page.replace("2025", "2024"), date(2026, 12, 23))
    reject(cli.release, "", date(2026, 12, 23))
    release = cli.release(page, date(2026, 12, 23))
    landing = (page.encode(), "text/html", cli.URL)
    canonical = cli.BASE + "/documents/topic-areas/re-offending/Reoffending_in_NSW_2025.xlsx"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.BASE)):
        assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli, "release", return_value=release):
        for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                          (cli.nzfetch.RateLimited("429", retry_after="15"), 4), ((b"invalid", "", canonical), 6)):
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, exc]):
                assert cli.lookup([])["error"]["code"] == code
        target = canonical

        def reply(url, **kw):
            return landing if url == cli.URL else (b"workbook", "", target)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), patch.object(cli, "worksheets", return_value=tables):
            for argv in (["--year", "2025"], ["--year", "unknown"], ["--page", "2"]):
                assert cli.lookup(argv)["error"]["code"] == 2
            for cells in tables.values():
                cells.update(A12="Gender", A13="Female", A16="Male", AA13="4", AA14="0.5",
                             AA15="8", AA16="3", AA17="0.3", AA18="10")
                for i in range(6):
                    cells[f"B{13+i}"] = cells[f"B{8+i%3}"]
            for gender, n in (("‘Fēmāle’", 4), ("male", 3)):
                subset = cli.lookup(["--gender", gender])
                assert len(subset["results"]) == 4 and all(r["reoffended"] == n for r in subset["results"])
                assert subset["meta"]["gender"].title() in subset["results"][0]["group"]
            # Internally consistent but larger than the entire cohort.
            with patch.dict(first, AA13="4000", AA14="0.5", AA15="8000"):
                assert cli.lookup(["--gender", "female"])["meta"]["skipped_count"] == 1
                assert cli.lookup([])["meta"]["returned"] == 4
            first["B13"] = "Total"
            subset = cli.lookup(["--gender", "female"])
            assert len(subset["results"]) == 3 and subset["meta"]["partial"]
            assert subset["meta"]["skipped_count"] == 1 and "Table 1" in subset["meta"]["skipped"][0]
            assert cli.lookup(["--gender", "unknown"])["error"]["code"] == 2
            with patch.dict(first, AA8="8000"):
                data = cli.lookup([])
                assert data["meta"]["returned"] == 3 and data["meta"]["skipped_count"] == 1
            del first["C8"]
            assert not cli.lookup([])["meta"]["partial"]
            old = cli.lookup(["--year", "2000"])
            assert old["meta"]["partial"] and old["results"][0]["reoffended"] is None
            assert old["results"][1]["reoffended"] == 406
            target = canonical.replace("2025", "2024")
            assert cli.lookup([])["error"]["code"] == 6
            target = release[1]
            for cells in tables.values():
                for field in ("AA8", "AA9", "AA10"):
                    cells.pop(field, None)
            assert cli.lookup([])["error"]["code"] == 6


if __name__ == "__main__":
    assert not cli.age_warning(550)
    assert "The release is over 550 days old" in cli.age_warning(551)
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
