#!/usr/bin/env python3
"""Offline CLI contract and ATO company tax checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures


def invoke(args, source, expected):
    options = {"side_effect": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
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
            assert fetch.call_count == len(source)
        return result


def check():
    index, page = check_fixtures()
    args = ["2025-26"]
    result = invoke(args, [index, page], 0)
    assert result["meta"]["latest_data"] == "2026-06-24" and result["meta"]["total"] == 3
    assert result["meta"]["source_url"].endswith("tax-rates-2025-26")
    company, nfp, base = result["results"]
    assert [b["rate_percent"] for b in company["bands"]] == ["25", "30"]
    assert [b["rate_percent"] for b in nfp["bands"]] == ["Nil", "55", "30"]
    assert "above $416" in nfp["note"] and "above $915" in nfp["note"]
    assert "above $416" in base["note"] and "$762" in base["note"]
    printed = page.replace("Last updated", "Published").replace("<strong>Note 5:</strong>", "Note 5:")
    assert invoke(["2025–26"], [index, printed], 0)["meta"]["date_label"] == "Published"
    for year in ("", "2024-26", "2020-21", "unknown"):
        invoke([year], None, 2)
    invoke(["2026-27"], [index], 2)
    for bad in ("", index + index, index.replace("202122", "202124"),
                index.replace("</html>", '<a rel="next">Next</a></html>')):
        invoke(args, [bad], 6)
    for bad in ("", page + page, page[:-70], page.replace("25</p>", "</p>"),
                page.replace("2025–26", "2024–25"), page.replace("Rate (%)", "Tax"),
                page.replace("above $416", "above $419"), page.replace("$417", "$416", 1),
                page.replace("$916", "$918"), page.replace("Note 6:", "Note 5:"),
                page.replace("24 June 2026", "24 June 2030"), page.replace("Nil", "unknown")):
        invoke(args, [index, bad], 6)
    invoke(args, [cli.nzfetch.Blocked("refused")], 4)
    invoke(args, [index, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, [index, limited], 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-company-tax-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
