#!/usr/bin/env python3
"""Check BHI grouped medians and suppressed cells offline."""
import json
import io
import zipfile
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PERIOD = "Jul-Sep 2026"


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    rows = [{c: row.get(c, "") for c in "ABCDEFGHIJKLMNO"} for row in sample]
    data = cli.collect(rows, PERIOD)
    assert len(data["NSW"][1]) == 13 and data["NSW"][1][0]["value"] == 14922
    median = data["SA3_10901"][1][5]
    assert median["value"] == 7 and median["grouped"] and "Murray" in median["additional_notes"]
    suppressed = data["SA3_11602"][1][4]
    assert suppressed["value"] is None and suppressed["note_symbol"] == "<5" and suppressed["note_text"]
    # A bad value on a second CAT 1 row must not hide a missing CAT 2.
    duplicate = [rows[0], dict(rows[0], K="bad")] + rows[2:]
    for bad in (duplicate, rows[:-1], rows + [rows[0]], [dict(r, O="") for r in rows],
                [dict(r, A="Apr-Jun 2026") for r in rows]):
        try:
            cli.collect(bad, PERIOD)
        except ValueError:
            continue
        raise AssertionError("Invalid measures accepted")
    for bad in ([dict(r, M="") for r in rows], [dict(r, K="0") for r in rows]):
        area, good = cli.collect(bad, PERIOD)["SA3_11602"]
        assert len(good) == 11 and "CAT 5-9" in area["skipped"][0]
    broken = [dict(rows[0], J="Seconds")] + rows[1:]
    for bad in (dict(K=None), dict(K="bad"), dict(K=""), dict(I=None), dict(G="Unfamiliar")):
        area, good = cli.collect([dict(rows[0], **bad)] + rows[1:], PERIOD)["NSW"]
        assert len(good) == 12 and len(area["skipped"]) == 1
    with zipfile.ZipFile(io.BytesIO(), "w") as archive:
        archive.writestr("xl/worksheets/sheet6.xml", f'<worksheet xmlns="urn:sheet"><dimension ref="A1:K2"/>'
                         f'<row r="2"><c r="A2"><v>{PERIOD}</v></c><c r="K2" t="e"><v>#N/A</v></c></row></worksheet>')
        assert list(cli.rows(archive, [], 6, PERIOD)) == [{"A": PERIOD, "K": None}]
    totals = []
    for i, count, rate in ((0, "418171", "36.299999999999997"), (13, "4545", "50.7"), (25, "3836", "14.5")):
        base = dict(rows[i], H="Total", I="", K=count)
        totals.extend([base, dict(base, G="Incidents per 1,000 people", K=rate)])
    totals.append(dict(totals[0], G="Responses within 10 minutes (CAT 1)", J="%", K="69.3", N="New method"))
    partial = cli.collect(broken, PERIOD, totals)
    stats = partial["NSW"][0]["overall"]
    assert [r["value"] for r in stats] == [418171, 36.3, 69.3]
    assert stats[-1]["unit"] == "%" and stats[-1]["system_change"] == "New method"
    assert len(partial["SA3_10901"][0]["overall"]) == 2
    bad_rate = totals[:-1] + [dict(totals[-1], K="100.1")]
    assert "Overall" in cli.collect(rows, PERIOD, bad_rate)["NSW"][0]["skipped"][0]
    hidden = totals[:-1] + [dict(totals[-1], K="", L="*", M="Suppressed")]
    item = cli.collect(rows, PERIOD, hidden)["NSW"][0]["overall"][-1]
    assert item["value"] is None and item["note_text"] == "Suppressed"
    conflict = [dict(totals[0], D="Albury")] + totals[1:]
    for invalid in (conflict, totals[:-1], totals + totals[:1], [dict(r, H="Priority") for r in totals]):
        try:
            cli.collect(rows, PERIOD, invalid)
        except ValueError:
            continue
        raise AssertionError("Invalid overall table accepted")
    meta = [{"B": "Healthcare Quarterly"}, {"B": "Ambulance"}, {"B": "Jan–Mar 2010 to Jul–Sep 2026"},
            {}, {"E": "Publication date: 9 December 2026"}, {"D": "Source", "E": "CAD as at 7 October 2026"},
            {"D": "Licence", "E": "CC BY 4.0 (Bureau of Health Information)"}]
    assert cli.metadata(meta, date(2026, 12, 23))["latest_data"] == PERIOD
    assert "Old publication" in cli.metadata(meta, date(2027, 7, 1))["warning"]
    for day in (date(2026, 12, 1),):
        try:
            cli.metadata(meta, day)
        except ValueError:
            continue
        raise AssertionError("Stale or future publication accepted")
    page = ('<a href="https://www.bhi.nsw.gov.au/__data/assets/excel_doc/1/2/BHI_DATA_HQ_AMB_Test.xlsx">'
            '<span class="title">Ambulance</span></a>')
    index = (page.encode(), "text/html", cli.INDEX + "/")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=cli.nzfetch.FetchError("down")) as fetch:
        assert cli.lookup(["--area", " ’ "])["error"]["code"] == 2
        fetch.assert_not_called()
    url = cli.link(page)
    with patch.object(cli, "download", return_value=page.encode()), \
            patch.object(cli, "extract", return_value=(partial, cli.metadata(meta, date(2026, 12, 23)))):
        m = cli.lookup(["--area", "NSW"])["meta"]
        assert m["returned"] == 12 and m["total"] == 13 and m["partial"] and m["skipped_count"] == 1
        assert "CAT 1" in m["skipped"][0] and m["overall"] == stats
        for key in ("10901", "sa3_10901", "Ālb’ury"):
            record = cli.lookup(["--area", key])["meta"]
            assert record["area"] == "Albury" and not record["partial"] and record["overall"][0]["value"] == 4545
        assert cli.lookup(["--area", "Blacktown–North"])["meta"]["id"] == "SA3_11602"
        assert cli.lookup(["--area", "1090"])["error"]["code"] == 2
        assert set(cli.lookup(["--areas"])["results"][0]) == {"id", "area", "level", "region"}
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--area", "NSW"]) == 0
        assert "Skipped | 1" in out.getvalue() and "Overall | Ambulance responses (Number) 418171" in out.getvalue()
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="15"), 4),
                      ((b"invalid", "", url), 6), ((b"", "", url), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, exc]):
            result = cli.lookup(["--areas", "--json"])
            assert result["error"]["code"] == code and not result["results"]
    for first, last in ((cli.INDEX, url.replace("Test", "Other")), (cli.INDEX + "/other", url)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(page.encode(), "", first), (b"x", "", last)]), \
                patch.object(cli, "extract") as extract:
            assert cli.lookup(["--areas"])["error"]["code"] == 6
            extract.assert_not_called()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[index, (b"example", "", url)] * 2), \
            patch.object(cli, "extract", return_value=(data, {})):
        assert cli.lookup(["--area", "unknown"])["error"]["code"] == 2
        assert cli.lookup(["--area", "albury"])["meta"]["returned"] == 12
        assert cli.lookup(["--areas", "--page", "2"])["error"]["code"] == 2


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
