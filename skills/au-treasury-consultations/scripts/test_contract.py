#!/usr/bin/env python3
"""Offline Treasury index, paging, filter and error checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill


def invoke(args, replies, expected=0):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", side_effect=replies):
        code = cli.main(["search", *args, "--json"])
    data = json.loads(output.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_index():
    smoke_test.check_fixture()
    first = ("Showing results 1 to 1 of 2" + smoke_test.card("open")
             + '<a href="?page=1" rel="next">Next</a></html>')
    last = "Showing results 2 to 2 of 2" + smoke_test.card("closed") + "</html>"
    with patch.object(cli, "PAGE_SIZE", 1):
        data = invoke(["--pages", "2", "--status", "closed", "CGT"], [first, last])
        assert data["meta"]["paging_complete"] and data["meta"]["scanned"] == 2
        assert data["meta"]["matches"] == 1 and data["results"][0]["closes"] == "2026-12-15"
        undated = last.replace(smoke_test.card("closed"), smoke_test.card("undated"))
        mixed = invoke(["--pages", "2"], [first, undated])
        assert mixed["meta"]["paging_complete"] and mixed["meta"]["scanned"] == 2
        older = mixed["results"][1]
        assert older["opens"] is None and older["closes"] is None and "unknown" in older["warning"]
        assert mixed["meta"]["warnings"] and mixed["meta"]["latest_data"] == "2026-12-21"
        alone = invoke(["--page", "2", "--status", "open"], [undated])
        assert "latest_data" not in alone["meta"] and alone["meta"]["warnings"]
        invoke([], [first.replace("<time ", "<span ")], 6)
        data = invoke(["--page", "2"], [last])
        assert data["meta"]["source_url"].endswith("?page=1") and not data["meta"]["paging_complete"]
        data = invoke(["nonexistent"], [first])
        assert data["meta"]["warnings"] and not data["results"] and data["meta"]["next_page"] == 2
        stale = first.replace("2026", "2006").replace("2027", "2007")
        assert "unknown" in invoke([], [stale])["results"][0]["warning"]
        for body in ("", first[:-10], first.replace("1 to 1", "1 to 2"), first.replace("Open", "Closed"),
                     first.replace("2027-02-05", "2027-02-06"), first.replace("datetime=", "missing=")):
            invoke([], [body], 6)
        for bad in (first, last.replace("of 2", "of 3"), last.replace("c2026-825256", "c2026-810866")):
            invoke(["--pages", "2"], [first, bad], 6)
        invoke(["--status", "missing"], [], 2)
        invoke(["--page", "0"], [], 2)
        invoke([], [cli.nzfetch.Blocked("403")], 4)
        invoke([], [cli.nzfetch.FetchError("timeout")], 5)
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        assert invoke(["--pages", "2"], [first, limited], 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        report["checks"].append("Treasury cards, dates, paging, filters and failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
