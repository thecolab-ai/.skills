#!/usr/bin/env python3
"""Check Tangerine plan prices, speed data and live lookup."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def fixture_page():
    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    data = json.loads(sample.read_text())
    page = (data["table"] + "** Available on FTTP and HFC connections only. "
            'Typical busy speeds are measured between 7-11pm<div class="vff-plans--1 " id="tech-wise-speed">'
            + data["card"] + '<a href="https://www.tangerine.com.au/example">^T&Cs</a>'
            '280Mbps Download /29.5Mbps Upload Typical Evening Speed (7-11pm) '
            'UNLIMITED DATA NO LOCK-IN CONTRACT FREE STANDARD CONNECTION'
            '<a href="https://www.tangerine.com.au/unlimitednbncis">CIS</a>'
            '<a href="https://www.tangerine.com.au/unlimitednbnkfs">KFS</a>'
            '<i title="Typical evening speeds based on customer test results on eero devices between '
            '01/11/2020 to 10/11/2020"></i></div></div>Add a router</html>')
    return page


def fixtures():
    page = fixture_page()
    with patch.object(cli, "fetch_text") as fetch:
        assert run("--unknown")[0] == run("--plan", " ")[0] == 2
        with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError("Australia/Sydney")):
            assert run()[0] == 3
        fetch.assert_not_called()
        fetch.return_value = page
        assert run("--plan", "Tes")[0] == 2
        code, result = run("--plan", "test")
        assert not code and result["meta"]["total"] == 2 and result["meta"]["priced_in_directory"] == 1
        row, = result["results"]
        assert row["card"]["intro_monthly"] == "45.00" and row["card"]["price_monthly"] == "70.00"
        assert row["typical_up"] == "29" and row["card"]["typical_up"] == "29.5"
        assert "Outside" in row["warnings"][0] and "disagree" in row["warnings"][1]
        rows, _ = cli.parse(page, cli.date(2021, 2, 28))
        assert len(rows[0]["warnings"]) == 1 and rows[1]["card"] is None and rows[1]["warnings"]
        for bad in ("", page[:-10], page.replace("Plan name", "Example"), page.replace("45.00", ""),
                    page.replace("45.00", "46.00"),
                    page.replace("300/30", ""), page.replace("Example", "Test"), page.replace("plans--1", "plans--2"),
                    page.replace("2mths", "4mths"), page.replace("28/02/21", "31/12/20"),
                    page.replace("NEW CUSTOMER DISCOUNT", ""), page.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture plans, conditions, dates and errors")
    code, data = run()
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert len(data["results"]) == data["meta"]["total"] and data["meta"]["priced_in_directory"]
    print("[PASS] live Tangerine plans", data["meta"]["total"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
