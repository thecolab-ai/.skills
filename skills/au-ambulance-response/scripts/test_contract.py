#!/usr/bin/env python3
"""Check response percentiles, missing times and annual table integrity offline."""
from contextlib import redirect_stderr, redirect_stdout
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


def check_bad_cell():
    book = io.BytesIO()
    with zipfile.ZipFile(book, "w") as z:
        z.writestr("xl/workbook.xml", '<book xmlns:r="urn:r"><sheet name="Table 11A.5" r:id="t"/></book>')
        z.writestr("xl/_rels/workbook.xml.rels", '<rels><rel Id="t" Target="sheet.xml"/></rels>')
        z.writestr("xl/sharedStrings.xml", "<strings/>")
        z.writestr("xl/sheet.xml", '<sheet><row><c r="M1" t="e"><v>#N/A</v></c>'
                   '<c r="N1"><v>12.5</v></c></row></sheet>')
    assert cli.worksheet(book.getvalue()) == [{"M": "Spreadsheet error #N/A", "N": "12.5"}]


def fixtures():
    check_bad_cell()
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    rows = []
    for row in sample:
        if row.get("L") != "min.":
            rows.append(row)
        else:
            rows.extend(row | {"C": f"{y}-{y-1999:02d}"} for y in range(2024, 2014, -1))
    data, notes = cli.parse(rows, "NT", 2026)
    latest = data["2024-25"]
    assert latest[0] == dict(area="Capital city", percentile=90, minutes=49.3, marker=None)
    assert latest[-1] == dict(area="Statewide", percentile=50, minutes=16.3, marker=None)
    assert "4 February 2025" in notes["(c)"] and "not comparable" in notes["(d)"]
    unknown = cli.parse(rows[:4] + [rows[4] | {"T": "na"}] + rows[5:], "NT", 2026)[0]["2024-25"][0]
    assert unknown["minutes"] is None and unknown["marker"] == "na"
    for bad in ([], rows[:-1], rows[:5] + rows[6:], rows[:-2] + rows[-1:], rows[:5] + rows[4:],
                [rows[0], rows[1] | {"O": "Vic"}] + rows[2:], rows[:4] + [rows[4] | {"L": "s"}] + rows[5:]):
        reject(cli.parse, bad, "QLD", 2026)
    page = ('PART E, SECTION 11: RELEASED ON 5 FEBRUARY 2026</p> '
            'href="https://assets.pc.gov.au/2026-01/rogs-2026-parte-section11-ambulance-services-data-tables_0.xlsx"')
    reject(cli.release, page, date(2026, 2, 1))
    assert cli.release(page, date(2028, 2, 1))[2]
    release = cli.release(page, date(2026, 12, 23))
    with patch.object(cli, "release", return_value=release):
        check_lookup(page, rows, release[1])


def check_lookup(page, rows, link):
    report = (page.encode(), "text/html", cli.URL)
    workbook = (b"invalid", "application/octet-stream", link)
    for exc, code in ((cli.nzfetch.FetchError("down"), 5), (cli.nzfetch.Blocked("403"), 4),
                      (cli.nzfetch.RateLimited("429", retry_after="15"), 4), (workbook, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[report, exc]):
            assert cli.lookup(["NT"])["error"]["code"] == code
    for replies in ([(*report[:2], cli.URL + "other/")], [report, (*workbook[:2], link + "?other")]):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), patch.object(cli, "worksheet", return_value=rows):
            assert cli.lookup(["NT"])["error"]["code"] == 6

    def fetch(url, **kwargs):
        return report if url == cli.URL else workbook

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), patch.object(cli, "worksheet", return_value=rows):
        for argv in (["QLD", "--year", "2005-06"], ["unknown"], ["NT", "--page", "2"]):
            assert cli.lookup(argv)["error"]["code"] == 2
        assert cli.lookup(["nsw"])["meta"]["partial"]
        # A lower p90 than median invalidates that comparison only.
        with patch.dict(rows[4], T="12.5"):
            assert cli.lookup(["NT"])["error"]["code"] == 6
            assert cli.lookup(["NT", "--year", "2023-24"])["results"]
            assert cli.lookup(["VIC"])["results"]
        with patch.dict(rows[4], T="18.3"):
            assert cli.lookup(["NT"])["results"]
        rows[13]["P"] = "14.15"
        current = cli.lookup(["WA"])
        assert not current["meta"]["partial"] and current["results"][0]["minutes"] == 18.6
        older = cli.lookup(["WA", "--year", "2015-16"])
        assert older["meta"]["partial"] and older["results"][0]["minutes"] is None
        assert "precision" in older["results"][0]["marker"]
        assert all(r["minutes"] is not None for r in older["results"][1:])
        output = io.StringIO()
        with redirect_stdout(output):
            assert cli.main(["WA", "--year", "2015-16"]) == 0
        assert "Unreadable times 1" in output.getvalue()
        assert older["meta"]["skipped_count"] == 1
        assert older["meta"]["skipped"] == [dict(area="Capital city", percentile=90,
                                                reason=older["results"][0]["marker"])]
        for name, state in zip(("New South Wales", "‘Victōria’", "Queensland", "Western–Australia",
                                "South Australia", "Tasmania", "Australian Capital Territory",
                                "Northern Territory"), cli.STATES):
            result = cli.lookup([name, "--year", "2024–25"])
            assert result["meta"]["state"] == state and result["meta"]["financial_year"] == "2024-25"
            assert result["results"] == cli.lookup([state])["results"]
        for row in rows:
            if row.get("C") == "2024-25":
                row["P"] = "#VALUE!"
        broken = cli.lookup(["WA"])
        assert broken["error"]["code"] == 6 and broken["meta"]["skipped_count"] == 4
        errors = io.StringIO()
        with redirect_stderr(errors):
            assert cli.main(["WA"]) == 6
        assert errors.getvalue().count("Skipped time") == 4


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
