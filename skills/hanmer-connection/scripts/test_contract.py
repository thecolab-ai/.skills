#!/usr/bin/env python3
"""Exercise schedule integrity and network failures offline."""
import json
from pathlib import Path

import cli
from smoke_test import DAILY, HOME, check, fixtures
from contract_test import audit_skill


def checks():
    fixtures()
    d = check()
    assert d["meta"]["total"] == d["meta"]["returned"] == 10
    assert d["results"][0]["time"] == "8.50am" and d["results"][-1]["time"] == "6.30pm"
    assert check("--stop", "  aMBerley ")["results"][1]["time"] == "5.30pm"
    for query in ("", " ", "Dunedin"):
        check("--stop", query, code=2)
    for page in ("", DAILY.replace("</html>", '<!--><a href="/two">Next</a><!-- --></html>'), DAILY[:-8], DAILY + '<a rel="next">', DAILY.replace("</html>", '<a href="?p=2">Next</a></html>'),
                 DAILY.replace("does not stop", "stops"),
                 DAILY.replace("faq__item", "other"), DAILY.replace("faq__answer", "other")):
        check(daily=page, code=6)
    for separator in ("<br>", "<br />", "<BR/>"):
        merged = DAILY.replace("9.15am</p>\n<p>Amberley", "9.15am" + separator + "Amberley")
        assert merged != DAILY
        assert check(daily=merged)["results"] == d["results"]
    for separator in (" ", " / "):
        merged = DAILY.replace("9.15am</p>\n<p>Amberley", "9.15am" + separator + "Amberley")
        res = check("--stop", "Airport", daily=merged)
        assert [x["time"] for x in res["results"]] == ["6.15pm"]
        assert res["meta"]["partial"] and res["meta"]["skipped_count"] == 1
    for page in (DAILY.replace("8.50am", "8.70am"), DAILY.replace("8.50am", ""),
                 DAILY.replace("8.50am", "<del>8.50am</del>"),
                 DAILY.replace("<p>", '<p style="text-decoration:line-through">', 1)):
        m = check(daily=page)["meta"]
        assert m["partial"] and m["returned"] == 9 and m["skipped_count"] == 1
        assert "Bus Interchange" in m["skipped"][0]
    page = DAILY.replace("Christchurch to Hanmer Springs", "Other")
    assert check(daily=page)["meta"]["partial"] and check(daily=page)["meta"]["returned"] == 5
    check("--stop", "Dunedin", daily=page, code=6)
    page = DAILY.replace("Amberley - 10.00am", "Bus Interchange - 10.00am")
    assert check(daily=page)["meta"]["skipped_count"] == 2
    assert check(daily=DAILY.replace("charge per person", "charge"))["meta"]["partial"]
    for home in ("", HOME.replace("$80", "<s>$80</s>"), HOME.replace("Return", "One way"),
                 HOME + HOME, cli.nzfetch.FetchError("timeout")):
        m = check(home=home)["meta"]
        assert m["partial"] and m["advertised_adult_return"] is None and m["returned"] == 10
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="15"), 4)):
        assert check(daily=exc, code=code)["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    checks()
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
