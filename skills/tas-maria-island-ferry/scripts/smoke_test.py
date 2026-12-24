#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    page = (FIXTURES / "timetable.html").read_text()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        assert invoke("day")[0] == 2 and not fetch.called
        code, data = invoke("timetable")
        assert not code and data["meta"]["latest_data"] == "2025-01-02T03:04:05+00:00"
        assert data["results"][0]["departures"] == ["07:00", "09:00", "12:00", "13:45"]
        assert data["results"][3]["operating_days"].endswith("except Sundays")
        for bad in ("", page[:-10], page.replace("9:45 am", "8:00 am"), page.replace("To Triabunna", "To Maria Island"),
                    page.replace(": except Sundays", ""), page.replace("departure-row", "other", 1),
                    page.replace("</html>", '<a rel="next">Next</a></html>'),
                    page.replace("</html>", "<a rel='next' href='?page=2'>More</a></html>"),
                    page.replace("</html>", '<a href="?page=2">Next page</a></html>')):
            fetch.return_value = bad
            assert invoke("timetable")[0] == 6
        fare = """<p><strong>Same Day Return</strong></p><p>(Example)</p>
        <p><strong>Adult:</strong> $1.50<br><strong>Concession:</strong> $1.25 (Card)<br>
        <strong>Student:</strong> $1.20 (ID)<br><strong>Child:</strong> $1.10 (Ages 5-10)<br>
        <strong>Infant:</strong> Free (Under 5)</p>"""
        fares = (page.split("<div")[0].replace(cli.TIMETABLE, cli.FARES)
                 + fare + fare.replace("Same Day", "Overnight")
                 + "<p>National Parks Passes. Visitors need a valid parks pass to visit.</p></html>")
        fetch.return_value = fares
        code, data = invoke("fares")
        assert not code and data["meta"]["currency"] == "AUD"
        assert data["results"][1]["prices"][1]["fare"] == "$1.25"
        for bad in (fares.replace(" (Card)", ""), fares.replace("Free", ""), fares.replace("need", "needed")):
            fetch.return_value = bad
            assert invoke("fares")[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke("timetable")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke("timetable")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
