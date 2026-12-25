#!/usr/bin/env python3
"""Check station and schedule associations across the three council pages."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
LOC, HOURS, PAY = [(FIXTURES / (key + ".html")).read_text() for key in ("locations", "hours", "payment")]


def run(*args, expected=0, loc=LOC, hours=HOURS, pay=PAY, failure=None, now=datetime(2026, 12, 24)):
    pages = {cli.LOCATIONS: loc, cli.HOURS: hours, cli.FEES: pay}

    def fetch(url, **kwargs):
        return pages[url]

    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=failure or fetch), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    d = run()
    meta = d["meta"]
    assert meta["total"] == meta["returned"] == 2 and not meta["partial"] and meta["paging_complete"]
    assert meta["latest_data"] == "2027-02-22" and "Christmas Day" in meta["summer"]
    assert "1pm–4pm" in meta["holiday_closures"][-1] and "15 minutes" in meta["cutoff"]
    assert "check for charges" in meta["after_hours"][1] and "free" in meta["after_hours"][2]
    first, second = d["results"]
    assert first["weighbridge"] and not first["after_hours_listed"] and "9am–4pm" in first["regular_schedule"][-1]
    assert not second["weighbridge"] and second["after_hours_listed"] and "10am–2pm" in second["regular_schedule"][2]
    assert run("--station", "PAUANUI")["results"] == [second]
    for args in (("--station", " "), ("--station", "missing"), ("--page", "2")):
        run(*args, expected=2)
    for old, new in (("9am–5pm", "5pm"), ("Good Friday", ""), ("22 February", "23 February"),
                     ("2026/27", "2024/25"), ("1pm–4pm", "2pm–4pm"), ("15 minutes", "minute"),
                     ("Pāuanui opening", "Thames opening"), ("Pāuanui have", "Unknown have"),
                     ("<li>", "<li hidden>"), ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        assert old in HOURS
        run(hours=HOURS.replace(old, new, 1), expected=6)
    for following in ("<a class='next' href='?page=2'>&gt;</a>", '<a href="?page=2">Next page</a>'):
        run(loc=LOC.replace("</html>", following + "</html>"), expected=6)
        run(loc=LOC.replace("<html>", "<html>" + following), expected=6)
    alert = LOC.replace("<!--normalTemplateStart-->", '<div><a href="/Water">See more</a></div><!--normalTemplateStart-->')
    assert alert != LOC and len(run(loc=alert)["results"]) == 2
    exception = "Credit cards not accepted at Thames."
    notice = "Thames is closed until further notice."
    pay = PAY.replace("credit cards.", "credit cards. " + exception)
    loc = LOC.replace("</h1>", "</h1><p>" + notice + "</p>")
    altered = run("--station", "Thames", loc=loc, pay=pay)["meta"]
    assert exception in altered["payment"] and notice in altered["location_intro"]
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[loc, HOURS, pay]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--station", "Thames"]) == 0
    assert notice in out.getvalue() and exception in out.getvalue()
    for issue in ("", "Please sign in", PAY + PAY, PAY.replace("Pāuanui", "Thames"),
                  PAY.replace("<strong>no</strong>", ""), PAY.replace("don't", "do")):
        run(pay=issue, expected=6)
    for extra in ("<p>Closed until further notice</p>", "<p>13 Sample Road, Thames</p>",
                  "<div><b>Temporarily closed</b></div>", "Closed"):
        altered = LOC.replace("</a></p>", "</a></p>" + extra)
        assert run(loc=altered)["results"] == [second]
        assert run(loc=altered)["meta"]["skipped"] == ["Location panel 1"]
        run("--station", "Thames", loc=altered, expected=6)
    for old, new in (("9am to 5pm", "9am to 5am"), ("10am–2pm", "10pm–2pm"),
                     ("1pm–4pm", "1pm–1pm"), ("9am&ndash;4pm", "9am&ndash;8.59am")):
        assert old in HOURS
        run(hours=HOURS.replace(old, new), expected=6)
    missing = LOC.replace("12 Sample Road, Thames", "")
    d = run(loc=missing)
    assert d["results"] == [second] and d["meta"]["partial"] and d["meta"]["skipped"] == ["Location panel 1"]
    run("--station", "Thames", loc=missing, expected=6)
    run(loc=LOC.replace(cli.PANEL, "", 1), expected=6)
    run(now=datetime(2028, 1, 1), expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
