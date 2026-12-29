#!/usr/bin/env python3
"""Check seasonal hours, prices and notice failures offline."""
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
PAGE = (FIXTURES / "service.html").read_text()


def run(*args, expected=0, page=PAGE, failure=None, stamp="2026-08-13", now=datetime(2026, 12, 24)):
    xml = f"<urlset><url><loc>{cli.SOURCE}</loc><lastmod>{stamp}</lastmod></url></urlset>"
    with patch.object(cli.nztime, "now", return_value=now), \
            patch.object(cli, "fetch", side_effect=failure or [xml, page]), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def fixtures():
    assert "over a year" in run(stamp="2025-11-04")["meta"]["note"]
    data = run()
    m = data["meta"]
    assert m["latest_data"] == "2026-08-13" and m["paging_complete"] and not m["partial"]
    assert len(data["results"]) == m["total"] == m["returned"] == 2
    assert [r["hours"] for r in data["results"]] == ["9am to 6pm", "9am to 5pm"]
    c = m["conditions"]
    assert "$8 return" in c["fare"] and "14 years" in c["fare"] and "day of use" in c["ticket_rule"]
    assert "weather watch" in c["weather"] and "lookout" in c["dropoff"] and "Hahei" in c["pickup"]
    assert c["walk_estimate"] is None
    walk = "<p>It&rsquo;s a 45 minute walk each way, following the coast.</p>"
    route = PAGE.replace("</main>", walk + "</main>")
    assert run(page=route)["meta"]["conditions"]["walk_estimate"] == "45 minute walk each way"
    with patch.object(cli, "lookup", return_value=run(page=route)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Walk estimate 45 minute walk each way" in out.getvalue()
    for changed in (walk * 2, walk.replace("45", "<del>45</del>"), walk.replace("each way", "return"),
                    walk.replace("45", "0"), walk.replace("following the coast", "or a 60 minute walk each way")):
        assert run(page=route.replace(walk, changed))["meta"]["conditions"]["walk_estimate"] is None
    for spelling in ("Hāhei", "Ha\u0304hei"):
        pickup = run(page=PAGE.replace("Hahei", spelling))["meta"]["conditions"]["pickup"]
        assert spelling + " Beach Road" in pickup
    run(page=PAGE.replace("<main>", "<main><p>Service unavailable</p>"), expected=6)
    assert "$10.50" in run(page=PAGE.replace("$8", "$10.50"))["meta"]["conditions"]["fare"]
    bad = run(page=PAGE.replace("6pm", "8am"))["meta"]
    assert bad["partial"] and bad["skipped_count"] == 1 and bad["returned"] == 1
    for damaged in ("�am", "<s>9am</s>", '<span style="display:none">9am</span>'):
        partial = run(page=PAGE.replace("9am", damaged, 1))
        assert partial["results"] == data["results"][1:]
        assert partial["meta"]["partial"] and partial["meta"]["skipped"] == ["Timetable line 1"]
        assert partial["meta"]["conditions"] == c
    tourist = PAGE.replace("</main>", "<p>Discover �</p></main>")
    assert run(page=tourist)["results"] == data["results"]
    run("--day", "today", expected=2)
    run(page=PAGE.replace("</html>", "<!--</html>-->"), expected=6)
    for page in ("", PAGE[:-10], PAGE.replace("$8", ""), PAGE.replace("1st May", "30th April"),
                 PAGE.replace("1st May", "2nd May"), PAGE.replace("9am", "late"),
                 PAGE.replace("<ul>", "<ul hidden>"), PAGE.replace("weather watch", "sun"),
                 PAGE.replace("rain", "r�in"), PAGE.replace("Adults", "<s>Adults</s>"), PAGE + '<a rel="next">Next</a>'):
        run(page=page, expected=6)
    for stamp in ("", "unknown", "2028-01-01"):
        run(stamp=stamp, expected=6)
    run(failure=cli.nzfetch.Blocked("403"), expected=4)
    run(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = run(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="40"), expected=4)
    assert limited["error"]["retry_after"] == "40"


def check_redirects():
    url = cli.SOURCE
    body = PAGE
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "text/html", url + "/")
        assert cli.fetch(url) == body
        fetch.return_value = (body.encode(), "text/html", url + "/maintenance")
        try:
            cli.fetch(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
