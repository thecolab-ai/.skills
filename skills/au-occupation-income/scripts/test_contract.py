#!/usr/bin/env python3
"""Offline CLI contract and source checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixtures, workbook


def invoke(args, source, expected):
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": (source, "", cli.URL)}
    with patch.object(cli.nzfetch, "fetch_bytes", **options) as fetch:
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
    raw = check_fixtures()
    args = ["261313"]
    data = invoke(args, raw, 0)
    assert data["meta"]["latest_data"] == "2023-24" and data["meta"]["paging_complete"]
    row, = data["results"]
    assert row["total_income"]["average_aud"] == "152103.52"
    assert row["taxable_income"]["median_aud"] == "134370.00"
    assert invoke(["Software   Engineer"], raw, 0)["results"] == [row]
    female = ["carpenter", "--sex", "female"]
    page = invoke(female + ["--limit", "1", "--offset", "1"], raw, 0)
    assert page["meta"]["total"] == 3 and page["meta"]["next_offset"] == 2
    assert page["results"][0]["salary_or_wages"]["median_aud"] == "52533.00"
    assert invoke(female + ["--offset", "2"], raw, 0)["meta"]["next_offset"] is None
    reduced = workbook(omit=6)
    assert invoke(female, reduced, 0)["meta"]["matches_without_sex_row"] == 1
    invoke(["331212", "--sex", "female"], reduced, 2)
    for bad in ([], [" "], ["2613"], ["261313", "--sex", "both"], ["x", "--limit", "51"],
                ["x", "--offset", "-1"]):
        invoke(bad, None, 2)
    invoke(["unknown occupation"], raw, 2)
    invoke(["carpenter", "--offset", "3"], raw, 2)
    for damaged in (b"", raw[:-50], workbook(swapped=True), workbook(omit=2), workbook("J14", "J15"), workbook('r="4"', 'r="3"'),
                    workbook("<v>84585</v>", "<v>none</v>"), workbook("<v>132758</v>", "")):
        invoke(args, damaged, 6)
    invoke(args, cli.nzfetch.Blocked("refused"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-occupation-income", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
