#!/usr/bin/env python3
"""Exercise the timetable fixtures and one bounded live page."""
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
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def check_fixture():
    table = (FIXTURES / "table.html").read_text()
    titles = cli.DAYS[:6] + ["Direction Island &#8211; Thursday", "Direction Island &#8211; Saturday"]
    tables = "".join(table.format(title=t) for t in titles)
    page = (FIXTURES / "timetable.html").read_text().format(tables=tables)
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        code, data = invoke("--day", "thursday")
        m = data["meta"]
        assert not code and m["returned_rows"] == 4 and m["total_rows"] == 16
        assert m["paging_complete"] and not m["partial"] and "stale" in str(m["warnings"])
        assert m["fares"] == ["Ferry: $9.00 AUD one way", "Bus: $1.00 one way"]
        assert "except flight days" in m["bus_and_holiday_notes"][-1]
        assert data["results"][0]["departures"] == ["9:15am"]
        assert data["results"][-1]["table"] == "Direction Island – Thursday"
        assert data["results"][-1]["departures"] == ["11.05am", "1:30pm"]
        code, missing = invoke("--day", "Sunday")
        assert code == 2 and "Service unknown" in missing["error"]["message"] and missing["meta"]["total_rows"] == 16
        assert invoke("--day", "Sometimes")[0] == 2
    for bad in ("", page[:-12], page.replace("jetty", "pier"), page.replace("Monday", "Weekday"),
                page.replace("one way", "return"), page.replace("2005-", "2999-"),
                page.replace(table.format(title="Friday"), ""), page.replace("<td>", "<th>"),
                page + '<a rel="next">Next</a>',
                page.replace("</html>", '<a href="/two"><span>Next</span></a></html>'), page.replace("<p>&nbsp;</p>", "<p>Strike</p>")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert invoke()[0] == 6
    for bad in (page.replace("9:15am", "9:61am", 1), page.replace("<td></td>", "", 1)):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            code, data = invoke()
            assert not code and len(data["results"]) == 15
            assert data["meta"]["partial"] and data["meta"]["skipped_rows"] == ["Monday row 1"]
    # Every Friday row is unreadable, so Friday's service is not known to be absent.
    friday = table.format(title="Friday")
    with patch.object(cli.nzfetch, "fetch_text", return_value=page.replace(friday, friday.replace(" to ", " or "))):
        code, data = invoke("--day", "Friday")
        assert code == 6 and data["meta"]["skipped_rows"] == ["Friday row 1", "Friday row 2"]
        assert invoke("--day", "Sunday")[0] == 2
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: timetable, filters, partial and error handling")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    m = data["meta"]
    assert m["total_rows"] == len(data["results"]) + m["skipped_count"]
    assert any("Direction Island" in r["destination"] for r in data["results"])
    print(f"[PASS] live: {m['returned_rows']} rows, {m['skipped_count']} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
