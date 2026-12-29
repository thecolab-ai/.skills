#!/usr/bin/env python3
"""Test survey questions, paired columns and release checks."""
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
        z.writestr("xl/workbook.xml", '<book xmlns:r="rid"><sheet name="Table 6A.23" r:id="1"/></book>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="1" Target="sheet.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<strings/>")
        z.writestr("xl/sheet.xml", '<data><row><c r="M1" t="e"><v>#N/A</v></c>'
                                  '<c r="N1"><v>5</v></c><c r="O1"><v/></c></row></data>')
    assert cli.worksheet(body.getvalue()) == [{"M": "#N/A", "N": "5"}]


def fixtures():
    excel_errors()
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    year, results, notes = cli.parse(sample, "NT", 2026)
    assert year == "2024-25" and len(results) == 16 and len(notes) == 5
    assert results[8]["percent"] == 24.3 and results[8]["margin_95_pp"] == 2.8
    assert results[3]["percent"] == 0 and results[3]["margin_95_pp"] is None and not results[3]["unknown"]
    assert results[12]["percent"] == 8.4 and results[12]["sample_size"] == 1946
    assert cli.parse(sample, "NSW", 2026)[1][12]["percent"] == 37.4
    bad = sample[:5] + [sample[5] | {"AA": "na", "AB": "3.25"}] + sample[6:]
    altered = cli.parse(bad, "NT", 2026)[1]
    assert altered[0]["percent"] is None and altered[0]["unknown"] == {"percent": "na", "margin_95_pp": "3.25"}
    assert altered[1:] == results[1:]
    for rows in ([], sample[:-1], sample[:5] + sample[6:], sample[:6] + sample[5:],
                 [sample[0], sample[1] | {"AA": "Vic"}] + sample[2:],
                 sample[:5] + [sample[5] | {"L": "no."}] + sample[6:]):
        reject(cli.parse, rows, "NT", 2026)
    reject(cli.parse, sample, "NT", 2027)
    page = ('PART C, SECTION 6: LATEST UPDATE 3 JUNE 2026</p> '
            'href="https://assets.pc.gov.au/2026-06/rogs-202606-partc-section6-police-services-data-tables.xlsx"')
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
                assert cli.lookup(["NT"])["error"]["code"] == code
        def fetch(url, **kw):
            return landing if url == cli.URL else workbook

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), patch.object(cli, "worksheet", return_value=sample):
            for argv in (["AU"], ["unknown"], ["NT", "--page", "2"]):
                assert cli.lookup(argv)["error"]["code"] == 2
            assert not cli.lookup(["nsw"])["meta"]["partial"]
            # Use two distinct years and a damaged sample shared by four responses.
            older = [{"A": "2023-24"}] + sample[3:34]
            older[3] = older[3] | {"M": "82.9", "N": "#N/A"}
            older[7] = older[7] | {"M": "0"}
            sample[34:34] = older
            data = cli.lookup(["“Nēw–South Wales”", "--year", "2023–24"])
            m = data["meta"]
            assert m["state"] == "NSW" and m["financial_year"] == "2023-24" and m["latest_data"] == "2024-25"
            assert m["partial"] and m["skipped_count"] == 2 and "margin_95_pp" in m["skipped"][1]
            assert m["skipped"][0].endswith("Sample size")
            assert data["results"][0]["percent"] == 82.9 and data["results"][0]["sample_size"] is None
            assert cli.lookup(["NSW"])["results"][0]["percent"] == 83.4
            assert cli.lookup(["NSW", "--year", "2023/2024"])["meta"]["financial_year"] == "2023-24"
            assert cli.lookup(["NSW", "--year", "2022-23"])["error"]["code"] == 2
            assert cli.lookup(["NSW", "--year", "2023-25"])["error"]["code"] == 2
            sample[34] = {"A": "2024-25"}
            assert cli.lookup(["NSW"])["error"]["code"] == 6
    reject(cli.parse, [r | {"M": "na"} if r.get("L") == "%" else r for r in sample[:34] + sample[66:]], "NSW", 2026)


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
