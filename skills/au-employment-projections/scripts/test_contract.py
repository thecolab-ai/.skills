#!/usr/bin/env python3
"""Offline contract checks for workbook identity, period, counts and missing data."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import cli, fixture, INDEX, ROOT, ROWS, sample
from contract_test import run_contract_test


def invoke(code, *args, page=INDEX, blob=None, index_url=cli.INDEX, book_url=None):
    if blob is None:
        blob = sample()
    output = io.StringIO()

    def reply(url, **kwargs):
        if url == cli.INDEX:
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


def check_total():
    for scheme in ("ANZSCO", "OSCA"):
        args = [scheme, "--occupation", "Total"]
        data = invoke(0, *args, blob=sample(scheme, major=True))
        row, = data["results"]
        assert data["meta"]["worksheet"] == cli.MAJOR_TABS[scheme]
        assert row["is_total"] and row["code"] is None and row["occupation"] == "Total"
        assert (row["baseline_thousands"], row["five_year_thousands"], row["ten_year_thousands"]) == (100, 106, 112)
        assert row["ten_year_change_pct"] == 12 and row["five_year_change_thousands"] == 6
        invoke(6, *args, blob=sample(scheme))
        for old, new in ((">Total<", ">Subtotal<"), ("2036", "2037"), ("1-digit", "2-digit"),
                         ("0.12", "0.13"), ("5-Year", "6-Year"), ('r="G18"', 'r="X18"')):
            invoke(6, *args, blob=sample(scheme, major=True, edit=lambda xml: xml.replace(old, new)))


def check():
    check_total()
    invoke(6, "ANZSCO", blob=sample(rows=[]))
    invoke(6, "ANZSCO", page=INDEX + '<a rel="alternate Ne&#120;t" href="?start=20">More</a>')
    invoke(0, "ANZSCO", page=INDEX + '<a data-rel="next" rel="next-week">Calendar</a>')
    invoke(6, "ANZSCO", page=INDEX + '<a rel="next">')
    invoke(6, "ANZSCO", index_url=cli.INDEX + "?page=2")
    invoke(6, "ANZSCO", book_url=cli.INDEX)
    invoke(0, "ANZSCO", index_url=cli.INDEX + "/")
    fixture()
    m = invoke(0, "ANZSCO")["meta"]
    assert m["latest_data"] == "2026-02" and m["projected_months"] == ["2031-02", "2036-02"]
    assert m["paging_complete"] and m["returned"] == m["total"] == 4
    q = ["anzsco", "--occupation"]
    farm, = invoke(0, *q, "Fārmers & Farm Managers")["results"]
    assert farm["code"] == "12" and not farm["is_total"]
    assert invoke(0, *q, "Farmers an")["results"] == [farm]
    book = sample(edit=lambda t: t.replace("Registered Nurses", "Kitchenhands"))
    assert [r["code"] for r in invoke(0, *q, "and", blob=book)["results"]] == ["12", "2544"]
    damaged = sample(edit=lambda t: t.replace('<c r="H12">', '<c r="H12"><f>0</f>'))
    m = invoke(0, "ANZSCO", blob=damaged)["meta"]
    assert m["returned"] == 3 and m["skipped_count"] == 1 and "Registered Nurses" in m["skipped"][0]
    assert invoke(0, *q, "12")["results"][0]["skill_level"] is None
    assert invoke(0, *q, "nurses")["results"][0]["code"] == "2544"
    assert invoke(0, "osca", "--occupation", "2654", blob=sample("OSCA"))["results"][0]["skill_level"] == 1
    for args in ([], ["unknown"], ["anzsco", "--page", "2"], q+["2’544"], q+["9999"], q+["012"], q+[" "], q+["12345"]):
        invoke(2, *args)
    for page in ("", INDEX+INDEX, INDEX.replace("2026-12", "2099-12"), INDEX.replace("2036", "2037")):
        invoke(6, "ANZSCO", page=page)
    stale = invoke(0, "ANZSCO", page=INDEX.replace("2026", "2016").replace("2036", "2026"),
                   blob=sample(edit=lambda t: t.replace("2026", "2016").replace("2031", "2021").replace("2036", "2026")))
    assert stale["meta"]["stale_warning"]
    for bad in (b"bad zip", sample()[:-30], sample("OSCA"), sample(edit=lambda t: t.replace("('000)", "(people)")),
                sample(edit=lambda t: t.replace("Occupation Level", "Region")),
                sample(edit=lambda t: t.replace("1. Skill", "2. Skill"))):
        invoke(6, "ANZSCO", blob=bad)
    for column, bad in ((0, "1"), (1, None), (2, "0244"), (3, "\ufffd"), (4, "0"), (5, "-2"), (6, None),
                        (7, "NaN"), (8, "0"), (9, "1"), (10, "1"), (11, "#DIV/0!")):
        rows = [r.copy() for r in ROWS["ANZSCO"]]
        rows[2][column] = bad
        m = invoke(0, "ANZSCO", blob=sample(rows=rows))["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 3 and "Row 12" in m["skipped"][0]
    dup = sample(rows=ROWS["ANZSCO"] + [ROWS["ANZSCO"][2]])
    assert invoke(6, *q, "2544", blob=dup)["meta"]["skipped_count"] == 2
    missing = sample("OSCA", edit=lambda t: cli.re.sub(r'<row r="14">.*?</row>', "", t))
    assert invoke(0, "OSCA", blob=missing)["meta"]["skipped_count"] == 1
    invoke(4, "OSCA", page=cli.nzfetch.Blocked("403"))
    data = invoke(4, "ANZSCO", page=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert data["error"]["retry_after"] == "35"
    invoke(5, "ANZSCO", page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    check()
    raise SystemExit(run_contract_test(ROOT))
