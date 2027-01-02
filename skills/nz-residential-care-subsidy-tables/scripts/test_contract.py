#!/usr/bin/env python3
"""Offline checks: which table applies on a day, amounts and their units, and failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
import schedules
from offline import ask, failures, kit, run, saved
from smoke_test import PAGES, figures, fixture

from contract_test import audit_skill

ASSETS = cli.FOLDER + "asset-thresholds-current.html"
GIFTS = cli.FOLDER + "allowable-gifting-amounts-current.html"


def choosing():
    now, = ask(cli, PAGES, "get", "asset-limits")["results"]
    assert now["effective_from"] == "2026-07-01" and now["is_current_page"] and "at or below" in now["conditions"][0]
    assert ask(cli, PAGES, "get", "asset-limits", "--on", "2026-07-01")["results"][0]["effective_from"] == "2026-07-01"
    before = ask(cli, PAGES, "get", "asset-limits", "--on", "2026-06-30")
    assert before["results"][0]["effective_from"] == before["meta"]["latest_data"] == "2025-07-01"
    assert before["meta"]["source_url"].endswith("at-1-july-2025-02.html") and not before["results"][0]["is_current_page"]
    assert figures(before["results"][0])[0][0][2] == 291825.0
    old, = ask(cli, PAGES, "get", "income-exemptions", "--on", "2005-08-01")["results"]
    assert [row[0] for row in figures(old)] == [("Single person", None, 780.0, "per year"), ("Client with a partner", None, 1560.0, "per year")]
    ask(cli, PAGES, "get", "gifting", "--on", "1990-01-01", code=2)
    early = ask(cli, {**PAGES}, "get", "all", "--on", "1995-01-01")
    assert [r["table"] for r in early["results"]] == ["gifting"] and len(early["meta"]["warnings"]) == 4
    # A table published ahead of its start day is not used until then.
    ahead = {**PAGES, ASSETS: PAGES[ASSETS].replace("From 1 July 2026", "From 1 July 2027")}
    assert ask(cli, ahead, "get", "asset-limits")["results"][0]["effective_from"] == "2025-07-01"


def filters():
    rows = ask(cli, PAGES, "get", "asset-limits", "--match", "COUPLE one")["results"][0]["groups"][0]["rows"]
    assert [r["detail"] for r in rows] == ["House and car not exempt", "House and car exempt"]
    assert len(ask(cli, PAGES, "get", "all", "--match", "single")["results"]) == 2
    wrong = ask(cli, PAGES, "get", "allowances", "--match", "travel", code=2)
    assert "Clothing Allowance" in wrong["error"]["message"]
    for argv in (["get", "gifting", "--match", "single"], ["get", "rates"], ["get", "gifting", "--on", "2027-01-01"],
                 ["get", "gifting", "--on", "last year"], ["get", "gifting", "--match", ""], ["get", "gifting", "--match", "’"]):
        ask(cli, PAGES, *argv, code=2)
    past = ask(cli, PAGES, "history", "gifting")["results"]
    assert [r["effective_from"] for r in past] == ["2026-07-01", "2024-07-01", "2023-07-01", "2009-07-31", "1993-07-01"], past
    assert [t["table"] for t in ask(cli, {}, "tables")["results"]] == list(cli.TABLES)


def broken():
    for text in ("$1,2,34", "$ 1 200", "$58.34 - 60.50"):
        assert schedules.amount(text) is None
    unread = []
    table = [["Category", "Limit"], ["First", "$1"], ["Second"], ["Third", ""], ["Last", "$3"]]
    kept = schedules.read_rows(table, "", "", unread)
    assert [r["category"] for r in kept] == ["First", "Last"] and len(unread) == 2
    for invalid in ("At 31 February 2025", "At July 2025"):
        bad = {**PAGES, ASSETS: PAGES[ASSETS].replace("At 1 July 2025", invalid)}
        assert ask(cli, bad, "get", "asset-limits")["results"][0]["effective_from"] == "2026-07-01"
        ask(cli, bad, "get", "asset-limits", "--on", "2025-12-01", code=6)
    assert ask(cli, PAGES, "get", "all", "--on", "1995-01-01")["meta"]["partial"]
    part = ask(cli, {**PAGES, GIFTS: kit.nzfetch.FetchError("timed out")}, "get", "all")
    assert part["meta"]["partial"] and part["meta"]["failed"][0]["table"] == "gifting" and len(part["results"]) == 3
    wrong_link = {**PAGES, cli.FOLDER + "at-1-july-2025-02.html": saved("gifting-1993.html")}
    ask(cli, wrong_link, "get", "asset-limits", "--on", "2025-08-01", code=6)
    for old, new in (("From 1 July 2026", "Now"), ("<tbody>", "<tbody><tr><td>loose</td></tr>"), ("</html>", ""), ("<table>", "<p>")):
        ask(cli, {**PAGES, ASSETS: PAGES[ASSETS].replace(old, new)}, "get", "asset-limits", code=6)
    # An amount in words is passed on as written, never as a number or a zero.
    worded = ask(cli, {**PAGES, ASSETS: PAGES[ASSETS].replace("$164,731", "to be confirmed")}, "get", "asset-limits")
    last = worded["results"][0]["groups"][0]["rows"][-1]["amounts"][0]
    assert last["published"] == "to be confirmed" and last["nzd"] is None and "nzd is null" in worded["meta"]["warnings"][-1]
    failures(cli, "get", "asset-limits")
    failures(cli, "get", "all")
    failures(cli, "history", "gifting")
    code, out, _ = run(cli, PAGES, "get", "allowances")
    assert code == 0 and "$365.92 (annual, non-taxable)" in out and "Applies from: 2026-04-01" in out


def visible_table():
    import mapguide
    html = ('<html><meta name="DC.Date.modified" content="2026-02-30"><div id="content"><h1>T</h1>'
            '<table><tr hidden><td>old</td></tr><tr><td>new</td><td hidden>old</td></tr></table></div></html>')
    page = mapguide.parse(html, mapguide.ROOT)
    assert page["page_modified"] is None and page["sections"][0]["tables"] == [[["new"]]]


if __name__ == "__main__":
    visible_table()
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture()
    with patch.object(schedules, "today", lambda: date(2026, 12, 30)):
        choosing()
        filters()
        broken()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
