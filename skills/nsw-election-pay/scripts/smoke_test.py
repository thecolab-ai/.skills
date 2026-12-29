#!/usr/bin/env python3
"""Check NSW hourly rates, election day packages and source failures."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli

PAGE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["page"]


def fixtures():
    def check(code, args=(), page=PAGE):
        with patch.object(cli, "read_page", side_effect=[page]):
            data = cli.lookup(list(args), today=date(2026, 12, 23))
        assert data.get("error", {}).get("code", 0) == code, data.get("error")
        return data

    result = check(0)
    assert result["meta"]["latest_data"] == "2026-11-19" and not result["meta"]["partial"]
    assert result["meta"]["total"] == 6 and len(result["results"]) == 6
    early = check(0, ["early"])["results"][0]
    assert early["rates"]["Hourly rate – Saturday"] == "$42.20" and early["package_conditions"] is None
    assert check(0, ["office"])["results"][-1]["role"] == "Senior Office Assistant, Check Count"
    day = check(0, ["day", "--json"])["results"]
    assert day[-1]["rates"]["*Total Election Day fee (excl. super, phone and mileage)"] == "$1,361.85"
    assert "successful completion" in day[0]["package_conditions"]
    check(2, ["other"])
    inactive = '<script type="text/template">' + PAGE.replace("</html>", "</script></html>")
    check(6, ["early"], inactive)
    for item in ("", "42.20", "$42.2", "<del>$42.20</del>", "$42.20&#xfffd;", "$42.20 or $45"):
        one = check(0, page=PAGE.replace("$42.20", item, 1))
        assert len(one["results"]) == 5 and one["meta"]["partial"] and one["meta"]["skipped_count"] == 1
    duplicate = PAGE.replace("Early Voting Centre Manager", "Election Official Early Voting")
    assert check(0, page=duplicate)["meta"]["skipped_count"] == 2
    for damaged in (PAGE.replace("successful completion", ""), PAGE.replace("excl.", "incl."),
                    PAGE.replace("meal allowance", "<s>meal allowance</s>")):
        check(6, ["day"], damaged)
        remaining = check(0, page=damaged)
        assert remaining["meta"]["total"] is None and len(remaining["results"]) == 4
    check(6, ["early"], PAGE.replace("Saturday", "Sunday", 1))
    for bad in ("", PAGE[:-8], PAGE.replace("2027 NSW", "2023 NSW"), PAGE + '<a rel="next">',
                PAGE.replace("19 November 2026", "19 November 2027")):
        check(6, page=bad)
    check(4, page=cli.nzfetch.Blocked("403"))
    check(5, page=cli.nzfetch.FetchError("timeout"))
    assert check(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: rates, package conditions, missing entries, network failures")
    data = cli.lookup([])
    if "error" in data:
        skip = data["error"]["code"] in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["results"] and data["meta"]["paging_complete"]
    print("[PASS] live", data["meta"]["latest_data"], data["meta"]["returned"], "roles")
