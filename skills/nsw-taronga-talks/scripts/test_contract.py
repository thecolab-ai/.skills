#!/usr/bin/env python3
"""Offline timetable and presentation checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, page, fixture
from contract_test import audit_skill

ROW = SAMPLE["row"]
DUBBO = page(ROW)
SHOW = SAMPLE["show"]


def check(*args, zoo="dubbo", html=DUBBO, expected=0, failure=None):
    with patch.object(cli, "fetch", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([zoo, *args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    check(html=DUBBO.replace("</html>", '<a href="?p=2" rel = "nofollow next">2</a></html>'), expected=6)
    check(html=page(""), expected=6)
    other = f'<link rel="canonical" href="{cli.BASE}{cli.PATHS["sydney"]}" />'
    check(html=DUBBO.replace("<html>", "<html>" + other), expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            DUBBO.encode(), "text/html", cli.BASE + cli.PATHS["sydney"])):
        assert cli.lookup(["dubbo"])["error"]["code"] == 6
    check(html=page("").replace("</html>", "<a rel='next'></a></html>"), expected=6)
    assert check("--activity", "FEED")["meta"]["returned"] == 1
    blank = "<tr><td>&nbsp;</td><td></td></tr>"
    shows = SHOW + SHOW.replace(cli.SHOWS[0], cli.SHOWS[1]).replace("Additional holiday show", "Weather permitting")
    entries = "".join(ROW.replace("Example feed", title).replace("9 - 9.15am", "10.00am")
                      .replace("22A", "A22") for title in cli.SHOWS)
    sydney = page(blank + entries, "sydney", shows)
    data = check("--activity", "Birds", zoo="sydney", html=sydney)
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["presentation"]["condition"] == "Weather permitting"
    broken = sydney.replace("Weather permitting", "")
    assert check(zoo="sydney", html=broken)["meta"]["skipped"][0]["activity"] == "Free Flight Birds"
    check("--activity", "Birds", zoo="sydney", html=broken, expected=6)
    note = "<h3>Island Example Feed</h3><p><strong>9am daily<br /></strong>Details</p>"
    card = check("--activity", "“Īsland”", html=page(ROW, extra=note))["results"][0]["activity_card"]
    assert card == {"name": "Island Example Feed", "schedule": "9am daily"}
    typo = "<h3>Cabybara keeper talk</h3><p><strong>9am daily</strong>Meet the capybara.</p>"
    cap = page(ROW.replace("Example feed", "Capybara keeper talk"), extra=typo)
    assert check(html=cap)["results"][0]["activity_card"]["schedule"] == "9am daily"
    assert check(html=cap.replace("Meet the capybara", "Other"))["results"][0]["activity_card"] is None
    changed = ROW.replace("9 - 9", "9–9")
    assert check("--activity", "22a", html=page(changed))["results"][0]["time"] == "9–9.15am"
    check("--activity", "2a", expected=2)
    other_row = ROW.replace("Example feed", "Other feed")
    for damaged in [other_row.replace("22A", "?"), other_row.replace("9.15am", "9.90am"),
                    other_row.replace("</tr>", "<th>Cancelled</th></tr>"),
                    other_row.replace("</tr>", "<td>extra</td></tr>")]:
        result = check(html=page(ROW + damaged))
        meta = result["meta"]
        assert meta["partial"] and meta["total"] == 2 and meta["returned"] == meta["skipped_count"] == 1
        assert meta["skipped"][0]["position"] == 2 and result["results"][0]["activity"] == "Example feed"
        assert meta["skipped"][0]["activity"] == "Other feed"
        check("--activity", "Other", html=page(ROW + damaged), expected=6)
    with patch.object(cli, "fetch", return_value=page(ROW + damaged, extra=note)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["dubbo"]) == 0
    assert "Skipped 1" in out.getvalue() and "Other feed" in out.getvalue() and "9am daily" in out.getvalue()
    assert check(html=page(ROW + other_row * 2))["meta"]["skipped_count"] == 2
    check(html=page(ROW + "<td>outside</td>"), expected=6)
    for name in [" ", "Missing"]:
        check("--activity", name, expected=2)
    check(zoo="perth", expected=2)
    check(zoo="sydney", expected=6)
    for bad in ["", DUBBO[:-8], page("Unavailable"), page(ROW * 2), page(ROW.replace("9.15am", "9.90am")),
                page(ROW.replace("<td>", "<th>")), page(ROW.replace("22A", "?")),
                page(ROW.replace("taronga.org.au", "example.org")), DUBBO.replace("</html>", '<a rel="next"></a></html>')]:
        check(html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
