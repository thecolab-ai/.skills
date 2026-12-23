#!/usr/bin/env python3
"""Check errors and undated schedule completeness offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import CIVIC, UPPER, fixtures


def run(code, park="civic", page=CIVIC, error=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=error) as get:
        result = cli.read([park, "--json"])
    assert result.get("error", {}).get("code", 0) == code, result
    assert result["meta"]["source_url"] and result["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        get.assert_not_called()
    if code:
        assert not result["results"]
    return result


def check():
    fixtures()
    data = run(0)
    assert data["meta"]["currency"] == "NZD" and data["meta"]["page_date"] is None
    assert data["meta"]["time_zone"] == "Pacific/Auckland" and data["meta"]["paging_complete"]
    run(2, "airport")
    run(6, page="")
    run(6, "victoria")
    for field in ("</html>", "Public holidays", "Monday to Friday", "7am to 6pm", "Closed",
                  "Operating hours", "2 hours: $2", "3 hours:", "5 or more hours", "Address", "</p>"):
        run(6, page=CIVIC.replace(field, "", 1))
    for field in ("items=", "&quot;", "then $2", "<p>Example access restriction.</p>"):
        run(6, "upper-queen", UPPER.replace(field, "", 1))
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(4, error=limited)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    check()
    print("[PASS] fixture rate thresholds, hours, restrictions and errors")
