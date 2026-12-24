#!/usr/bin/env python3
"""Test 2024 NT distribution of preferences and source failure handling."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(expected, payload=SAMPLE, args=("BLAIN",)):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=[payload]):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    check_fixture()
    data = invoke(0)
    row, = data["results"]
    assert row["enrolled"] == 10000 and row["total_counted"] == 5000 and row["formal"] == 4000
    assert row["elected"] == "Candidate B (Y)"
    assert row["counts"][1]["excluded"] == "Candidate A (X)"
    assert data["meta"]["latest_data"].endswith("+09:30") and data["meta"]["counts_read"] == 2
    for args in (["missing"], [".."], [" "], ["Blain", "--page", "2"]):
        invoke(2, args=args)
    for k, v in (("2024-territory", "2020-territory"), ("2024-09", "2020-09"), ("Quota", "Total"),
                 ("5,000", "5,001"), ("2,050", "2,049"), ("-500", "-499"), ("1,700", "1,601"),
                 ("2,001", "2,000"), ("1000", ""), ("</html>", ""), ("Progressive", ""),
                 ("B (Y) elected", "C (Z) elected"), ("count 2", "count 1"),
                 ("</html>", '<link rel="next"></html>'), ("</html>", "<link href='?p=2' rel='next'></html>")):
        assert k in SAMPLE
        invoke(6, SAMPLE.replace(k, v, 1))
    invoke(6, "")
    # The page must come from the address asked for, for every division.
    with patch.object(cli.nzfetch, "fetch_text", side_effect=cli.nzfetch.WrongPage("redirected")) as fetch:
        assert cli.run(["Daly"])["error"]["code"] == 6
        assert fetch.call_args.args == (cli.ROOT + "/daly",) and fetch.call_args.kwargs["same_page"]
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke(4, limited)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].append("division, totals, dates, preferences, upstream failures")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
