#!/usr/bin/env python3
"""Offline CLI contract and ATO health insurance checks."""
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
    page, rates = pages["surcharge"], pages["rebate"]
    args = ["surcharge", "2026-27"]
    result = invoke(args, page, 0)
    assert result["meta"]["latest_data"] == "2026-06-22"
    assert result["results"][2]["medicare_levy_surcharge"] == "1.25%"
    assert invoke(["rebate", "2026-06-30"], rates, 0)["meta"]["income_year"] == "2025–26"
    assert invoke(["rebate", "2026-07-01"], rates, 0)["results"][0]["single_aud"] == "$105,000 or less"
    invoke(["rebate", "2027-04-01"], rates, 2)
    invoke(["rebate", "2026-02-29"], None, 2)
    invoke(["surcharge", "2027-28"], page, 2)
    invoke(["surcharge", "2026-28"], None, 2)
    invoke(["unknown", "2026-27"], None, 2)
    for broken in ("", page + page, page.replace("Threshold", "Taxable"), page.replace("1.25%", "-"),
                   page.replace("$123,001", "$123,002"), page.replace("$328,001", "$328,000"),
                   page.replace("June 2026", "June 2030"), page.replace("$1,500", "$1,600"),
                   page.split("</table>")[0], page + '<a rel="next">Next</a>'):
        invoke(args, broken, 6)
    for broken in (rates.replace("24.118%", "np"), rates.replace("oldest", "youngest"),
                   rates.replace("Under 65", "Under 66"), rates.replace("Tier 1", "Tier X")):
        invoke(["rebate", "2026-12-23"], broken, 6)
    invoke(args, cli.nzfetch.Blocked("blocked"), 4)
    invoke(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(args, limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check()
        report["checks"].extend(["au-health-insurance-tiers", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
