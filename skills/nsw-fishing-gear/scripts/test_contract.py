#!/usr/bin/env python3
"""Offline tests for NSW recreational gear."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from unittest.mock import patch

from smoke_test import PAGES, ROOT, TODAY, cli, fixtures
from contract_test import audit_skill


def invoke(source, code, *args):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
            patch.object(cli.nzfetch, "fetch_text", side_effect=[source]):
        clock.now.return_value = datetime.combine(TODAY, datetime.min.time())
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    for water, page in PAGES.items():
        data = invoke(page, 0, water)
        assert data["meta"]["source_url"] == cli.BASE + water
        assert data["meta"]["paging_complete"] and not data["meta"]["partial"]
        assert data["meta"]["returned"] == len(data["results"]) == data["meta"]["total"]
        old = invoke(page.replace("2026", "2024"), 0, water)
        assert "12 months old" in old["meta"]["note"]
        for bad in ("", page[:-10], page.replace("</html>", '<a href="/two"><span>Next</span></a></html>'),
                    page.replace("<h1>", '<a rel="next"><h1>'),
                    # A browser ends "<!-->" at once, so this link is shown.
                    page.replace("</html>", '<!--><a href="/two">Next</a><!-- -->' + "</html>"),
                    page.replace("2026", "2027"),
                    page.replace("Maximum", "Minimum", 1), page.replace("<h4 ", "<h4 hidden ", 1),
                    page.replace("Prohibited", "Unknown"), page.replace("<tr>", "<tr hidden>", 1)):
            invoke(bad, 6, water)
        invoke(re.sub(r"<tr><td.*?</tr>", "", page, count=1), 6, water)
        damaged = invoke(page.replace("<td ", "<td hidden ", 1), 0, water)
        assert damaged["meta"]["partial"] and damaged["meta"]["skipped_count"] == 1
        assert damaged["results"] == data["results"][1:]
    page = PAGES["saltwater"]
    for value in ("", "TBC", "<del>2 traps</del>"):
        data = invoke(page.replace(">2 traps<", f">{value}<"), 0, "saltwater")
        assert "Crab trap" in data["meta"]["skipped"][0] and len(data["results"]) == 11
    invoke(page.replace("# This gear", ""), 6, "saltwater")
    fresh = PAGES["freshwater"]
    detail_rows = re.findall(r"<tr\b[^>]*>\s*<th\b.*?</tr>", fresh.split("</table>", 1)[1], re.S)
    assert len(detail_rows) == 23
    for row in detail_rows:
        err = invoke(fresh.replace(row, "", 1), 6, "freshwater")
        assert "Missing gear requirements" in err["error"]["message"]
    invoke(fresh.replace("headers=\"table67657r7c1\"", "headers=\"wrong\""), 6, "freshwater")
    invoke(page, 6, "freshwater")
    invoke(page, 2, "unknown")
    invoke(cli.nzfetch.FetchError("timeout"), 5, "freshwater")
    invoke(cli.nzfetch.Blocked("403"), 4, "saltwater")
    limited = invoke(cli.nzfetch.RateLimited("429", retry_after="45"), 4, "saltwater")
    assert limited["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixtures()
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
