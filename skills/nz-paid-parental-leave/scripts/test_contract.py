#!/usr/bin/env python3
"""Offline IRD rate period, schema and CLI tests."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"
TODAY = date(2026, 12, 24)


def run(group, *args, page=None, code=0, today=TODAY, final=None):
    if page is None:
        page = (FIXTURES / (group + ".html")).read_text(encoding="utf-8")
    reply = (page.encode(), "text/html", final or cli.ROOT + group) if isinstance(page, str) else page
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        result = cli.lookup([group, *args, "--json"], today)
    assert result["meta"]["retrieved_at"].endswith("Z")
    assert result.get("error", {}).get("code", 0) == code, result
    if code:
        assert result["results"] == []
    else:
        assert result["meta"]["source_url"] == cli.ROOT + group
        assert result["meta"]["latest_data"] == "2026-07-01"
    return result


def check_fixtures():
    emp, own = "employees", "self-employed"
    employee = run(emp)["results"][0]
    assert run(emp, final=cli.ROOT + emp + "/")["results"][0] == employee
    run(emp, final=cli.ROOT + own, code=6)
    assert employee["maximum_nzd_per_week"] == "811.05" and "minimum_nzd_per_week" not in employee
    assert run(emp, "--on", "2024-02-29")["results"][0]["maximum_nzd_per_week"] == "712.17"
    before = run(own, "--on", "2026-06-30")["results"][0]
    after = run(own, "--on", "2026-07-01")["results"][0]
    assert (before["minimum_nzd_per_week"], before["maximum_nzd_per_week"]) == ("235.00", "788.66")
    assert (after["minimum_nzd_per_week"], after["maximum_nzd_per_week"]) == ("239.50", "811.05")
    assert run(own, "--history")["meta"]["returned"] == 5
    for bad in ("2026-02-29", "2027-07-01", "2022-06-30", "20260701", "2026--07-01", ""):
        run(emp, "--on", bad, code=2)
    run("contractor", page="", code=2)
    run(emp, "--page", "2", code=2)
    run(emp, today=date(2027, 7, 1), code=2)
    assert "expired" in run(emp, "--history", today=date(2027, 8, 17))["meta"]["warning"]
    page = (FIXTURES / "self-employed.html").read_text()
    run(own, page=page.replace("</html>", "Service unavailable</html>"), code=6)
    with patch.object(cli, "fetch_page", return_value=page):
        alias = cli.lookup(["“Sēlf–Employed”", "--on", "2026–07–01"], TODAY)
        assert alias["results"] == [after]
    assert cli.group_name("Employee") == emp
    for group in (emp, own):
        notes = run(group)["meta"]
        assert "same" in notes["multiple_births"] and "separately" in notes["mixed_income"]
        assert "maximum paid" not in notes["mixed_income"]
    emp_page = (FIXTURES / "employees.html").read_text()
    broken = emp_page.replace("754.87", "unknown")
    assert len(run(emp, "--history", page=broken)["results"]) == 4
    run(emp, "--on", "2024-07-01", page=broken, code=6)
    broken_start = emp_page.replace("1 July 2024", "1 July 0000")
    assert len(run(emp, "--history", page=broken_start)["results"]) == 4
    duplicate = emp_page.replace("1 July 2024 to 30 June 2025", "1 July 2023 to 30 June 2024")
    assert len(run(emp, "--history", page=duplicate)["results"]) == 3
    assert run(emp, "--history", page=duplicate)["meta"]["skipped_count"] == 2
    run(emp, "--on", "2023-08-01", page=duplicate, code=6)
    # A bad amount for 2024 does not account for a missing 2023 row.
    gap = "\n".join(line for line in broken.splitlines() if "1 July 2023" not in line)
    run(emp, "--history", page=gap, code=6)
    run(own, page=page + '<a href="/2" rel="nofollow next">More</a>', code=6)
    run(own, page=page + "<p>Service&nbsp;unavailable</p>", code=6)
    for bad in (page.replace("235 a week", "235 monthly"), page.replace("788.66", "???"),
                page.replace("235 a week", "999 a week"), page.replace("June 2026", "June 2028", 1)):
        partial = run(own, "--history", page=bad)
        assert len(partial["results"]) == 4 and partial["results"][0] == after
        assert partial["meta"]["skipped_count"] == 1 and not partial["meta"]["paging_complete"]
        assert "2025" in partial["meta"]["skipped_rows"][0] and "2025" in partial["meta"]["warning"]
        assert run(own, page=bad)["results"] == [after]
        run(own, "--on", "2026-06-30", page=bad, code=6)
    run(own, page=page.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"), code=6)
    for bad in ("", page[:-10], page.replace("239.50", "999.00"), page.replace("811.05", "811."),
                page.replace("a week", "monthly"), page.replace("minimum", "maximum"),
                page + '<a rel="next">'):
        run(own, page=bad, code=6)
    run(emp, page=cli.nzfetch.FetchError("timeout"), code=5)
    run(emp, page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(emp, page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
