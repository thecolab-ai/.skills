#!/usr/bin/env python3
"""Offline weekly report checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/report.html").read_text()
REGIONS = ("regions", "Sydney")


def run(*args, page=PAGE, code=0, failure=None, day=14, final=cli.URL, human=False):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", final), side_effect=failure):
        clock.now.return_value = datetime(2026, 12, day)
        if human:
            assert cli.main(list(args)) == code
            return out.getvalue()
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


def fixtures():
    cities = run("cities")
    assert cities["meta"]["latest_data"] == "2026-12-12"
    sydney, melbourne, brisbane, adelaide, _ = cities["results"]
    assert sydney["this_week"] == {"auctions": 1234, "clearance": "50.0%"}
    assert sydney["last_week"]["auctions"] == 888 and sydney["same_week_last_year"]["auctions"] is None
    assert melbourne["same_week_last_year"]["clearance"] == "56%"
    assert brisbane["this_week"]["clearance"] == "0%" and adelaide["last_week"]["auctions"] == 0
    data = run(*REGIONS)
    assert data["meta"]["regional_sum"] == 9 and data["meta"]["published_total"] == 8
    assert "do not reconcile" in data["meta"]["warning"]
    north, south, house, unit, total = data["results"]
    assert north["median_aud"] is None and south["median_aud"] == 1500000
    assert house["kind"] == unit["kind"] == "dwelling" and total["reported_results"] == 8
    assert run("regions", " ‘Sȳdney’ — ", page=PAGE.replace("results -", "results –"))["results"] == data["results"]
    assert cli.plain("Hāwke’s–Bay") == cli.plain("Hawke's-Bay")
    intro = ("<p>The national weekend auction market reported an average clearance rate "
             "of 42.0% over the past week, below 60% in the final reported week last year.</p>")
    page = PAGE.replace("</h1>", "</h1>" + intro)
    assert run("cities", page=page)["meta"]["national_average_clearance"] == "42.0%"
    assert "report week 42.0%" in run("cities", page=page, human=True)
    for other in (PAGE, page.replace("42.0%", "110%"), page.replace(intro, intro + intro.replace("42", "41")),
                  PAGE.replace("</html>", "<h2>Sydney</h2>" + intro + "</html>")):
        assert run("cities", page=other)["meta"]["national_average_clearance"] is None


def partial_rows():
    for old, new in (("1,234", "1,23"), ("50.0%", "110%"), ("<td>888</td>", "")):
        page = PAGE.replace(old, new, 1)
        data = run("cities", page=page)
        assert data["meta"]["skipped"] == ["Sydney"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["total"] == 5 and data["meta"]["returned"] == 4
        assert data["results"][0]["city"] == "Melbourne"
        assert "Skipped 1" in run("cities", page=page, human=True)
        warning = run(*REGIONS, page=page)["meta"]["warning"]
        assert "cross-check" in warning and "Skipped 1 malformed city summary (Sydney)" in warning
    for old, new, name in (("$1,500,000", "$15,00", "South"), ("<td>5</td>", "", "North"),
                           ("$1,550,000", "oops", "Houses"), ("$1,450,000", "oops", "Total")):
        data = run(*REGIONS, page=PAGE.replace(old, new))
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == [name] and name in meta["warning"]
        assert meta["total"] == 5 and len(data["results"]) == meta["returned"] == 4
        assert meta["regional_sum"] == (None if name in ("North", "South") else 9)
        assert meta["published_total"] == (None if name == "Total" else 8)
    run(*REGIONS, page=PAGE.replace("$1,500,000", "bad").replace("<td>5</td>", ""), code=6)


def cross_checks():
    # A bad historical count or median cannot cancel a current rate conflict.
    mismatch = PAGE.replace("<td>8</td><td>50.0%", "<td>8</td><td>51%")
    for old, new in (("888", "oops"), ("$1,450,000", "oops")):
        run(*REGIONS, page=mismatch.replace(old, new), code=6)
    missing = run(*REGIONS, page=PAGE.replace("50.0%", "NA"))
    assert "Could not cross-check" in missing["meta"]["warning"]
    same = run(*REGIONS, page=PAGE.replace("50.0%", "50%", 1))
    assert same["results"][-1]["clearance"] == "50.0%"


def report_scope():
    for link in ('<a href="?page=2" rel="nofollow next">Next</a>', '<link rel="prev" href="/">'):
        run("cities", page=PAGE.replace("</html>", link + "</html>"), code=6)
    run("cities", page=PAGE.replace('colspan="2"', 'colspan="3"', 1), code=6)
    # Ignore pagination examples in scripts and comments.
    run("cities", page=PAGE.replace("</html>", '<!-- <a rel="next"> --> </html>'))


def conflicting_intro():
    sentence = ("The national weekend auction market reported an average clearance rate "
                "of 42.0% over the past week.")
    for intro in (sentence + " " + sentence.replace("42", "41"),
                  sentence.replace("week.", "week last year.")):
        page = PAGE.replace("</h1>", "</h1><p>" + intro + "</p>")
        assert run("cities", page=page)["meta"]["national_average_clearance"] is None


def hostile():
    for args in [("regions", "Perth"), ("regions",), ("cities", "Sydney"), ("--bad",)]:
        run(*args, code=2)
    run("cities", day=11, code=6)
    assert "10 days" in run("cities", day=23)["meta"]["warning"]
    for old, new in [("December 12th", "December 13th"), ("Canberra", "Sydney"),
                     ("Last Week", "Next Week"), ("<td>8</td><td>50.0%", "<td>8</td><td>51%"),
                     ("<td>NA</td>", ""), ("Total", "All"), ("South", "North"),
                     ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')]:
        run(*REGIONS, page=PAGE.replace(old, new), code=6)
    run(*REGIONS, page="", code=6)
    run("cities", final=cli.URL + "?page=2", code=6)
    run("cities", page="<template>" + PAGE + "</template>", code=6)
    run("cities", page=PAGE.replace("</html>", "<a rel=next></a></html>"), code=6)
    run("cities", failure=cli.nzfetch.Blocked("403"), code=4)
    run("cities", failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="60")
    assert run("cities", failure=limited, code=4)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    partial_rows()
    cross_checks()
    report_scope()
    conflicting_intro()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
