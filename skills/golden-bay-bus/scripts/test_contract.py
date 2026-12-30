#!/usr/bin/env python3
"""Offline Go Bus checks."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import FARES, FAQ, SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(page, code, mode="timetable", faq=FAQ):
    out = io.StringIO()
    with patch.object(cli, "fetch", side_effect=[page, faq]), redirect_stdout(out), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24, tzinfo=cli.nztime.NZ)):
        assert cli.main([mode, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


@patch.object(cli, "STANDARD", ["Riwaka", "Wainui"])
@patch.object(cli, "LOCAL", ["Pohara", "Wainui"])
@patch.object(cli, "ROUTES", {("Tākaka", "Wainui"): 2})
def checks():
    invoke(SAMPLE, 2, "unknown")
    invoke("", 6)
    assert "4 to 14" in invoke(FARES, 0, "fares")["meta"]["faq_children"]
    decimal = FAQ.replace("$62 from", "$62.50 from").replace("Riwaka.", "Riwaka and $64 from Motueka.")
    sentence = invoke(FARES, 0, "fares", decimal)["meta"]["faq_wainui"]
    assert sentence == "Adult fares to Wainui Bay are $62.50 from Riwaka and $64 from Motueka.", sentence
    assert "366 days" in invoke(SAMPLE.replace("2026", "2024"), 0)["meta"]["warning"]
    invoke(SAMPLE, 0)
    for a, b in (("2 stops", "3 stops"), ("2:55pm", "1:30pm"), (" PM ", " AM "),
                 ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert a in SAMPLE
        invoke(SAMPLE.replace(a, b), 6)
    for a, b in (("include GST", "exclude GST"), ("Wainui", "Other")):
        invoke(FARES.replace(a, b), 6, "fares")
    for original, bad, name in (("2:15pm", "2:15am", "Origin"), ("2:55pm", "<s>2:55pm</s>", "Wainui"),
                                 ("2:55pm", "", "Wainui"), ("2:55pm", "2:85pm", "Wainui"),
                                 ("2:55pm", "2:55pm</div> <div class=\"col-3 medium-text d-flex\"> 3:00pm", "Wainui")):
        data = invoke(SAMPLE.replace(original, bad), 0)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and name in m["skipped"][0]
        assert "Tākaka" in m["skipped"][0] and m["total"] == 2 and m["returned"] == 1
        assert name not in data["results"][0]["stop"]
    invoke(SAMPLE.replace("2:55pm", "").replace("2:15pm", ""), 6)
    for price, bad in (("$60", ""), ("$20", "$0"), ("$60", "<del>$60</del>"),
                       ("$20", "<span hidden>$20</span>"), ("$60</td>", "")):
        data = invoke(FARES.replace(price, bad, 1), 0, "fares")
        m = data["meta"]
        origin = "Riwaka" if price.startswith("$60") else "Pohara"
        assert m["partial"] and m["skipped_count"] == 1 and origin in m["skipped"][0]
        assert "Wainui" in m["skipped"][0] and m["total"] == 4 and m["returned"] == 3
        assert all(r["origin"] != origin for r in data["results"])
    hidden = FARES.replace("<tr><td>Riwaka", "<tr hidden><td>Riwaka", 1)
    assert invoke(hidden, 0, "fares")["meta"]["skipped_count"] == 1
    # An unclosed cell can swallow its neighbour and make an extra column appear aligned.
    shifted = FARES.replace("<td>$60</td>", "<td><td>$60</td>", 1)
    assert invoke(shifted, 0, "fares")["meta"]["skipped_count"] == 1
    hidden_stop = SAMPLE.replace('<div class="col-sm-11', '<div hidden class="col-sm-11', 1)
    data = invoke(hidden_stop, 0)
    assert data["meta"]["skipped_count"] == 1 and data["results"][0]["stop"] == "Wainui**"
    invoke(SAMPLE, 6, faq=FAQ.replace("</html>", '<a rel = "nofollow NEXT" href="/faq/2/">More</a></html>'))
    invoke(FARES.replace("$60", "").replace("$20", ""), 6, "fares")
    m = invoke(FARES.replace("Free", ""), 0, "fares")["meta"]
    assert m["returned"] == 4 and len(m["children"]) == 1 and "0-4 Years" in m["skipped"][0]
    m = invoke(SAMPLE, 0, faq=FAQ.replace("29 Gladstone Road, Richmond", ""))["meta"]
    assert len(m["faq_stops"]) == 5 and "Richmond" in m["skipped"][0] and m["partial"]
    assert invoke(SAMPLE.replace("Tākaka", "Takaka"), 0)["results"][0]["origin"] == "Takaka"
    alt = FARES.replace("Tākaka –", "Takaka-").replace("Pohara", "Pōhara")
    assert invoke(alt, 0, "fares")["results"][-1]["destination"] == "Pōhara"
    assert cli.plain("Tāka’s–Bay") == cli.plain("Taka's Bay")
    m = invoke(SAMPLE, 0)["meta"]
    assert "15 minutes" in m["faq_arrival"] and "airport" in m["faq_airport"]
    assert "same bus" in m["faq_connection"] and "Wainui" in m["faq_connection"]
    onboard = invoke(FARES, 0, "fares")["meta"]["faq_onboard"]
    assert "cash" in onboard and "seats" in onboard and "recommend" not in onboard
    assert invoke(SAMPLE, 0, faq=FAQ.replace("Passengers need", "People need"))["meta"]["faq_arrival"] is None
    withdrawn = FAQ.replace("15 minutes", "<del>15 minutes</del>").replace("<p>We only", "<p hidden>We only")
    meta = invoke(SAMPLE, 0, faq=withdrawn)["meta"]
    assert meta["faq_arrival"] is None and meta["faq_airport"] is None and meta["faq_connection"]
    withdrawn = FAQ.replace("cash only", "<s>cash only</s>")
    assert invoke(FARES, 0, "fares", withdrawn)["meta"]["faq_onboard"] is None
    middle = SAMPLE.split(' row timetable-row">')[1].split("</div> </div>")[0]
    extra = '<div class="col-sm-11 col-lg-12 row timetable-row">' + middle + "</div> </div>"
    duplicate = extra.replace("Origin", "Ōri’gin").replace("2:15pm", "2:35pm")
    with patch.object(cli, "ROUTES", {("Tākaka", "Wainui"): 3}):
        three = SAMPLE.replace("2 stops", "3 stops").replace(extra, extra + duplicate)
        data = invoke(three, 0)
        assert data["meta"]["skipped_count"] == 2 and data["results"][0]["stop"] == "Wainui**"
        data = invoke(three.replace("2:35pm", ""), 0)
        assert data["meta"]["skipped_count"] == 2 and data["results"][0]["stop"] == "Wainui**"
        reversed_times = three.replace("Ōri’gin", "Middle").replace("2:35pm", "2:59pm")
        data = invoke(reversed_times, 0)
        assert data["meta"]["skipped_count"] == 2 and data["results"][0]["stop"] == "Origin"
    with patch.object(cli, "fetch", side_effect=[SAMPLE.replace("2:55pm", ""), FAQ]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["timetable"]) == 0
    assert all(t in out.getvalue() for t in ("Skipped 1", "Wainui**", "15 minutes", "same bus"))
    invoke(SAMPLE, 6, faq=FAQ.replace("Christmas", "Holiday"))
    invoke(FARES, 6, "fares", FAQ.replace("2026", "2027"))
    invoke(cli.nzfetch.Blocked("403"), 4)
    invoke(SAMPLE, 5, faq=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="15")
    assert invoke(SAMPLE, 4, faq=limited)["error"]["retry_after"] == "15"

def check_redirects():
    url = cli.URLS["timetable"]
    body = SAMPLE
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", url.removesuffix("/"))):
        assert cli.fetch(url) == body
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", cli.URLS["fares"])):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
