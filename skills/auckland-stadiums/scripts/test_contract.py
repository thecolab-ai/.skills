#!/usr/bin/env python3
"""Check ranges, repeated titles, missing and inaccessible listings."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    check(None, 2, " ")
    check(None, 2, "--foo")
    check(page, 2, "Not here")
    result = check(page, 0, "hikoi")
    meta = result["meta"]
    assert meta["listed"] == meta["total"] == 2 and meta["paging_complete"]
    assert meta["latest_data"] is None and "Past listing" in meta["warnings"][-1]
    row = check(page, 0, "park")["results"][0]
    assert row["url"] == cli.ROOT + "/event/test-two" and row["start"] == row["end"] == "2020-03-14"
    assert cli.dates("05 March - 27 August 2027") == ("2027-03-05", "2027-08-27")
    assert cli.dates("17 October 2026 - 08 May 2027") == ("2026-10-17", "2027-05-08")
    for bad in ("", page[:-20], page + page, page.replace("14 March", "31 February"),
                page.replace("08 -", "13 -"), page.replace("test-two", "test-one"),
                page.replace("test-two", "../test"), page.replace("location", "area"),
                page.replace("Test Park", ""), page.replace("Test Park", "Test Park</p><p>Postponed"),
                page.replace("event-date", "date"), page.replace("</html>", '<a rel="next"></a></html>'),
                page[:page.index('<article')] + "</section></html>"):
        check(bad, 6, "Arena")
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "repeated titles", "pagination", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
