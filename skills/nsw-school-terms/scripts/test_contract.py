#!/usr/bin/env python3
"""Check year, divisions, calendar integrity and source failures offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures

FUTURE = (Path(__file__).resolve().parents[1] / "tests/fixtures/2028.html").read_text()
INDEX = cli.ROOT + "/future-and-past-nsw-term-and-vacation-dates"


def future(page=FUTURE, final=INDEX, first=None):
    replies = [first or cli.nzfetch.FetchError("HTTP 404 absent"), (page.encode(), "", final)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 27)
        result = cli.lookup(["2028", "--division", "western", "--json"])
        if not first:
            assert [c.args[0] for c in fetch.call_args_list] == [cli.ROOT + "/2028", INDEX]
        else:
            assert fetch.call_count == 1
        return result


def check_future():
    result = future()
    row, = result["results"]
    assert row["division"] == "western" and result["meta"]["source_url"] == INDEX
    assert result["meta"]["latest_data"] == "2026-10-21" and result["meta"]["partial"]
    assert not row["student_terms"] and not row["development_days"]
    assert "attendance" in result["meta"]["warning"]
    assert [r["start"] for r in row["published_terms"]] == [
        "2028-02-07", "2028-04-24", "2028-07-24", "2028-10-16"]
    assert row["holidays"][-1]["end"] == "2029-02-02"
    assert future(final=cli.ROOT)["error"]["code"] == 6
    assert future(final=INDEX + "/")["results"] == result["results"]
    hidden = FUTURE.replace("<ul>", "<!--<ul>").replace("</ul>", "</ul>-->")
    assert future(page=hidden)["error"]["code"] == 6
    assert future(first=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    for bad in (FUTURE.replace("2028 NSW", "2029 NSW"), FUTURE.replace("Term 2", "Other"),
                FUTURE.replace("Monday 7 February", "Tuesday 7 February"),
                FUTURE.replace("Friday 7 April", "Friday 14 April"), FUTURE + '<a rel="next">'):
        assert future(page=bad)["error"]["code"] == 6


def invoke(code, *args, page=SAMPLE, now=datetime(2026, 12, 23), final=cli.ROOT + "/2027"):
    out = io.StringIO()
    reply = page if isinstance(page, Exception) else (page.encode(), "", final)
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        clock.now.return_value = now
        assert cli.main(["2027", "--json", *args]) == code, out.getvalue()[:300]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    invoke(6, page=SAMPLE + "<a rel = 'NeXt' href='?page=2'>Next</a>")
    invoke(6, final=cli.ROOT)
    invoke(6, final=cli.ROOT + "/2026")
    result = invoke(0)
    assert invoke(0, final=cli.ROOT + "/2027/")["results"] == result["results"]
    invoke(6, final=cli.ROOT + "/2027/?page=2")
    hidden = SAMPLE.replace("<li>", "<!--<li>", 1).replace("</li>", "</li>-->", 1)
    invoke(6, "--division", "eastern", page=hidden)
    assert result["meta"]["total"] == 2 and not result["meta"]["stale"]
    assert invoke(0, "--division", "western")["results"] == result["results"][1:]
    assert invoke(0, "--division", "“Wēstern”")["results"] == result["results"][1:]
    assert invoke(0, "--division", "Eastern–division")["results"] == result["results"][:1]
    broken = SAMPLE.replace("Wednesday 3 February to", "Thursday 3 February to", 1)
    partial = invoke(0, page=broken)
    assert partial["results"] == result["results"][1:]
    assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
    assert "eastern" in partial["meta"]["skipped"][0] and partial["meta"]["total"] == 2
    invoke(6, "--division", "eastern", page=broken)
    check_future()
    assert invoke(0, now=datetime(2028, 1, 1))["meta"]["stale"]
    invoke(2, "--division", "central")
    invoke(6, now=datetime(2026, 11, 25))
    for old in ("2027 term dates", "Eastern division", "School holidays", "Western division",
                "Last updated", "Victoria/Queensland borders", "</html>"):
        invoke(6, page=SAMPLE.replace(old, "missing", 1))
    for old in ("Term 4", "</li>", "2028"):
        assert invoke(0, page=SAMPLE.replace(old, "missing", 1))["results"] == result["results"][1:]
        invoke(6, page=SAMPLE.replace(old, "missing"))
    invoke(6, page=SAMPLE + '<a rel="next">Next</a>')
    invoke(6, page=SAMPLE.replace("February to", "February until"))
    invoke(6, page=SAMPLE.replace("Friday 9 April", "Friday 16 April"))
    invoke(6, page="")
    invoke(4, page=cli.nzfetch.Blocked("403"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))
    invoke(2, page=cli.nzfetch.FetchError("HTTP 404 absent"))
    report["checks"].extend(["divisions", "calendar_dates", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
