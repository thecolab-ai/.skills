#!/usr/bin/env python3
"""Check an offline calendar, then one public course."""
import calendar
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli


def fixtures():
    src = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    sample = json.loads(src.read_text(encoding="utf-8"))
    slug = "ex101-example"
    url = cli.BASE + slug + "/"
    cells = [sample["offered"]] + [sample["unavailable"].replace("MONTH", m) for m in calendar.month_abbr[2:]]
    template = (f'<html><link rel="canonical" href="{url}"><meta name="op_externalcode" content="EX101">'
                '<meta name="op_title" content="Example"><h1 class="hero-block__heading--text Course">Example</h1>'
                '<h2>EX101</h2>' + sample["costs"] + '<li class="availability-bar" role="listitem"><table class="coure-availabilities-table">'
                '<caption>Monthly course availability for upcoming periods</caption><tr>{}</tr></table></li></html>')
    page = template.format("".join(cells))

    def check(code, body=page, arg=slug, year=2026):
        answer = (body.encode(), {}, url) if isinstance(body, str) else body
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_bytes", side_effect=[answer]) as fetch:
            clock.now.return_value = datetime(year, 12, 24, tzinfo=cli.NZ)
            doc = cli.lookup([arg, "--json"])
            if code == 2 and isinstance(body, str):
                fetch.assert_not_called()
        assert doc.get("error", {}).get("code", 0) == code, doc
        assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith(cli.BASE)
        return doc

    doc = check(0, arg=url)
    assert doc["meta"]["costs"] == {"NZ Domestic": "$0", "NZ International": "$1,004"}
    assert not doc["meta"]["partial"] and len(doc["results"]) == 12
    assert doc["results"][0]["enrol_by"] == "21 Dec 2026" and doc["results"][1]["course_starts"] is None
    rotated = check(0, template.format("".join(cells[-2:] + cells[:-2])))
    assert rotated["results"][0]["month"] == "2026-11" and rotated["meta"]["calendar_through"] == "2027-10"
    assert check(0, year=2028)["meta"]["warnings"]
    for bad in ("", "EX101", "../x", "https://example.org/ex101-example/", url + "?x=1"):
        check(2, arg=bad)
    for bad in ("", page[:-10], page.replace(cells[-1], ""), page.replace("Year 2027", "Year 2026"),
                page.replace("EX101</h2>", "EX102</h2>"), page.replace("</html>", '<a rel="next"></a></html>')):
        check(6, bad)
    for old, new in (("9 Jan", "9 Feb"), ("18 Apr", "31 Apr"), ("21 Dec 2026", "21 Jan 2027"),
                     ("Course ends", "Duration"), ("Jan - available", "Jan - not available"),
                     ("Feb - not available", "Mar - not available"), ("<td ", "<td hidden ")):
        m = check(0, page.replace(old, new, 1))["meta"]
        assert m["returned"] == 11 and m["partial"] and m["skipped_count"] == 1
    for bad in ("", "$1,04", "<del>$1,004</del>", '<i style="display:none">$1,004</i>'):
        m = check(0, page.replace("$1,004", bad))["meta"]
        assert m["partial"] and m["costs"]["NZ International"] is None
    for attr in ('hidden', 'style="text-decoration:line-through"', 'style="display:none"'):
        page_withdrawn = page.replace('<li class="cost"', f'<li {attr} class="cost"')
        m = check(0, page_withdrawn)["meta"]
        assert m["partial"] and m["returned"] == 12 and not any(m["costs"].values())
        check(6, page.replace("<tr>", f"<tr {attr}>"))
        check(6, page.replace('<li class="availability-bar"', f'<li {attr} class="availability-bar"'))
    single = sample["costs"].rsplit('<div class="costamount">', 1)[0] + "</div></li>"
    single = single.replace('class="costamount"', 'class="costamount costamount--single-line"')
    domestic = page.replace(sample["costs"], single.replace("$0", "$1,015"))
    m = check(0, domestic)["meta"]
    assert m["partial"] and m["costs"] == {"NZ Domestic": "$1,015", "NZ International": None}
    assert m["returned"] == 12 and m["warnings"] == ["NZ International cost unknown."]
    assert check(0, domestic.replace("$1,015", "<del>$1,015</del>"))["meta"]["costs"]["NZ Domestic"] is None
    assert check(0, page.replace(sample["costs"], ""))["meta"]["costs"]["NZ Domestic"] is None
    check(2, cli.nzfetch.UnexpectedReply("HTTP 404 from " + url))
    check(4, cli.nzfetch.Blocked("challenge"))
    check(5, cli.nzfetch.FetchError("timeout"))
    assert check(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="40"))["error"]["retry_after"] == "40"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture calendar, fees and failures")
    data = cli.lookup(["accy5101-introduction-to-accounting-and-taxation"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP]", data["error"]["message"])
    elif "error" in data:
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    else:
        assert data["meta"]["paging_complete"] and data["results"]
        print("[PASS] live course months", data["meta"]["returned"], data["meta"]["skipped"])
