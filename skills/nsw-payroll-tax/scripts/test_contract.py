#!/usr/bin/env python3
"""Offline CLI contract and NSW payroll checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected, year=2026):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli, "fetch", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(year, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.URL)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    page = check_fixtures()
    args = ["monthly"]
    data = invoke(args, page, 0)
    assert data["meta"]["total"] == 3 and data["meta"]["latest_data"] == "2026-07-01"
    assert [r["days"] for r in data["results"]] == [28, 30, 31]
    assert invoke(["annual"], page, 0)["meta"]["returned"] == 2
    annual = invoke(["2025-26"], page, 0)
    assert annual["meta"]["returned"] == 1 and annual["meta"]["total"] == 2
    assert annual["results"][0]["tax_rate_percent"] == "4.21"
    for label in ("2025–26", "‘2025/26’", "2025 / 2026", "2025-2026"):
        assert invoke([label], page, 0)["results"] == annual["results"]
    for invalid in ("2025–27", "2025/1926", "2025/", " ’ "):
        invoke([invalid], None, 2)
    styled = page.replace("2026-27", "2026–27").replace("&ndash;", "—")
    assert "—" in invoke(["ĀNNUAL"], styled, 0)["results"][0]["tax_year"]
    assert "total Australian wages in a month" in data["meta"]["limits"]
    assert "financial year" in annual["meta"]["limits"]
    # A missing value cell must not hide a conflicting year or month length.
    duplicate = page.replace("1 July 2026 &ndash; 30 June 2027", "1 July 2025 &ndash; 30 June 2026")
    invoke(["2025-26"], duplicate.replace("<td>4.21%</td>", "", 1), 6)
    invoke(args, page.replace("<td> 30 </td><td> $148,630</td>", "<td> 31 </td>"), 6)
    invoke(args, "<html><h1>Service unavailable</h1><!--" + page + "--></html>", 6)
    invoke(args, page.replace("2026-27", "2026--27"), 6)
    for invalid in ("2025--26", "2025-/26", "2025-26-"):
        invoke([invalid], None, 2)
    for damaged in (page.replace("4.21%", "n.p.", 1), page.replace("$1,456,000", "", 1),
                    page.replace("1 July 2026 &ndash; 30 June 2027", ""),
                    page.replace("<td>4.21%</td>", "", 1)):
        result = invoke(["annual"], damaged, 0)
        assert result["results"] == annual["results"]
        meta = result["meta"]
        assert meta["partial"] and not meta["complete_page"] and meta["total"] == 2
        assert meta["skipped_count"] == 1 and "2026-27" in meta["skipped"][0]
        assert "2026-27" in invoke(["2026-27"], damaged, 6)["error"]["message"]
    monthly = invoke(args, page.replace("$151,918", ""), 0)
    assert monthly["results"] == data["results"][:2]
    assert monthly["meta"]["total"] == 3 and "31 days" in monthly["meta"]["limits"]
    assert monthly["meta"]["skipped_count"] == 1
    cross = invoke(["annual"], page.replace("> 30 <", "><"), 0)
    assert cross["meta"]["total"] == 2 and "30 days" in cross["meta"]["skipped"][0]
    with patch.object(cli, "fetch", return_value=damaged), patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["annual"]) == 0
        assert "Skipped 1" in out.getvalue() and "4.21%" in out.getvalue()
    invoke(["2001-02"], page, 2)
    invoke(args, page + '<a href="?page=2" REL = "nofollow next">More</a>', 6)
    invoke(["weekly"], None, 2)
    invoke(args, page, 6, 2027)
    leap = page.replace("2027", "2028").replace("2026", "2027").replace("2025", "2026")
    leap = leap.replace("2027-27", "2027-28")
    invoke(args, leap, 6, 2027)
    assert invoke(args, leap.replace("> 28 <", "> 29 <"), 0, 2027)["results"][0]["days"] == 29
    for broken in ("", page + page, page.replace("Tax rate", "Wages"), page.replace("4.21%", "n.p."),
                   page.replace("2026-27", "2025-26"), page.replace("2025", "2024"),
                   page.replace("$142,055", "$153,100"), "<html>" + page,
                   page.split("31 </td>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/#top")):
        assert cli.fetch(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "", url + "/other")):
        with TestCase().assertRaisesRegex(ValueError, "Redirect"):
            cli.fetch(url)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["nsw-payroll-tax", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
