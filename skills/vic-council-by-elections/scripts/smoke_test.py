#!/usr/bin/env python3
"""Check dates, ward labels, link attribution and page availability."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, args=(), page=PAGE, today=date(2026, 12, 23)):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
            data = cli.lookup(list(args), today)
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    all_events = check(0)
    assert all_events["meta"]["latest_data"] == "2026-10-28" and not all_events["meta"]["partial"]
    assert len(all_events["results"]) == all_events["meta"]["total"] == 7
    dates = check(0, ["Lockwood", "--year", "2026"])["results"]
    assert [r["date"] for r in dates] == ["2026-03-28", "2026-10-03"]
    assert "briars-ward" in check(0, ["briars"])["results"][0]["published_link"]
    assert "kinglake-ward" in check(0, ["Murrindindi"])["results"][0]["published_link"]
    assert check(0, ["--year", "2020", "--json"])["results"][0]["date"] == "2020-12-05"
    assert check(0, ["--year", "2017"])["results"][0]["event"] == "Countback"
    assert "six months" in check(0, today=date(2027, 6, 1))["meta"]["note"]
    for args in (["  "], ["--year", "26"], ["--year", "1998"], ["No such ward"]):
        check(2, args)
    for damaged in (PAGE.replace("28 March 2026", "31 April 2026"), PAGE.replace("28 March 2026", "28 March 2025"),
                    PAGE.replace("Lockwood Ward", "<del>Lockwood Ward</del>", 1),
                    PAGE.replace("By-election", "Unknown", 1), PAGE.replace("Greater Bendigo", "&#xfffd;", 1)):
        subset = check(0, page=damaged)
        assert len(subset["results"]) == 6 and subset["meta"]["skipped_count"] == 1
        check(6, ["Missing"], damaged)
    future = PAGE.replace("28 March 2026", "31 December 2026")
    current = check(0, ["Lockwood", "--year", "2026"], future)
    assert current["meta"]["partial"] and [r["date"] for r in current["results"]] == ["2026-10-03"]
    for tag in ("del", "s", "strike", 'div style="text-decoration:line-through"', "section hidden"):
        withdrawn = PAGE.replace("<table", f"<{tag}><table", 1).replace("</table>", f"</table></{tag.split()[0]}>", 1)
        remaining = check(0, page=withdrawn)
        assert remaining["meta"]["skipped"][0]["year"] == "2026" and len(remaining["results"]) == 3
        check(6, ["Lockwood"], withdrawn)
    columns = PAGE.replace("<th>Date</th>", "<th>Different</th>", 1)
    assert check(0, page=columns)["meta"]["total"] is None
    for bad in ("", PAGE[:-8], PAGE + '<a rel="next">', PAGE.replace("2026-10-28", "2027-01-01"),
                PAGE.replace(">2020</a>", ">2026</a>"), "<template>" + PAGE + "</template>"):
        check(6, page=bad)
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    assert check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, links, damaged rows and network failures")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "events")
