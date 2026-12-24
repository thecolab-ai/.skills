#!/usr/bin/env python3
"""Offline checks for pass types, age rules, price conflicts and incomplete pages."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, TERMS, DETAIL, TODAY, fixtures
from contract_test import audit_skill


def query(*args, page=PAGE, terms=TERMS, detail=DETAIL, today=TODAY, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page, terms, detail]):
        data = cli.lookup([*args, "--json"], today)
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == []
    return data


def check():
    fixtures()
    data = query()
    assert data["meta"]["price_date"] is None and data["meta"]["paging_complete"]
    assert data["meta"]["returned"] == 7 and not data["meta"]["partial"]
    assert query("--search", "DAY Pass")["results"] == data["results"][:2]
    special = query("--search", "Chaperone")["results"][0]
    assert special["chaperone_page_nzd"] == "$40" and special["rates_nzd"] == {"Whole pass": "$47.50"}
    assert "conflicting" in special["warning"] and special["chaperone_url"] == cli.CHAPERONE
    assert not query(detail=DETAIL.replace("$40", "$47.50"))["results"][2]["warning"]
    for failed in (cli.nzfetch.Blocked("403"), DETAIL.replace("$40", "<del>$40</del>"), ""):
        d = query(detail=failed)
        assert d["meta"]["partial"] and d["meta"]["total"] == 7 and "unknown" in d["results"][2]["warning"]
    assert not data["results"][3]["warning"]
    assert "Outside" in query(today=TODAY.replace(year=2027))["results"][3]["warning"]
    for args in [("--search", " "), ("--search", "bogus"), ("--page", "2")]:
        query(*args, code=2)
    for page in ("", PAGE[:-9], PAGE.replace("10–17", "10–18"), PAGE + '<a rel="next">', PAGE + PAGE,
                 PAGE + "<a href='?p=2' class='next'>2</a>", PAGE + '<a href="?p=2"><span>Next</span></a>',
                 PAGE.replace("</tr>", "", 1), PAGE.replace("Under 10s ride free", "Changed")):
        query(page=page, code=6)
    with patch.object(cli.nztime, "now") as clock:
        clock.return_value.date.return_value = TODAY
        assert query(today=None)["results"] == data["results"]
        clock.assert_called_once()
    for style in ("text-decoration:line-through", "display: none"):
        withdrawn = query(page=PAGE.replace("<table>", f'<table style="{style}">', 1))
        assert withdrawn["meta"]["partial"] and withdrawn["meta"]["skipped_count"] == 3
        assert withdrawn["results"] == data["results"][3:]
        hidden = PAGE.replace("<tr> <td> <p><strong>Day Pass", f'<tr style="{style}"> <td> <p><strong>Day Pass')
        assert query(page=hidden)["results"] == data["results"][1:]
    for page in (PAGE.replace("$95", ""), PAGE.replace("$95", "<s>$95</s>"),
                 PAGE.replace("<td> <p>$75</p> </td>", ""), PAGE.replace("$75", "A$75")):
        d = query(page=page)
        assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 1
        assert d["results"] == data["results"][1:] and "Day Pass" in d["meta"]["skipped"][0]
    for supplement in ("$ each.", "$30.4.0 each.", "$30.", "$30 per group."):
        page = PAGE.replace("Extra youths $30 each.", "Extra youths " + supplement)
        result = query(page=page)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert "Family Day Pass" in result["meta"]["skipped"][0]
        assert result["results"] == data["results"][:1] + data["results"][2:]
        query("--search", "family", page=page, code=6)
    for page in (PAGE.replace("(total $1,430)", ""), PAGE.replace("$1,430", "unknown")):
        query("--search", "Fortnight", page=page, code=6)
    query(terms=TERMS.replace("include GST", "exclude GST"), code=6)
    query(terms=cli.nzfetch.FetchError("timeout"), code=5)
    query(page=cli.nzfetch.Blocked("403"), code=4)
    limited = query(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
