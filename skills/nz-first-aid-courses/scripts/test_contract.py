#!/usr/bin/env python3
"""Offline checks for the public course schedule."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, BODY, fixture


def invoke(code, body=BODY, args=ARGS, error=None, year=2026):
    out = io.StringIO()
    with (redirect_stdout(out), patch.object(cli, "datetime", wraps=datetime) as clock,
          patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=error)):
        clock.now.return_value = datetime(year, 12, 23)
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    fixture()
    assert invoke(0, args=["--options"])["meta"]["total"] == 2
    assert invoke(0)["meta"]["paging_complete"]
    row = "<tr class=u-inline-block--no-js data-hidden-item=hidden_room>" + BODY.split("<tr >")[1].split("</table>")[0]
    row = row.replace("04 Feb - 05 Feb, 2027", "08 July 2027").replace("Fri", "Thu")
    rows = invoke(0, BODY.replace("</table>", row + "</table>"))["results"]
    assert len(rows) == 2 and rows[-1]["end"] == "2027-07-08T15:30:00+12:00"
    invoke(6, year=2028)
    for old, new in (("</html>", ""), ("<th>Start", "<th>From"), ("Fri", "Sun"), ("$257.60", "TBC"),
                     ("course-date", "date"), ("<tr >", ""), ("</table>", ""), ("selected\",", "other\","),
                     ("</html>", '?page=2</html>'), ("04 Feb", "31 Feb")):
        invoke(6, BODY.replace(old, new))
    invoke(6, "")
    import re
    from contract_test import assert_empty_text
    invoke(6, BODY.split("<h3")[0] + "<script>" + BODY.split("<script>")[1])
    invoke(6, BODY.replace('class="course__location"', 'class="renamed"'))
    blank = re.sub(r"<tr >.*?</tr>", "", BODY, flags=re.S)
    empty = invoke(0, blank)
    with patch.object(cli.nzfetch, "fetch_text", return_value=blank):
        assert_empty_text(cli.main, ARGS, "Future dates and availability are unknown")
    # The live site shows this notice, with no venue tables, for a course not running in the region.
    notice = "<h3>Sorry but there are no results for the given date. However, other dates are available:</h3>"
    head, tail = BODY.split("<h3")[0], "<script>" + BODY.split("<script>")[1]
    unlisted = head.replace("<h2>", notice + "<h2>") + tail
    result = invoke(0, unlisted)
    assert result["results"] == [] and "No sessions listed" in result["meta"]["notice"]
    link = '<a class="next" href="/more">2</a></html>'
    for bad in (unlisted.replace(notice, f"<!--{notice}-->"), unlisted.replace(notice, f"<template>{notice}</template>"),
                unlisted.replace(notice, notice + "<p>Dates failed to load</p>"), unlisted.replace(notice, notice + "<div>"),
                unlisted.replace("</html>", link), blank.replace("</html>", link), BODY.replace("</html>", link),
                blank.replace("<h2>", "<p>Timetable unavailable</p><h2>")):
        invoke(6, bad)
    invoke(6, BODY.replace("</html>", link), args=["--options"])
    assert empty["results"] == [] and empty["meta"]["cost_nzd"] == "257.60"
    assert empty["meta"]["duration"] and "No sessions listed" in empty["meta"]["notice"]
    for args in ([], ARGS[:2], ["--region", "Unknown", *ARGS[2:]], [*ARGS[:3], "bad"],
                 [*ARGS, "--options"], [*ARGS, "--page", "2"]):
        invoke(2, args=args)
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
