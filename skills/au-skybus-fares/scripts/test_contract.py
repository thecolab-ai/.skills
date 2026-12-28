#!/usr/bin/env python3
"""Offline tests for fare zones, discounts, ticket restrictions and network failures."""
import io
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, CITY, fixtures


def check(code, *argv, page=SAMPLE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(out):
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    route = "avalon-city"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLE.encode(), "", cli.BASE + "fares/")):
        assert cli.run([route])["error"]["code"] == 6
    data = check(0, route, "--destination", "werribee", "--ticket", "Child")
    assert data["meta"]["total"] == 5 and data["meta"]["returned"] == 1
    assert data["results"][0]["one_way_aud"] == "6.60"
    assert data["results"][0]["zone"] == "AC1" and data["meta"]["effective_date"] is None
    assert check(0, "melbourne-city", page=CITY)["results"][1]["return_aud"] == "11.00"
    check(2, "wrong")
    check(2, "melbourne-city", "--destination", "Hobart")
    check(2, route, "--destination", "Missing")
    families = check(0, "Avalon–City", "--ticket", "Family")["results"]
    assert [r["ticket"] for r in families] == ["Family 1", "Family 2"]
    stops = SAMPLE.replace("Werribee", "West Station")
    assert check(0, route, "--destination", "Wēst", page=stops)["meta"]["returned"] == 5
    check(2, route, "--destination", "Wes", page=stops)
    check(2, route, "--destination", " ’ ", page=stops)
    extra = stops[stops.index("<option"):].replace("AC1", "AC2").replace("West", "Main")
    two = stops.replace("</html>", extra)
    check(2, route, "--destination", "Station", page=two)
    # Discarded fares must not redirect an exact selector to another zone.
    broken = two.replace("West Station", "Station").replace("one way", "?", 5)
    check(6, route, "--destination", "Station", page=broken)
    check(0, route, "--destination", "Main Station", page=broken)
    check(2, route, "--destination", "West Station", page=two.replace("Main Station", "Wēst Station"))
    check(6, route, page=stops.replace("<option", '<option data-zone="AC1">Other<option data-zone="AC1">East</option><option'))
    check(6, route, page=stops.replace("<option", "<option>Other</option><option"))
    check(0, route, page=stops.replace("<option", '<option>Choose location</option><option value="A"'))
    check(2, route, "--ticket", "")
    info = ('<h4>Fare information</h4><ul class="list"><li>Senior conditions</li>'
            '<li>Child tickets available onboard</li></ul></html>')
    north = CITY.replace("Melbourne City", "Launceston").replace(">Child<", ">Adult 2<").replace("</html>", info)
    assert check(0, "launceston", "--ticket", "2 Adults", page=north)["results"][0]["ticket"] == "Adult 2"
    east = re.sub(r"<tr><td[^>]*><strong>Child\*.*?</tr>", "", stops).replace(
        "Avalon City", "Eastern").split("<p>*")[0] + info
    for service, page in (("launceston", north), ("eastern", east)):
        conditions = check(0, service, "--ticket", "Child", page=page)
        child, = conditions["results"]
        assert child["one_way_aud"] is child["return_aud"] is None
        assert child["table"] == "Fare information" and child["description"] == "Child tickets available onboard"
        assert "No child price listed" in conditions["meta"]["warning"]
        check(2, service, "--ticket", "Child", page=page.replace("Child tickets", "Other tickets"))
        check(6, service, "--ticket", "Child", page=page.replace("<li>Child", "<li hidden>Child"))
    check(2, "eastern", "--ticket", "Child", "--destination", "Missing", page=east)
    check(6, "eastern", "--ticket", "Child", page=east.replace("$29.00", "?", 1))
    with patch.object(cli, "fetch_text", return_value=east), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["eastern", "--ticket", "Child", "--destination", "West"]) == 0
    assert "One way unlisted" in out.getvalue() and out.getvalue().count("Child tickets available onboard") == 1
    for old in ("Destination", "Werribee", "AC1", "Child tickets", "One way",
                "Avalon City", "</tr>", "</table>", "</html>"):
        check(6, route, page=SAMPLE.replace(old, "", 1))
    for old, new in (("$29.00", "unavailable"), ("$29.00", ""), ("Adult", ""), ("</td>", ""),
                     ("<tr><td", "<tr hidden><td"),
                     ("$29.00", "<span hidden>$29.00</span>"),
                     ("$29.00", "<strike>$29.00</strike>"),
                     ("$29.00", '<span style="visibility: hidden">$29.00</span>'),
                     ("$29.00", "<del>$29.00</del>"),
                     ("$54.80", '<span style="display:none">$54.80</span>')):
        bad = SAMPLE.replace(old, new, 1)
        partial = check(0, route, page=bad)
        m = partial["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["total"] == 5 and m["returned"] == 4
        assert m["skipped"][0]["zone"] == "AC1" and m["skipped"][0]["position"] == 1
        assert m["skipped"][0]["ticket"] == (None if old == "Adult" else "Adult")
        assert check(6, route, "--ticket", "Adult", page=bad)["meta"]["skipped"] == m["skipped"]
        assert check(0, route, "--ticket", "Child", page=bad)["results"] == data["results"]
    with patch.object(cli, "fetch_text", return_value=bad), redirect_stdout(io.StringIO()) as out:
        assert cli.main([route]) == 0
    assert "Skipped 1" in out.getvalue() and "Adult" in out.getvalue()
    dup = SAMPLE.replace(">Senior<", ">Adult<")
    assert check(0, route, page=dup)["meta"]["skipped_count"] == 2
    assert check(0, route, page=SAMPLE.replace(">Adult<", ">Senior<"))["meta"]["skipped_count"] == 2
    check(6, route, "--ticket", "Adult", page=dup)
    check(6, route, page=SAMPLE.replace("one way", "unknown"))
    check(6, route, page="<!--" + SAMPLE + "-->")
    check(6, route, "--ticket", "Missing", page="<p>Fares unavailable</p>" + SAMPLE)
    check(6, route, page=SAMPLE.replace("</html>", '<a rel="next">Next</a></html>'))
    check(6, route, page=SAMPLE.replace("</html>", "effective from 2014</html>"))
    check(6, route, page=SAMPLE.replace("</html>", "<a rel = 'next' href='?page=2'>Next</a></html>"))
    check(6, route, page="")
    check(4, route, failure=cli.nzfetch.Blocked("403"))
    check(5, route, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, route, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
