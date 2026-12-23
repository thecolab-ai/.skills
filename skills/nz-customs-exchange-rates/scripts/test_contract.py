#!/usr/bin/env python3
"""Offline Customs lookup and error contracts."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")


def invoke(*args, page=PAGE, failure=None, expected=0):
    out = io.StringIO()
    stamp = "2026-12-20T11:00:00Z"  # midnight NZDT on the first day of column two
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), \
            patch.object(cli, "provenance", return_value=cli.provenance(
                cli.SOURCE_URL, cli.PUBLISHER, retrieved_at=stamp)), redirect_stdout(out):
        code = cli.main(["rates", *args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["retrieved_at"] == stamp and data["meta"]["source_url"] == cli.SOURCE_URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    data = invoke()
    assert data["meta"]["published"] == data["meta"]["returned"] == 6
    assert data["meta"]["latest_data"] == "2027-01-03"
    assert [r["current"] for r in data["results"]] == [False, True] * 3
    for day, rate in [("2026-12-07", "0.54"), ("2026-12-20", "0.54"),
                      ("today", "0.53"), ("2027-01-03", "0.53")]:
        row, = invoke("--code", "usd", "--on", day)["results"]
        assert row["foreign_units_per_nzd"] == rate and row["currency"] == "United States Dollar"
    assert invoke("--code", "JPY", "--on", "today")["results"][0]["foreign_units_per_nzd"] == "85.84"
    for args in (("--code", "ZZZ"), ("--code", ""), ("--on", "2027-01-04"),
                 ("--on", "2026-02-29"), ("--page", "2")):
        invoke(*args, expected=2)
    for page in ("", PAGE[:-20], PAGE + PAGE, PAGE.replace("Currency", "Cost"),
                 PAGE.replace(">JPY<", ">AUD<"), PAGE.replace("85.84", "0"),
                 PAGE.replace("<td>0.54</td>", ""), PAGE.replace("21/12", "22/12"),
                 PAGE.replace('value="Japan"', 'value=""'),
                 PAGE.replace("2026", "2025").replace("2027", "2026")):
        invoke(page=page, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(failure=limited, expected=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
