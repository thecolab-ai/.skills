#!/usr/bin/env python3
"""Check calendar boundaries, dates, disagreement and incomplete notices."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args, now="2026-12-10"):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        with patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(now)
            with redirect_stdout(io.StringIO()) as output:
                assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    check(None, 2, "--line", " ")
    check(None, 2, "--date", "2027-02-29")
    check(page, 2, "--line", "Absent")
    check(page, 2, "--date", "2026-12-02")
    pair = check(page, 0, "--date", "2027-01-01", "--line", "TEST")
    assert pair["meta"]["total"] == 2 and pair["meta"]["listed"] == 4 and pair["meta"]["paging_complete"]
    first, last = pair["results"]
    assert first["month"] == "2026-12" and last["month"] == "2027-01"
    assert first["warning"] and first["overlap_dates"] == last["dates"] and len(last["dates"]) == 4
    assert first["calendar_url"].endswith("dec.pdf") and last["calendar_url"].endswith("jan.pdf")
    one = check(page, 0, "--date", "2026-12-08")
    notice, = one["results"]
    assert notice["dates"] == ["2026-12-01", "2026-12-08", "2026-12-09"]
    assert "past dates" in one["meta"]["warnings"][-1]
    assert notice["line_notes"] and notice["kind"] == "Night works"
    assert not first["line_notes"] and not last["line_notes"], first["line_notes"]
    check(page, 6, now="2027-02-02")
    check(page, 6, now="2026-10-25")
    for bad in ("", page[:-20], page + page, page.replace("Wednesday 9", "Tuesday 9"),
                page.replace("Test line", "Test"), page.replace("dec.pdf", "other.html"),
                page.replace("Closed at C after 8pm.", ""), page.replace("Tuesday 8", "Tuesday 1"),
                page.replace("Partial closure:", "New type"), page.replace("Night works:", "Other:"),
                page.replace("<hr>", '<a rel="next">Next</a>'), page.replace("<hr>", "<p>Monday 1 February</p>"),
                page.replace("<ul>", "<ol>", 1)):
        check(bad, 6)
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "overlap", "coverage", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
