#!/usr/bin/env python3
"""Check ATO-held super tables."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixtures():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.html"
    page = sample.read_text()

    def check(year="2026", body=page, failure=None):
        with patch.object(cli, "datetime", wraps=cli.datetime) as clock, patch.object(
                cli.nzfetch, "fetch_text", return_value=body, side_effect=failure):
            clock.now.return_value = cli.datetime(2026, 12, 23)
            return run(year)

    code, data = check()
    assert code == 0 and data["meta"]["latest_data"] == "2026-08-18"
    assert data["meta"]["financial_year_end"] == "2026-06-30" and data["meta"]["total"] == 10
    assert "warning" not in data["meta"]
    total, age = data["results"][-1], data["results"][1]
    assert total["accounts_thousands"] == 7129 and total["value_aud_millions"] == 6560
    assert age["category"] != age["value_category"] and age["value_aud_millions"] == 525
    assert age["accounts_thousands"] == 120
    assert check("2023")[1]["results"][0]["accounts_thousands"] == 3113
    assert check("2025")[1]["results"][-1]["value_aud_millions"] == 6189
    past = check("2024")[1]
    assert "overview" in past["meta"]["warning"] and past["results"][-1]["accounts_thousands"] == 6778
    for year in ("2022", "2027", "2025-26", "last", ""):
        assert check(year)[0] == 2
    for bad in ("", page[:-10], page.replace("($m)", "($b)"), page.replace("2024", "2028", 1),
                page.replace("3,037", ""), page.replace("2026", "2029", 1),
                page.replace("USM: deceased", "SHA: active", 1), page.replace("Table 3a", "Table 3e"),
                page.replace("</html>", '<a rel="next">Next</a></html>'),
                "\n".join(line for line in page.splitlines() if "USM: deceased" not in line)):
        assert check(body=bad)[0] == 6
    try:
        cli.parse(page, cli.datetime(2028, 1, 1).date())
    except ValueError as exc:
        assert "stale" in str(exc)
    else:
        raise AssertionError("Stale page accepted")
    assert check(failure=cli.nzfetch.Blocked("403"))[0] == 4
    assert check(failure=cli.nzfetch.FetchError("timeout"))[0] == 5
    code, data = check(failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert code == 4 and data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: years, labels, units, failures and total discrepancy")
    code, data = run("2026")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        raise SystemExit(0 if skip else 1)
    assert data["meta"]["paging_complete"] and data["results"][-1]["category"] == "Total"
    print("[PASS] live ATO-held super", data["meta"]["total"])
