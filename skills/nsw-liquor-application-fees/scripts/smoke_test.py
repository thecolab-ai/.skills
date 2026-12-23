#!/usr/bin/env python3
"""Check NSW liquor licence form groups, fee markers and source availability."""
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/fees.html").read_text()
    now = date(2026, 12, 23)
    rows, m = cli.parse(page, now)
    assert len(rows) == 24 and not m["partial"] and m["latest_data"] == "2026-03-15"
    assert m["page_modified"] == "2026-09-04" and len(m["terms"]) == 3
    assert "over a year" in cli.parse(page, date(2027, 5, 1))[1]["warning"]
    assert rows[0]["fees"]["Total application fee"] == "$483"
    assert rows[2]["application"]["Form ID"] is rows[-3]["application"]["Form ID"] is None
    assert rows[5]["application"]["Form ID"] == "AM0321\nAM0322"
    assert rows[5]["application"]["Licence type"] == "Hotel\nPackaged"
    assert rows[6]["application"]["Form ID"] == "AM0020B" and rows[7]["application"]["Form ID"] == "AM0020S"
    assert rows[7]["application"]["Description"] == "Small bar"
    assert rows[9]["application"]["Preceding case excluded"] == rows[8]["application"]["Authorisation type"]
    assert rows[10]["fees"]["Total application fee"] == "$0"
    assert rows[-3]["application"]["Group"] == "Hotels"
    assert rows[-2]["fees"]["Processing fee #"] == "Same as application fee"
    assert rows[-1]["fees"]["Total application fee"] == "$100*"
    with patch.object(cli.nzfetch, "fetch_text", return_value=page):
        assert len(cli.lookup(["transfers", "--match", "am0322"])["results"]) == 3
        assert len(cli.lookup(["--match", "late fee"])["results"]) == 2
        for args in (["bad"], ["--match", "unknown"], ["--match", " "], ["--next"]):
            assert cli.lookup(args)["error"]["code"] == 2
    for damaged in (page.replace("$295", ""), page.replace("$295", "<del>$295</del>"),
                    page.replace("Small Bar", "Small &#xfffd;ar"), page.replace("AM0040", "AM0"),
                    page.replace("<td>$301</td>", "")):
        partial, meta = cli.parse(damaged, now)
        assert meta["partial"] and len(partial) == 23 and meta["skipped_count"] == 1
    partial, meta = cli.parse(page.replace("AM0322", "AM03�2"), now)
    assert meta["skipped_count"] == 3 and not any(r["category"] == "transfers" for r in partial)
    repeat = "<tr><td>Small Bar</td><td>APP200 / AM0245</td><td>$188</td><td>$295</td><td>$490</td></tr>"
    partial, meta = cli.parse(page.replace("</tbody>", repeat + "</tbody>", 1), now)
    assert len(partial) == 23 and meta["skipped_count"] == 2
    for broken in ("", page[:-10], page.replace("</html>", '<a rel="next"></a></html>'),
                   page.replace("2026-09-04", "2099-01-01"), page.replace("Total application fee", "Other fee", 1),
                   page.replace("GST", "other"), page.replace('rowspan="6"', 'rowspan="9"'),
                   page.replace("Limited licences", "Other licences"), page.replace("CPI", "&#xfffd;")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=broken):
            assert cli.lookup([])["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc):
            failure = cli.lookup([])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: form groups, conditions, columns, conflicts, dates and outages")
    data = cli.lookup([])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP] live", data["error"]["message"])
            return 0
        print("[FAIL] live", data["error"])
        return 1
    assert not data["meta"]["partial"] and len(data["results"]) == 77
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
