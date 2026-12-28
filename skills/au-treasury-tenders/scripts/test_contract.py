#!/usr/bin/env python3
"""Check AOFM workbook selection, amounts, units and failures offline."""
import io
import json
import zipfile
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture, workbook


def change(raw, old, new):
    data = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(data, "w") as target:
        for name in source.namelist():
            target.writestr(name, source.read(name).replace(old, new, 1))
    assert old in raw
    return data.getvalue()


def invoke(raw, expected=0, args=("bonds",), page=PAGE, year=2026, final=None, landing=cli.PAGE):
    output = io.StringIO()
    def fetch(url, **kwargs):
        if url == cli.PAGE:
            return page.encode(), "text/html", landing
        if isinstance(raw, Exception):
            raise raw
        return raw, "", final or url

    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch) as download:
        clock.now.return_value = datetime(year, 12, 23)
        code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        else:
            assert result["meta"]["source_url"] == (final or download.call_args.args[0]).replace(" ", "%20")
            assert result["meta"]["source_url"].endswith(".xlsx")
        if page != PAGE or landing != cli.PAGE:
            assert download.call_count == 1
        return result


def check():
    raw = check_fixture()
    result = invoke(raw)
    assert result["meta"]["total"] == 2 and result["meta"]["returned"] == 1
    assert result["meta"]["latest_data"] == "2026-12-09"
    assert not result["meta"]["older_than_30_days"] and invoke(raw, year=2027)["meta"]["older_than_30_days"]
    assert invoke(raw, args=("bonds", "tb1728"))["results"][0]["tender"] == "Green Bond/TB1728"
    assert invoke(change(raw, b"TB1736", b"TB 1736"))["results"][0]["number"] == "TB1736"
    assert invoke(change(raw, b"TB1736", b"TBSYN39"))["meta"]["total"] == 1
    notes = invoke(workbook("notes"), args=("notes", "49/26"))
    assert [r["coverage_ratio"] for r in notes["results"]] == [4.897, 3.832, 3.373]
    indexed = invoke(workbook("indexed"), args=("indexed", "TIB192"))
    assert indexed["results"][0]["weighted_average_issue_yield_percent"] == -0.32
    green = invoke(raw, args=("bonds", "‘Grēen–Bond/TB 1728’"))["results"][0]
    assert green["number"] == "TB1728" and green["coupon_percent"] == 5
    assert (green["bid_count"], green["successful_bids"], green["bids_accepted_in_full"]) == (27, 13, 5)
    assert (green["lowest_accepted_yield_percent"], green["highest_accepted_yield_percent"]) == (5.0725, 5.075)
    assert invoke(raw, args=("bonds", "TB 1736"))["results"] == result["results"]
    invoke(raw, 2, args=("bonds", "Green Bond/TB1736"))
    assert indexed["results"][0]["bids_accepted_in_full"] == 0
    assert "coupon_percent" not in notes["results"][0]
    january = change(workbook("notes"), b"49/26", b"01/26")
    assert invoke(january, args=("notes", "1/26"))["results"][0]["number"] == "01/26"
    for old, new in ((b"4897000000", b"bad"), (b' r="Q4"', b' r="Z4"')):
        partial = invoke(change(workbook("notes"), old, new), args=("notes",))
        meta = partial["meta"]
        assert meta["partial"] and not meta["complete_workbook"] and meta["skipped_count"] == 1
        assert "row 4 49/26" in meta["skipped"][0] and partial["results"] == notes["results"][1:]
    for old, new in ((b"<v>49</v>", b"<v>5</v>"), (b"<v>12</v>", b"<v>?</v>")):
        partial = invoke(change(workbook("notes"), old, new), args=("notes",))
        meta = partial["meta"]
        assert meta["partial"] and not meta["complete_workbook"] and meta["skipped_count"] == 1
        assert "row 4 49/26" in meta["skipped"][0] and "bid counts" in meta["skipped"][0]
        assert partial["results"][1:] == notes["results"][1:]
        assert partial["results"][0]["coverage_ratio"] == 4.897 and "bid_count" not in partial["results"][0]
    bad = change(raw, b"1675000000", b"NA")
    assert invoke(bad)["results"] == result["results"]
    invoke(bad, 6, args=("bonds", "TB1728"))
    for invalid in (b"unknown", b"47000"):
        undated = change(raw, b"46365", invalid)
        invoke(undated, 6)
        known = invoke(undated, args=("bonds", "TB1728"))
        assert known["meta"]["partial"] and known["meta"].get("latest_data") is None
        assert known["meta"]["older_than_30_days"] is None
    # Supplementary fields must not suppress the original amount and yield.
    for old, new, missing in ((b"4.4050000000000002", b"4.9", "lowest_accepted_yield_percent"),
                              (b"<v>2.5</v>", b"<v></v>", "coupon_percent"),
                              (b'P5"><v>34', b'P5"><v>?', "bid_count")):
        incomplete = invoke(change(raw, old, new))
        line, = incomplete["results"]
        assert incomplete["meta"]["partial"] and line.get(missing) is None
        assert line["allotted_aud"] == 1000000000 and line["weighted_average_issue_yield_percent"] == 4.4155625
    invoke(change(workbook("notes"), b"46521", b"46458"), 6, args=("notes",))
    for args in (("x",), ("notes", "TB1736"), ("bonds", ""), ("bonds", "TB1")):
        invoke(raw, 2, args)
    for page in ("", PAGE + PAGE, PAGE.replace("issuance.xlsx", "buybacks.xlsx"), PAGE + '<a rel="next">Next</a>'):
        invoke(raw, 6, page=page)
    invoke(raw, 6, page=PAGE + '<link rel="nofollow next" href="?page=2">')
    invoke(raw, 6, final=cli.PAGE)
    invoke(raw, 6, final=cli.download_url(PAGE, "notes"))
    invoke(raw, 6, landing=cli.PAGE + "/offline")
    invoke(raw, 6, final=cli.download_url(PAGE, "bonds").replace("2025-06-20", "2026-01-05"))
    invoke(raw, final=cli.download_url(PAGE, "bonds").replace("%20", " "))
    invoke(raw[:100], 6)
    invoke(raw, 6, year=2025)
    invoke(raw, 6, args=("notes",))
    for old, new in [(b"$", b"EUR"), (b"Amount of Bids", b"Bids"), (b"4190000000", b""),
                     (b"TB1736", b"TB?"), (b"AU0000013740", b"?"), (b"46367", b"46100"),
                     (b"4.4155625000000001", b"NaN"), (b'r="5"', b'r="8"')]:
        invoke(change(raw, old, new), 6)
    invoke(cli.nzfetch.Blocked("refused"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    assert invoke(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)["error"]["retry_after"] == "60"


def check_empty():
    from smoke_test import FIXTURES
    tables = json.loads((FIXTURES / "tables.json").read_text())
    tables["bonds"] = tables["bonds"][:3]
    with patch.object(cli.json, "loads", return_value=tables):
        empty = workbook("bonds")
    invoke(empty, 6, page="<link rel='next'>" + PAGE)
    invoke(empty, 6)


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["AOFM tenders", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
