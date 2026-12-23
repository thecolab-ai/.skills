#!/usr/bin/env python3
"""Offline council notice tests."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, DAY, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, page=SAMPLE, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime.combine(DAY, datetime.min.time())
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected and "status" not in data, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if expected:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke("--find", "VALLEY")
    assert data["meta"]["page_footer_over_year_old"] and data["meta"]["total"] == 3
    assert data["meta"]["returned"] == 1 and data["meta"]["paging_complete"]
    assert "until further notice" in data["results"][0]["notice_lines"][0]
    assert invoke("--find", "south")["results"][0]["label_timing"] == "undated"
    assert cli.timing("25 December 2024", DAY) == "future label"
    assert cli.timing("April 2021 to May 2022", DAY) == "past label"
    for query in ("", "missing"):
        invoke("--find", query, expected=2)
    for page in ("", SAMPLE[:-15], SAMPLE.replace("December", "Dec"), SAMPLE.replace("21 December", "32 December"),
                 SAMPLE.replace("April 2025", "April 2024"), SAMPLE.replace("2023-12", "2025-12"),
                 SAMPLE.replace("listpage-item__text", "new", 1), SAMPLE.replace("</li>", "", 1),
                 SAMPLE.replace("Second item", "Example works"), SAMPLE.replace("/assets/", "https://other.invalid/"),
                 SAMPLE.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(expected=6, page=page)
    invoke(expected=4, failure=cli.nzfetch.Blocked("403"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("notice dates, footer, headings, lists, external URLs and network failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
