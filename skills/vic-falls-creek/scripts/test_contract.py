#!/usr/bin/env python3
"""Offline coverage for the yearless report and status icons."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import LIFT, RUN, fixture, page
from contract_test import audit_skill


class Fixed(datetime):
    @classmethod
    def now(cls, tz):
        return cls(2026, 12, 24, tzinfo=tz)


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli, "datetime", Fixed), patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    second = LIFT.replace("Example", "Another").replace("fa-times", "fa-check")
    data = check("lifts", "--name", "ANOTHER", html=page(rows=LIFT + second))
    assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["reported_status"] == "Open"
    park = "<tr><td><i class='fal fa-minus circle'></i></td><td>Park</td></tr>"
    parks = page("parks", park).replace("Closed", 'Closed <i class="fal fa-minus circle"></i>On-hold')
    assert check("parks", html=parks)["results"][0]["reported_status"] == "On-hold"
    for args in [("wind",), ("lifts", "--name", "absent"), ("runs", "--name", " ")]:
        check(*args, expected=2)
    for broken in [LIFT.replace("fa-times", "fa-new"), LIFT.replace("Chair", "\ufffd"),
                   LIFT.replace("8:30", "8:79"), LIFT.replace("<tr>", "<tr hidden>")]:
        meta = check("lifts", html=page(rows=broken + second))["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
    for pair in [(LIFT, LIFT.replace("fa-times", "fa-check")), (LIFT, LIFT)]:
        for first, last in [pair, pair[::-1]]:
            conflict = page(rows=first + second + last)
            d = check("lifts", html=conflict)
            assert d["meta"]["partial"] and d["meta"]["skipped_count"] == 2
            assert [r["name"] for r in d["results"]] == ["Another Chair"]
            check("lifts", "--name", "example", html=conflict, expected=6)
    hidden = page("runs", RUN).replace("<tbody ", "<tbody hidden ", 1)
    runs = check("runs", html=hidden)
    assert runs["meta"]["partial"] and runs["meta"]["skipped_count"] == 1
    assert [r["level"] for r in runs["results"]] == ["Blue Level", "Black Level"]
    for bad in [page().replace("<table>", '<table style="display:none">'),
                page().replace("<tbody ", "<tbody hidden "), "", page(rows=""), page()[:-10], page().replace("Closed", "Other"),
                page().replace("Thu 24", "Thu 39"), page().replace("<th>Status", "<th>Icon"),
                page().replace("</html>", '<a rel="next">Next</a></html>'),
                page().replace("</html>", '<!--><a href="/more">Next</a><!-- --></html>'),
                page().replace("</html>", '<a href="/more"><span>Next</span></a></html>')]:
        check("lifts", html=bad, expected=6)
    check("runs", html=page("runs", RUN.replace("fa-check", "unknown")), expected=6)
    stale = page().replace("Thu 24", "Wed 23")
    assert "stale" in check("lifts", "--name", "absent", html=stale, expected=2)["meta"]["warnings"][0]
    old = check("lifts", html=page().replace("Thu 24", "Wed 23"))["meta"]
    assert old["partial"] and old["warnings"]
    with patch.object(cli, "ZoneInfo", side_effect=cli.ZoneInfoNotFoundError("missing")):
        check("parks", expected=3)
    check("lifts", expected=4, failure=cli.nzfetch.Blocked("403"))
    check("lifts", expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check("parks", expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
