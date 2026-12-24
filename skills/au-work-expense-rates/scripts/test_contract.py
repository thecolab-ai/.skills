#!/usr/bin/env python3
"""Offline CLI contract and ATO expense checks."""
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
    options = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **options) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        output = io.StringIO()
        with redirect_stdout(output):
            code = cli.main([*args, "--json"])
        result = json.loads(output.getvalue())
        assert code == expected, result
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result["meta"]["source_url"].startswith(cli.BASE)
        if expected:
            assert not result["results"] and result["error"]["code"] == code
        if source is None:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return result


def check():
    pages = check_fixtures()
    car, home = pages["car"], pages["home"]
    args = ["car", "2025-26"]
    result = invoke(args, car, 0)
    assert result["meta"]["listed_years"] == 7 and result["meta"]["latest_data"] == "2026-08-12"
    assert result["results"][0]["cents"] == 88 and result["results"][0]["unit"] == "AUD cents per kilometre"
    assert invoke(args, car.replace("August 2026", "August 2025"), 0)["meta"]["page_over_year_old"]
    row, = invoke(["home", "2024–25"], home, 0)["results"]
    assert row == dict(income_year="2024-25", cents=70, unit="AUD cents per work hour")
    for bad in (["car", "2026"], ["car", "2025-27"], ["petrol", "2025-26"]):
        invoke(bad, None, 2)
    invoke(["home", "2026-27"], home, 2)
    invoke(args, home, 6)
    for broken in ("", car + car, car[:-20], car.replace("2023&ndash;24", "2022&ndash;23"),
                   car.replace("88&nbsp;", ""), car.replace("5,000", ""), car.replace("per car", "per day"),
                   car.replace("per kilometre", "per mile"), car.replace("August 2026", "August 2027"),
                   '<a rel="next">' + car):
        invoke(args, broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-work-expense-rates", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
