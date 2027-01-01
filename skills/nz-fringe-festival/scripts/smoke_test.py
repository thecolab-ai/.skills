#!/usr/bin/env python3
"""Check NZ Fringe listings and dated sessions."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    root = Path(__file__).resolve().parents[1] / "tests/fixtures"
    card = (root / "card.html").read_text()
    page = "<html>" + card * 2 + "</html>"
    calendar = (root / "calendar.html").read_text()
    query = ["--event", "446:10459"]
    with patch.object(cli, "fetch_text") as fetch:
        assert run("--event", "../")[0] == run("--search", " ")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = page
        code, data = run("--search", "thistle")
        assert code == 0 and data["meta"]["listed"] == 1
        assert data["results"][0]["id"] == "446:10459"
        assert run("--search", "unknown")[0] == 2
        for bad in ("", page[:-10], page.replace(card, "", 1), page.replace("Thistle", "Other", 1),
                    page.replace("<small>", "<s>"), page.replace("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = bad
            assert run("--search", "circus")[0] == 6
        fetch.return_value = calendar
        code, data = run(*query)
        assert code == 0 and data["meta"]["venue"] == "Thistle Hall" and data["meta"]["matches"] == 2
        assert data["results"][1]["start_local"] == "2027-02-14T15:30:00"
        fetch.return_value = calendar.replace("2027", "2020")
        assert "Historical" in run(*query)[1]["meta"]["warning"]
        od_cal = (
            '<html><head><meta property="og:title" content="On Demand Show" /></head>'
            '<body><div data-performances=\'{"dates":[null],"times":{"":[{"id":"446:39297",'
            '"performanceTime":null,"performanceDate":null,"presentationFormat":"DIGITAL_OD",'
            '"publishDateTime":null}]},"eventId":"446:10626"}\'></div>'
            '<li><span class="w20"><img src="/images/location.svg" alt=""></span>Online Event</li></body></html>'
        )
        fetch.return_value = od_cal
        code, data = run("--event", "446:10626")
        assert code == 0 and data["meta"]["latest_data"] is None
        assert data["results"] == [{"performance_id": "446:39297", "start_local": None, "format": "DIGITAL_OD"}]
        midnight_cal = (
            '<html><head><meta property="og:title" content="Midnight Show" /></head>'
            '<body><div data-performances=\'{"dates":["11/02/2027"],"times":{"12/02/2027":'
            '[{"id":"446:39310","performanceTime":"12:00 am","performanceRealTime":"2027-02-12 00:00:00",'
            '"presentationFormat":"PHYSICAL"}]},"eventId":"446:10635"}\'></div>'
            '<li><span class="w20"><img src="/images/location.svg" alt=""></span>Online Event</li></body></html>'
        )
        fetch.return_value = midnight_cal
        code, data = run("--event", "446:10635")
        assert code == 0 and data["meta"]["latest_data"] == "2027-02-12"
        assert data["results"][0]["start_local"] == "2027-02-12T00:00:00"
        fetch.return_value = (root / "unavailable.html").read_text()
        assert run("--event", "446:99999999")[0] == 2
        for bad in (calendar.replace("446:10459", "446:10460"), calendar.replace("38718", "38717"),
                    calendar.replace("14/02", "15/02", 1), calendar.replace("pm", "am"),
                    calendar.replace("dates", "days")):
            fetch.return_value = bad
            assert run(*query)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run(*query)
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert run(*query)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(*query)[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture duplicate cards, event calendar and errors")
    for mode, value in (("--search", "Theatre"), ("--event", "446:10459")):
        code, data = run(mode, value)
        if code in (4, 5):
            print("[SKIP]", data["error"]["message"])
            break
        if code:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert data["meta"]["listed"] >= len(data["results"]) > 0
        print("[PASS] live", mode, data["meta"]["matches"])
