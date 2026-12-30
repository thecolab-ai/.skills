#!/usr/bin/env python3
"""Offline Nelson car park checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, *args, final=None):
    def fetch_page(url, **kwargs):
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", final or url

    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch_page), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    invoke(SAMPLE, 0, final=cli.url + "/")
    invoke(SAMPLE, 6, final=cli.url + "/old")
    alert = SAMPLE.replace("<html ", '<html><section class="global-alert" ').replace('">\n<h1>', '"></section>\n<h1>')
    assert invoke(alert, 0)["meta"]["latest_data"] is None
    no_date = "<html>" + SAMPLE.split(">", 1)[1]
    assert invoke(no_date, 0)["meta"]["latest_data"] is None
    fees = alert.replace("<p>Display", "<p><strong>Example.</strong> PayMyPark charge 25c per park.</p><p>Display")
    fees = fees.replace("<h2>No parking", "<p><strong>Reserved areas for licence to occupy long-term car parking "
                        "</strong></p><ul><li>South $60 per month plus GST</li></ul><h2>No parking")
    meta = invoke(fees, 0, "--park", "“Ā–carpark”")["meta"]
    assert meta["returned"] == 1 and meta["app_fees"] == ["PayMyPark charge 25c per park."]
    assert meta["reserved_monthly_parking"] == ["South $60 per month plus GST"]
    variant = fees.replace("<li>South $60", '<li class="fee">North $80 plus GST per month</li><li>South $60')
    variant = variant.replace("PayMyPark charge ", "PayMyPark charges ")
    details = invoke(variant, 0)["meta"]
    assert details["reserved_monthly_parking"] == ["North $80 plus GST per month", "South $60 per month plus GST"]
    assert details["app_fees"] == ["PayMyPark charges 25c per park."]
    carpark = invoke(fees.replace("A car park", "A carpark"), 0, "--park", "A car park")
    assert carpark["results"][0]["name"] == "A carpark"
    invoke(SAMPLE.replace("</html>", '<a href="/page/2/">Next</a></html>'), 6)
    invoke(SAMPLE.replace("</html>", '<a href="page/2">Next</a></html>'), 6)
    invoke(fees.replace("<li>South $60 per month plus GST</li>", ""), 6)
    missing = fees[:fees.index("<table>")] + fees[fees.index("</table>")+8:]
    partial = invoke(missing, 0)
    assert partial["meta"]["skipped_count"] == 1 and partial["meta"]["skipped"][0]["name"] == "A car park"
    invoke(missing, 6, "--park", "A carpark")
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(missing.encode(), "text/html", cli.url)), redirect_stdout(out):
        assert cli.main([]) == 0
    for phrase in ("Page modified unknown", "Skipped 1", "25c per park", "$60 per month plus GST"):
        assert phrase in out.getvalue()
    blank = SAMPLE[:SAMPLE.index("<p><strong>A car park")] + SAMPLE[SAMPLE.index("<p><strong>Other locations"):]
    invoke(blank.replace("Public Carparks", "Other"), 6)
    invoke(SAMPLE.replace("</html>", '<a href="?page=2">More</a></html>'), 6)
    invoke(SAMPLE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), 6)
    invoke("<template>" + SAMPLE.replace("</html>", "</template></html>"), 6)
    empty = invoke(blank, 0)
    assert not empty["results"] and "No public car parks listed" in empty["meta"]["warning"]
    assert empty["meta"]["alternative_free_areas"] == ["South Street"]
    invoke(blank.replace("Public Carparks</h2>", "Public Carparks</h2>Unavailable"), 6)
    invoke(SAMPLE, 2, "--park", "missing")
    invoke(SAMPLE, 2, "--park", " ")
    invoke("", 6)
    for old, new in (("2025", "2028"), ("Spaces", "Rates"), ("</html>", ""),
                     ("</html>", '<a rel="next">Next</a></html>'), ("holidays", "evenings")):
        invoke(SAMPLE.replace(old, new), 6)
    partial = invoke(SAMPLE.replace(">21<br>", ">?<br>"), 0)
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    extra = SAMPLE.replace("<td>21<br>", '<td class="other">99</td><td>21<br>')
    assert invoke(extra, 0)["meta"]["skipped_count"] == 1
    assert partial["meta"]["skipped"][0]["name"] == "A car park"
    assert partial["results"][0]["entrances"] == ["East"]
    old = invoke(SAMPLE.replace("<h2>December 2024 promotion</h2>", ""), 0, "--park", "B car")
    assert old["meta"]["dated_notice"] is None and old["meta"]["returned"] == 1
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(refusal, 4)["error"]["message"]
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(limited, 4)["error"]["retry_after"] == "15"



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
