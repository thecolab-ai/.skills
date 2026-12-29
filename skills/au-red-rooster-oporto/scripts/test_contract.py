#!/usr/bin/env python3
"""Offline tests for schedule exceptions, locator identity and fetch failures."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture, page


def cases():
    doc = check_fixture()
    index, obj = doc["index"], doc["restaurant"]
    with patch.object(cli, "fetch_text") as fetch:
        for args in (["example", "find", "x"], ["oporto", "find", " "], ["red-rooster", "hours", "../x"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        fetch.return_value = index
        assert cli.request(["oporto", "find", "missing"])["error"]["code"] == 2
        details = dict(obj, telephone="+61000000000", hasDriveThroughService=False)
        fetch.side_effect = [index, page(details)]
        row, = cli.request(["oporto", "hours", "“ēxample”"])["results"]
        assert row["slug"] == "Example" and row["telephone"] == "+61000000000" and row["drive_through"] is False
        assert fetch.call_args.args[0] == obj["url"]
        labelled = index.replace(">Example</span>", ">Example S/C FoodCourt</span>")
        fetch.side_effect = [labelled, page(dict(obj, name="Oporto Example S/C FoodCourt"))]
        result = cli.request(["oporto", "hours", "Example S/C FoodCourt"])
        assert result["results"] and result["results"][0]["slug"] == "Example"
        assert fetch.call_args.args[0] == obj["url"]
        twin = '<a href="/locations/Other/">Example</a>'
        fetch.side_effect = [index.replace("</html>", twin + "</html>")]
        assert "Multiple" in cli.request(["oporto", "hours", "example"])["error"]["message"]
        fetch.side_effect = [index.replace("/Example/", "/Two-Words/"),
                             page(dict(obj, url=obj["url"].replace("/Example/", "/Two-Words/")))]
        assert cli.request(["oporto", "hours", "two–wōrds"])["results"][0]["slug"] == "Two-Words"
        for extra in ('<a href="/locations/basemenugen2/">Base Menu Gen 2 test</a>',
                      '<a href="/locations/broken">Broken</a>', '<a href="/locations/Broken/"></a>'):
            mixed = index.replace("</html>", extra + "</html>")
            fetch.side_effect = [mixed, mixed]
            result = cli.request(["oporto", "find", "example"])
            assert result["meta"]["skipped_count"] == 1 and result["meta"]["repeated_links"] == 1
            assert result["meta"]["partial"] and result["meta"]["returned"] == 1
            assert cli.request(["oporto", "find", "test"])["error"]["code"] == 6
        conflict = index.replace("Example</span>", "Different</span>", 1).replace("</html>", twin + "</html>")
        fetch.side_effect = [conflict]
        result = cli.request(["oporto", "find", "example"])
        assert result["meta"]["skipped_count"] == 2 and result["results"][0]["slug"] == "Other"
        for marker in ("Service unavailable", "<!--" + twin + "-->"):
            fetch.side_effect = [index.replace("</html>", marker + "</html>")]
            result = cli.request(["oporto", "find", "example"])
            if marker.startswith("Service"):
                assert result["error"]["code"] == 6
            else:
                assert result["meta"]["total"] == 1
        hours = Path(__file__).resolve().parents[1] / "tests/fixtures/empty-hours.json"
        fetch.side_effect = [index, page(dict(obj, **json.loads(hours.read_text())))]
        row, = cli.request(ARGS)["results"]
        assert row["hours"] == {} and row["unknown_days"] == cli.DAYS
        assert row["telephone"] is None and row["drive_through"] is None
        fetch.side_effect = [index.replace("</html>", "<a rel = 'next' href='?page=2'>Next</a></html>")]
        assert cli.request(["oporto", "find", "missing"])["error"]["code"] == 6
        for bad in (index.replace("</html>", ""), index.replace("</html>", '<a rel="next"></a></html>'),
                    index.replace("</html>", '<a rel="nofollow next" href="?page=2">Next</a></html>'),
                    index.replace("h1", "footer"),
                    index.replace("Example</span>", "Different</span>", 1)):
            fetch.side_effect = [bad]
            assert cli.request(ARGS)["error"]["code"] == 6
        for old, new, day in (("20:30", "28:30", "Saturday"), ("Monday", "Moonday", "Monday"),
                              ("Tuesday", "Monday", "Monday")):
            fetch.side_effect = [index, page(obj).replace(old, new)]
            result = cli.request(ARGS)
            assert result["meta"]["skipped_count"] == 1 and result["meta"]["skipped"][0].startswith("Schedule")
            assert result["results"][0]["hours"] and day in result["results"][0]["unknown_days"]
        periods = obj["openingHoursSpecification"]
        conflict = periods + [dict(periods[1], dayOfWeek="Monday")]
        fetch.side_effect = [index, page(dict(obj, openingHoursSpecification=conflict))]
        row, = cli.request(ARGS)["results"]
        assert "Monday" in row["unknown_days"] and set(row["hours"]) == {"Tuesday", "Saturday"}
        for old, new in (("opens", "other"), ("Example/", "Other/"), ("openingHoursSpecification", "hours"),
                         ("</html>", ""), ("addressRegion", "state")):
            fetch.side_effect = [index, page(obj).replace(old, new)]
            result = cli.request(ARGS)
            assert result["error"]["code"] == 6 and not result["results"], old
        fetch.side_effect = [index, cli.nzfetch.RateLimited("HTTP 429", retry_after="60")]
        assert cli.request(ARGS)["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def check_empty():
    index = check_fixture()["index"]
    prefix, links = index.split("<a", 1)
    locations = {"title": "Locations", "loc": "locations", "children": []}
    state = json.dumps({"props": {"pageProps": {"sitemapData": [locations]}}})
    empty = (prefix + '<a href="/locations/"><div><span>Locations</span></div></a><ul></ul>'
             + '<script id="__NEXT_DATA__" type="application/json">' + state + '</script></html>')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(index.encode(), "", "https://www.oporto.com.au/")):
        assert cli.request(["oporto", "find", "Example"])["error"]["code"] == 6
    with patch.object(cli, "fetch_text") as fetch:
        fetch.return_value = empty
        assert cli.request(ARGS)["error"]["code"] == 6
        for bad in (prefix + "</html>", empty.replace("[]", "[{}]"), empty.replace("</ul>", "Unavailable</ul>"),
                    empty.replace("</ul>", "<item" + links.split("</html>")[0] + "</ul>"),
                    empty.replace("</html>", "<a rel='next'></a></html>")):
            fetch.return_value = bad
            assert cli.request(ARGS)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("branch_identity_weekdays_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
