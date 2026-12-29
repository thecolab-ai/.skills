#!/usr/bin/env python3
"""Offline ticket labels, operating hours and response failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(code=0, page=SAMPLE, key="tram"):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=[page]):
        result = cli.main([key, "--json"])
    data = json.loads(output.getvalue())
    assert result == code and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.BASE)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke()
    assert data["meta"]["page_modified"] == "2026-12-21T20:23:14+00:00"
    invoke(6, SAMPLE.replace("article:modified_time", "missing"))
    invoke(6, SAMPLE.replace("2026-12-21", "2026-02-31"))
    assert data["meta"]["total"] == data["meta"]["returned"] == 4 and data["meta"]["paging_complete"]
    assert data["results"][2]["listed_price"] == "Free" and "children" in data["meta"]["ticket_terms"]
    invoke(2, key="bad")
    invoke(6, key="punting")
    invoke(6, "")
    for old, new in (("25 Dec", "24 Dec"), ("Adult", "Paying"), ("NZ$12", ""), ("NZ$6", "NZ$6+"),
                     ("</html>", ""), ("</html>", '<a rel="next">more</a></html>'),
                     ("</html>", "<a rel='next' href='?page=2'>more</a></html>"),
                     ("</html>", '<a href="?page=2">Next page</a></html>'), ("test final tram 2:30pm", "test final tram"),
                     ("supervise", ""), ("8am-6pm", ""), ("May-Sep", "May"), ("*Child age", "")):
        invoke(6, SAMPLE.replace(old, new))
    # The live page dropped the Christmas paragraph after 25 December 2026.
    note = "<p>Christmas Day test final tram 2:30pm</p>"
    assert SAMPLE.count(note) == 1
    later = invoke(page=SAMPLE.replace(note, ""))
    assert later["results"] == data["results"] and later["meta"]["hours"] == data["meta"]["hours"]
    assert later["meta"]["additional_notes"] == data["meta"]["additional_notes"][1:]
    assert "no separate Christmas final departure" in later["meta"]["warning"]
    invoke(6, SAMPLE.replace(note, note * 2))
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("timeout"))
    data = invoke(4, cli.nzfetch.RateLimited("429", retry_after="60"))
    assert data["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("prices, missing exception, seasonal dates, changed attraction and network errors")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
