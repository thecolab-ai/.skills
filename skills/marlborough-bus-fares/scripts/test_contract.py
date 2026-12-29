#!/usr/bin/env python3
"""Offline bus fares checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ABOUT, LOCAL, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=None):
    def reply(url, **kw):
        if url == cli.GENERAL:
            return ABOUT.encode(), "text/html", url
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", final or url + "/"

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply), redirect_stdout(out), \
            patch.object(cli.time, "sleep"):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 2, "4")
    for invalid in ("-1", "−3", "Route -2", "Nowhere"):
        invoke(LOCAL, 2, invalid)
    for route in ("Route–1", "Blenheim north", "Bus Route 1: Springlands–Riversdale (North Route)"):
        assert invoke(LOCAL, 0, route)["meta"]["route"] == "1"
    invoke(SAMPLE.replace("<table>", "<table hidden>"), 6, "3")
    invoke(SAMPLE.replace("<td>$6.00", '<td rowspan="2">$6.00'), 6, "3")
    invoke(SAMPLE.replace("</html>", "<a rel = next>more</a></html>"), 6, "3")
    duplicate = SAMPLE.replace("Blenheim to Spring Creek / Spring Creek to Blenheim",
                               "Blenheim to Picton / Picton to Blenheim").replace("$3.50", "")
    invoke(duplicate, 6, "3")
    invoke("", 6, "1")
    invoke(SAMPLE, 6, "2")
    invoke(SAMPLE, 0, "3")
    invoke(LOCAL.replace("$3.50", "<del>$3.50</del>"), 6, "1")
    for route in ("“Sprīnglands–Riversdale”", "north", "Route 1"):
        assert invoke(LOCAL, 0, route)["meta"]["route"] == "1"
    south = LOCAL.replace("Route 1", "Route 2").replace(cli.ROUTES["1"][0], cli.ROUTES["2"][0])
    assert invoke(south, 0, "Witherlea")["meta"]["route"] == "2"
    for route in ("Spring Creek", "‘Pīcton’", "Blenheim–Picton"):
        assert invoke(SAMPLE, 0, route)["meta"]["route"] == "3"
    invoke(LOCAL, 2, "Blenheim")
    bikes = ABOUT.replace("Details", "Details<h3>Bike rack rules</h3>Free for passengers<h3>Using the bike rack</h3>")
    assert cli.parse(LOCAL, "1", bikes)["meta"]["bike_rack_rules"] == "Free for passengers"
    for value in ("<span hidden>$6.00</span>", "", "free", "<s>$6.00</s>", "$" + "9" * 400 + ".00"):
        data = invoke(SAMPLE.replace("$6.00", value), 0, "3")
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"] == ["Blenheim to Picton / Picton to Blenheim"]
        assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 2
        assert [r["adult_nzd"] for r in data["results"]] == [3.5, 3.4]
    for a, b in (("Blenheim to Spring Creek", "New route"), ("$1.70", "free"),
                 ("<td>$1.75</td>", ""), ("<td>$1.75", "<td hidden>$1.75")):
        assert len(invoke(SAMPLE.replace(a, b), 0, "3")["results"]) == 2
    with (patch.object(cli, "fetch", side_effect=[SAMPLE.replace("$6.00", ""), bikes]),
          patch.object(cli.time, "sleep"), redirect_stdout(io.StringIO()) as out):
        assert cli.main(["3"]) == 0
    assert "Skipped Blenheim to Picton" in out.getvalue() and "2 of 3" in out.getvalue()
    assert "Bike rack rules Free for passengers" in out.getvalue()
    invoke(SAMPLE.replace("$", ""), 6, "3")
    with patch(__name__ + ".ABOUT",
               ABOUT.replace("SuperGold restrictions", "<s>SuperGold restrictions</s>")):
        invoke(LOCAL, 6, "1")
    invoke(SAMPLE, 6, "3", final=cli.INDEX)
    for a, b in (("Adult", "Child"), ("</html>", ""), ("</html>", "?page=2</html>"),
                 ("cash only", "card only")):
        invoke(SAMPLE.replace(a, b), 6, "3")
    invoke(LOCAL.replace("SuperGold", "Unknown"), 6, "1")
    invoke(LOCAL.replace("$3.50", "$30 for 10"), 6, "1")
    invoke(LOCAL.replace("$3.50", "$" + "9" * 400 + ".00"), 6, "1")
    try:
        cli.parse(LOCAL, "1", ABOUT.replace("Public Holidays", "Holiday"))
    except ValueError:
        pass
    else:
        raise AssertionError("Missing holiday information")
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4, "1")["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4, "1")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "1")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4, "1")["error"]["retry_after"] == "15"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
