#!/usr/bin/env python3
"""Test cabin tables, FAQ consistency and a live lookup."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLES = Path(__file__).resolve().parents[1] / "tests/fixtures"
FAQ = """Where is your main office located? Our office is located at Example Station We are the only
Are you operating tours? YES Whale Watch tours are available daily excluding Christmas Day.
Minimum passenger numbers and weather apply.
How much does a tour cost?
From the 1st of October 2026, the Ocean Cabin Adult rate is NZ$185.00.
From the 1st of October 2026, the VIP Captain's Cabin Adult/Child rate is NZ$265.00.
Rates above valid to the 30th of September 2027. VIP Captain's Cabin Food
What are the tour times? All year: 7.45am. Arrive prior for check-in.
What is the duration of the tour? 3h 15m total.
What time should I meet for the tour?</html>"""


def invoke(cabin):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([cabin, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def replies(cabin, page, faq=FAQ, final=cli.FAQ):
    path = cli.CABINS[cabin][0]
    url = cli.BASE + "/your-experience/our-tours/" + path + "/"
    return [(page.encode(), "text/html", url), (faq.encode(), "text/html", final)]


def check_fixture():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, patch.object(cli.nztime, "now") as now:
        now.return_value = datetime(2026, 12, 24)
        assert invoke("combo")[0] == 2 and not fetch.called
        for cabin, fares in (("vip", [265]), ("ocean", [185, 60])):
            page = (SAMPLES / (cabin + ".html")).read_text()
            fetch.side_effect = replies(cabin, page)
            code, data = invoke(cabin)
            assert not code and data["meta"]["valid_to"] == "2027-09-30"
            assert "Christmas Day" in data["meta"]["operating_days"]
            assert data["meta"]["total"] == len(fares) and data["meta"]["latest_data"] == "2026-10-01"
            assert [r["fare_nzd"] for r in data["results"]] == fares
            for bad in ("", page.replace("Pricing:", "Archive:"), page.replace(str(fares[0]), "999"),
                        page.replace("2027", "2028"), page.replace("NZD", "AUD"), page+'<a rel = next>'):
                fetch.side_effect = replies(cabin, bad)
                assert invoke(cabin)[0] == 6
        for bad in ("", FAQ.replace("check-in", ""), FAQ.replace("2027", "2029")):
            fetch.side_effect = replies(cabin, page, bad)
            assert invoke("ocean")[0] == 6
        now.return_value = datetime(2026, 9, 30)
        fetch.side_effect = replies(cabin, page)
        assert invoke("ocean")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, error = invoke("ocean")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: both cabins, dates, terms and errors")
    code, data = invoke("ocean")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert data["meta"]["operating_days"] and len(data["results"]) == 2
        print("[PASS] live Ocean cabin and FAQ")
