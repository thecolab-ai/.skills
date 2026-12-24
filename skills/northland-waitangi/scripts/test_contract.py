#!/usr/bin/env python3
"""Exercise validity boundaries, holiday exceptions, gaps and network failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    check(None, 2, "missing")
    check(None, 2, "hours", "--day", "Monday")
    rates = fixture("prices")
    hours = fixture("hours")
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        from datetime import datetime
        for day in (datetime(2020, 10, 1), datetime(2021, 9, 30)):
            clock.now.return_value = day
            data = check(rates, 0, "prices")
            meta = data["meta"]
            assert meta["latest_data"] == "2020-10-01" and meta["valid_through"] == "2021-09-30"
            assert "age 12" in meta["warning"] and "caregiver" in meta["conditions"]
            assert meta["total"] == 3 and meta["currency"] == "NZD" and "ID" in meta["resident_column"]
            assert data["results"][1]["nz_resident"] == "$8.25"
            assert data["results"][2]["international"] == "Free"
        for before, after in (("paying adult", ""), ("Ticket", "Name"), ("ID required", "August"),
                              ("Youth", "Adult"), ("8.25", "8..25"), ("parent", "sibling"),
                              ("<td>Free</td>", ""), ("13-17 inclusive", "")):
            assert before in rates
            check(rates.replace(before, after, 1), 6, "prices")
        for day in (datetime(2020, 9, 30), datetime(2021, 10, 1)):
            clock.now.return_value = day
            check(rates, 6, "prices")
    data = check(hours, 0, "hours")
    meta = data["meta"]
    assert meta["latest_data"] is None and meta["paging_complete"] and "Waitangi Week" in meta["schedule_note"]
    assert data["results"][3]["times"] == "Buildings closed."
    assert data["results"][4]["times"].endswith("11:15am")
    assert data["results"][-1]["times"] == "3:30pm"
    for before, after in (("1 May", "2 May"), ("1 March", "28 February"), ("11:15am", "11:61am"),
                          ("Closed", "Open"), ("Waitangi Week", ""), ("Tour times", "Times")):
        assert before in hours
        check(hours.replace(before, after, 1), 6, "hours")
    for bad in ("", hours[:-10], hours + hours, hours.replace("</html>", '<a rel="next">Next</a></html>'),
                hours.replace("</html>", "<a class='next' href='/hours/2'>2</a></html>")):
        check(bad, 6, "hours")
    check(cli.nzfetch.Blocked("403"), 4, "prices")
    check(cli.nzfetch.FetchError("timeout"), 5, "hours")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "prices")["error"]["retry_after"] == "120"
if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["terms","expiry","seasonal coverage","outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
