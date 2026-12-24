#!/usr/bin/env python3
"""Offline fixture integrity, time zone and failure checks."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, ROOT, fixtures


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 22, 18, tzinfo=timezone.utc).astimezone(tz)


def check(code, *args, page=PAGE):
    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    with patch.object(Clock, "now", return_value=datetime(2028, 1, 1)):
        assert "Stale" in check(0)["meta"]["notice"]
    by_club = check(0, "--club", "swan districts", "--competition", "WAFLW")
    assert by_club["meta"]["returned"] == 1 and by_club["results"][0]["bye"]
    assert by_club["meta"]["paging_complete"] and by_club["meta"]["total"] == 3
    for args in (("--club", "Perth"), ("--club", " "), ("--competition", "other"), ("--page", "2")):
        check(2, *args)
    for old, new in (("</html>", ""), ("<html>", '<a rel="next">'), ("<tr>", "<th>"),
                     ('"2027"', '"2030"'), ('"matches"', '"missing"'), ("start_datetime", "other")):
        check(6, page=PAGE.replace(old, new))
    for old, new in (("11:15:00", "26:15:00"), ('"home": 21', '"home": -1'),
                     ("West Perth", ""), ("2027-03-25", "2024-03-25")):
        broken = PAGE.replace(old, new, 1)
        m = check(0, page=broken)["meta"]
        assert m["partial"] and m["returned"] == 2 and m["skipped"] == ["league Round 1 row 1"]
        check(6, "--club", "West Perth", page=broken)
    played = PAGE.replace(", 0, 0, false,", ", 85, 72, true,", 1)
    first = check(0, page=played)["results"][0]
    assert first["completed"] and first["home_q4_points"] == 85 and first["away_q4_points"] == 72
    check(6, page="")
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    limited = check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))
    assert limited["error"]["retry_after"] == "45"
    print(json.dumps(report))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
