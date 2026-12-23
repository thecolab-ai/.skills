#!/usr/bin/env python3
"""Offline museum calendar, filtering and failure checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/week.html").read_text(encoding="utf-8")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", cli.SOURCE)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


@patch.object(cli, "today", return_value=date(2026, 12, 23))
def check_fixture(clock):
    data = invoke(0, PAGE)
    rows = data["results"]
    assert len(rows) == data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert data["meta"]["latest_data"] == "2026-12-23" and data["meta"]["week_end"] == "2026-12-29"
    assert data["meta"]["currency"] == "NZD" and data["meta"]["time_zone"] == "Pacific/Auckland"
    assert rows[1]["details"][-1] == "$30 PER PERSON, $27 PER MEMBER"
    row, = invoke(0, PAGE, "--query", "maori")["results"]
    assert row["event_type"] == "Māori" and row["details"] == ["Twice daily", "11AM & 1:30PM"]
    partial = invoke(0, PAGE.replace("of 2", "of 18"))["meta"]
    assert "Partial" in partial["warning"] and not partial["paging_complete"]
    invoke(2, PAGE, "--query", "no event matches")
    invoke(2, PAGE, "--query", "  ")
    invoke(6, "")
    for old, new in (("</main>", ""), ("2 of 2", "3 of 3"), ("2 of 2", "0 of 0"),
                     ("__subtitle", "__moved"), ("</ul>", ""), ("29 December", "28 December"),
                     ("/visit/", "//invalid/"), ("<main>", '<main><a rel="next">Next</a>')):
        invoke(6, PAGE.replace(old, new))
    clock.return_value = date(2026, 12, 25)
    assert "passed" in invoke(0, PAGE)["meta"]["warning"]
    clock.return_value = date(2026, 12, 30)
    invoke(6, PAGE)
    clock.return_value = date(2026, 12, 22)
    invoke(6, PAGE)


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] weekly dates, details, matched and partial counts, network failures")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
