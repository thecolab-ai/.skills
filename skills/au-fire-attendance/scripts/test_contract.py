#!/usr/bin/env python3
"""Check incident scope, missing counts and annual table integrity offline."""
from datetime import date
import io
import json
import zipfile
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


def excel_errors():
    body = io.BytesIO()
    with zipfile.ZipFile(body, "w") as z:
        z.writestr("xl/workbook.xml", '<book xmlns:r="rid"><sheet name="Table 9A.6" r:id="1"/></book>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="1" Target="sheet.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<strings/>")
        z.writestr("xl/sheet.xml", '<data><row><c r="M1" t="e"><v>#N/A</v></c>'
                                  '<c r="N1"><v>5</v></c><c r="O1"><v/></c></row></data>')
    assert cli.worksheet(body.getvalue()) == [{"M": "#N/A", "N": "5"}]


def fixtures():
    excel_errors()
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    rows = sample[:2]
    for year in range(2024, 2014, -1):
        rows += [{"A": f"{year}-{year-1999:02d}"}] + sample[3:25]
    rows += sample[25:]
    data, notes = cli.parse(rows, "QLD", 2026)
    empty = rows[:2] + [r for r in rows[2:] if "A" in r]
    reject(cli.parse, empty, "QLD", 2026)
    # Omitting the same count in every year still passes a year-to-year comparison.
    reject(cli.parse, [r for r in rows if r.get("B") != "Hazardous materials"], "QLD", 2026)
    latest = data["2024-25"]
    assert latest[0]["count"] == 2496 and latest[3]["marker"] == "na" and latest[3]["count"] is None
    assert latest[15]["group"] is None
    assert latest[1]["rates"] == {"Per 100,000 people (h)": {"value": 100.2, "marker": None}}
    extra = {"D": "Per 100,000 hectares", "L": "rate", "O": "3.8999999999999999"}
    both = cli.parse(rows[:9] + [extra] + rows[9:], "QLD", 2026)[0]["2024-25"]
    assert both[1]["rates"][extra["D"]]["value"] == 3.9
    reject(cli.parse, rows[:9] + [extra, extra] + rows[9:], "QLD", 2026)
    reject(cli.parse, rows[:8] + rows[9:], "QLD", 2026)
    assert latest[3]["group"] == "Landscape fires (bush and grass)"
    assert latest[14]["count"] == 0 and latest[15]["count"] == 89127
    assert "incomplete" in notes["(d)"] and "industrial action" in notes["(d)"]
    for bad in ([], rows[:-1], rows[:5] + rows[6:], rows[:2] + rows[25:],
                [rows[0], rows[1] | {"O": "Vic"}] + rows[2:], rows[:4] + [rows[4] | {"L": "km"}] + rows[5:]):
        reject(cli.parse, bad, "QLD", 2026)
    page = ('PART D, SECTION 9: RELEASED ON 3 FEBRUARY 2026</p> '
            'href="https://assets.pc.gov.au/2026-01/rogs-2026-partd-section9-emergency-services-data-tables_0.xlsx"')
    reject(cli.release, page, date(2026, 2, 1))
    assert cli.release(page, date(2028, 2, 1))[2]
    release = cli.release(page, date(2026, 12, 23))
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.FetchError("down")) as fetch:
        assert cli.lookup(["NT", "--year", "2023-25"])["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.lookup(["NT", "--year", "2023-24"])["error"]["code"] == 5
    landing = (page.encode(), "text/html", cli.URL)
    workbook = (b"", "application/zip", release[1])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*landing[:2], cli.URL + "moved")):
        assert cli.lookup(["NT"])["error"]["code"] == 6
    moved = (*workbook[:2], release[1] + "?new")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, moved]), patch.object(cli, "worksheet") as read:
        assert cli.lookup(["NT"])["error"]["code"] == 6 and not read.called
    with patch.object(cli, "release", return_value=release):
        for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                          (cli.nzfetch.RateLimited("429", retry_after="15"), 4), ((b"invalid", *workbook[1:]), 6)):
            with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, exc]):
                assert cli.lookup(["AU"])["error"]["code"] == code
        def fetch(url, **kw):
            return landing if url == cli.URL else workbook

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), patch.object(cli, "worksheet", return_value=rows):
            for argv in (["QLD", "--year", "2005-06"], ["unknown"], ["AU", "--page", "2"]):
                assert cli.lookup(argv)["error"]["code"] == 2
            info = cli.lookup(["“Quēensland”", "--year", "2024–25"])["meta"]
            assert info["unknown_counts"] == 1 and not info["skipped_count"] and info["state"] == "QLD"
            assert cli.lookup(["VIC", "--year", "2022/2023"])["meta"]["financial_year"] == "2022-23"
            assert cli.lookup(["VIC", "--year", "2022/2024"])["error"]["code"] == 2
            rows[4] = rows[4] | {"O": "#VALUE!"}
            rows[8] = rows[8] | {"O": "bad"}
            altered = cli.lookup(["QLD"])
            assert altered["results"][0]["marker"] == "#VALUE!" and altered["results"][1]["count"] == 5628
            assert altered["meta"]["partial"] and altered["meta"]["skipped_count"] == 2
            assert altered["meta"]["skipped"] == ["Structure fires (g)", "Landscape fires (bush and grass) | Per 100,000 people (h)"]


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
