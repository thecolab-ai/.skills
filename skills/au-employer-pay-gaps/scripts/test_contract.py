#!/usr/bin/env python3
"""Offline contract checks for workbook identity, period, counts and missing data."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import cli, fixture, INDEX, ROOT, sample
from contract_test import run_contract_test


WORKBOOK = "https://" + cli.HOST + "/sites/default/files/documents/Employer-Gender-Pay-Gaps-Spreadsheet.xlsx"


def invoke(code, *args, page=INDEX, blob=None, index_url=cli.INDEX, book_url=WORKBOOK):
    if blob is None:
        blob = sample()
    output = io.StringIO()
    first = (page.encode(), "text/html", index_url) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[first, (blob, "", book_url)]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://" + cli.HOST)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    data = invoke(0)
    assert data["meta"]["total"] == 9 and data["meta"]["paging_complete"]
    assert data["meta"]["published"] == "2026-03-03" and data["meta"]["latest_data"] == "2024-25"
    assert data["meta"]["returned"] == 8 and data["meta"]["repeated_rows"] == 1
    employer, group = invoke(0, "--name", "POSTAL corp")["results"]
    assert invoke(0, "--name", "Póstal–Corp")["results"] == [employer, group]
    assert invoke(0, "--abn", "28 864 970 579")["results"] == [employer]
    assert employer["industry_class"] == "Postal Services" and "Warehousing" in employer["industry_division"]
    assert "industry_class" not in group
    for row in (employer, group):
        assert row["workforce"]["Upper quartile"] == {"women_pct": 40, "average_total_remuneration_aud": 110000}
        assert row["workforce"]["Total workforce"]["women_pct"] == 50
    invoke(6, index_url=cli.INDEX+"/archive")
    invoke(6, book_url=WORKBOOK+"?old")
    changed = sample(edit=lambda t: t.replace("Upper quartile % women", "Upper quartile % men"))
    partial = invoke(0, "--name", "Postal", blob=changed)
    assert partial["meta"]["partial"] and partial["meta"]["workforce_warnings"]
    for row, original in zip(partial["results"], (employer, group), strict=True):
        assert row["workforce"] is None and row["gaps_pct"] == original["gaps_pct"]
    conflict = sample(edit=lambda t: t.replace('r="Q7" s="3"><v>80000', 'r="Q7" s="3"><v>81000'))
    partial = invoke(0, "--name", "ebay", blob=conflict)
    assert partial["results"][0]["source_rows"] == [6, 7] and partial["results"][0]["workforce"] is None
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 0
    for before, after in (('r="O5" s="2"', 'r="O5" s="1"'), (">110000<", ">n/a<"), (">0.4<", ">1.4<")):
        damaged = sample(edit=lambda t: t.replace(before, after, 1) if "X10" in t else t)
        partial = invoke(0, "--abn", "20154887715", blob=damaged)
        m = partial["meta"]
        assert m["partial"] and m["skipped_count"] == 0 and "101Warehousing" in m["workforce_warnings"][0]
        assert partial["results"][0]["workforce"] is None
        assert partial["results"][0]["gaps_pct"] == data["results"][0]["gaps_pct"]
    assert employer["kind"] == "employer" and group["kind"] == "group"
    assert employer["gaps_pct"]["2024-25"]["average_total_remuneration"] == 6.5
    assert group["gaps_pct"]["2024-25"]["average_total_remuneration"] == 6.7
    assert group["gaps_pct"]["2023-24"]["average_total_remuneration"] is None
    assert invoke(0, "--abn", "28864970579")["results"] == [employer]
    assert all(v is None for v in invoke(0, "--name", "ashton")["results"][0]["gaps_pct"]["2024-25"].values())
    for args in (["--name", " "], ["--name", "missing"], ["--abn", "00"], ["--abn", "00000000000"],
                 ["--page", "2"], ["--name", "postal", "--abn", "28864970579"]):
        invoke(2, *args)
    for page in ("", INDEX+INDEX, INDEX.replace("2026", "2099"), INDEX.replace("2024-25", "2024-26")):
        invoke(6, page=page)

    def older(t):
        return t.replace("2026", "2016").replace("2024-25", "2014-15").replace("2023-24", "2013-14")

    assert invoke(0, page=older(INDEX), blob=sample(edit=older))["meta"]["stale_warning"]
    for a, b in (("2023-24", "2022-23"), ("Median base salary", "Average base salary"),
                 ("0.0%", "0.00"), ("X10", "X9999")):
        invoke(6, blob=sample(edit=lambda t: t.replace(a, b)))
    for bad in (b"unavailable", sample()[:-25]):
        invoke(6, blob=bad)
    for a, b in (("101Warehousing", "\ufffd"), ("20154887715", "2015488771"), ("Private", "unknown"),
                 ('r="N5" s="1"', 'r="N4" s="1"'), ("0.24399999999999999", "2.44"), ("0.24399999999999999", "NaN")):
        m = invoke(0, blob=sample(edit=lambda t: t.replace(a, b, 1)))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 7 and "row 5" in m["skipped"][0]
    conflict = sample(edit=lambda t: t.replace("2.7E-2", "3.7E-2", 1))
    from smoke_test import ROWS
    blank = sample(rows={kind: [] for kind in ROWS})
    for blob in (conflict, blank):
        assert invoke(6, "--name", "ebay", blob=blob)["results"] == []
        with patch.object(cli, "download", side_effect=[INDEX.encode(), blob]), \
                redirect_stderr(io.StringIO()) as err:
            assert cli.main(["--name", "ebay"]) == 6 and err.getvalue()
    invoke(4, page=cli.nzfetch.Blocked("403"))
    assert invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))["error"]["retry_after"] == "35"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
