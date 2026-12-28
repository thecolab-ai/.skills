#!/usr/bin/env python3
"""Offline contract checks for workbook identity, period, counts and missing data."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import cli, fixture, INDEX, ROOT, ROWS, sample
from contract_test import run_contract_test


def invoke(code, *args, page=INDEX, blob=None, index_url=cli.URL, book_url=None):
    if blob is None:
        blob = sample()
    output = io.StringIO()

    def reply(url, **kwargs):
        if url == cli.URL:
            if isinstance(page, Exception):
                raise page
            return page.encode(), "text/html", index_url
        return blob, "", book_url or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://" + cli.HOST)
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    invoke(6, blob=sample(ROWS[:1]))
    invoke(6, page=INDEX + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>')
    invoke(0, page=INDEX + '<a data-rel="next" rel="next-week">Calendar</a>')
    invoke(6, page=INDEX + '<a rel="next">')
    invoke(6, index_url=cli.URL + "?page=2")
    invoke(6, book_url=cli.URL)
    invoke(0, index_url=cli.URL + "/")
    fixture()
    totals = invoke(0)
    assert totals["meta"]["returned"] == 9 and totals["meta"]["stale_warning"]
    assert totals["meta"]["latest_data"] == "2006-04"
    assert totals["meta"]["earliest_data"] == "2006-03"
    for code, name in cli.STATES.items():
        row, = invoke(0, "--state", name.lower())["results"]
        assert row["is_total"] and row["state"] == code
    rows = [r.copy() for r in ROWS]
    for row in rows:
        if row[0] == "2544":
            row[:2] = ["1411", "Cafe and Restaurant Managers"]
    cafe, = invoke(0, "--state", "NSW", "--occupation", "Café & restaurant",
                   "--month", "2006-03", blob=sample(rows))["results"]
    assert cafe["title"] == "Cafe and Restaurant Managers" and cafe["average_ads"] == 561.6544
    assert invoke(0, "--occupation", "Cafe an", blob=sample(rows))["meta"]["returned"] == 9
    for row in rows:
        if row[0] == "4522":
            row[1] = "Kitchenhands"
    assert invoke(0, "--occupation", "and", blob=sample(rows))["meta"]["returned"] == 18
    assert invoke(0, "--state", "New–South Wales")["results"][0]["state"] == "NSW"
    assert invoke(0, "--month", "2006–03")["meta"]["month"] == "2006-03"
    invoke(2, "--state", "South")
    assert totals["results"][0]["average_ads"] == 213341.47662
    query = ["--occupation", "2544", "--state", "aust"]
    filtered = invoke(0, *query, "--month", "2006-03")
    assert filtered["results"][0]["average_ads"] == 2032.48347
    assert invoke(0, "--occupation", "nurses")["meta"]["returned"] == 9
    all_rows = invoke(0, "--occupation", "all", "--state", "ACT")["results"]
    suppressed, nurse, zero = all_rows
    assert suppressed["suppressed"] and suppressed["average_ads"] is None and suppressed["anzsco"] is None
    assert not zero["suppressed"] and zero["average_ads"] == 0 and nurse["anzsco"] == "2544"
    for args in (["--occupation", "254"], ["--occupation", "2’544"], ["--occupation", "9999"], ["--occupation", " "],
                 ["--state", "nz"], ["--month", "2006-02"], ["--month", "2006-13"], ["--page", "2"]):
        invoke(2, *args)
    for page in ("", INDEX + INDEX, INDEX.replace("April", "March"), INDEX.replace("_2006", "_2099")):
        invoke(6, page=page)
    for bad in (b"bad zip", sample()[:-30], sample(ROWS[:-1]), sample(edit=lambda t: t.replace("38808", "38809")),
                sample(edit=lambda t: t.replace('r="C1"', 'r="D1"'))):
        invoke(6, blob=bad)
    for column, bad in ((4, "-1"), (4, "1e-99"), (4, None), (4, "NaN"), (1, "wrong"),
                        (0, "254"), (0, "2999"), (2, "ZZ")):
        altered = [row.copy() for row in ROWS]
        altered[3][column] = bad
        result = invoke(0, "--occupation", "2544", blob=sample(altered))
        m = result["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 8
        assert all(r["state"] != "AUST" for r in result["results"])
    duplicate = sample(ROWS + [ROWS[3]])
    assert invoke(0, blob=duplicate)["meta"]["skipped_count"] == 2
    assert invoke(6, *query, blob=duplicate)["meta"]["partial"]
    invoke(4, page=cli.nzfetch.Blocked("403"))
    assert invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))["error"]["retry_after"] == "35"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    check()
    raise SystemExit(run_contract_test(ROOT))
