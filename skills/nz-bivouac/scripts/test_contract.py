#!/usr/bin/env python3
"""Deterministic listing checks."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, STORE, check_fixture


def run(args, code, page=PAGE):
    output = StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    search = ["hire"]
    assert run(search + ["kit"], 0)["meta"]["paging_complete"]
    run(["store", "Unknown"], 2, STORE)
    run(search + ["  "], 2)
    run(search + ["missing"], 2)
    assert run(["store", "0000"], 0, STORE)["meta"]["timezone"] == "Pacific/Auckland"
    assert not cli.stores(STORE, cli.date(2026, 1, 14))[0]["exceptions"]
    try:
        cli.stores(STORE.replace("Closed for repairs", "TBC"), cli.date(2026, 1, 10))
    except ValueError:
        pass
    else:
        raise AssertionError("unverified closure")
    for old, new in (("09:00", "24:00"), ("Monday", "Friday"), ("2026-01-12", "2025-01-12"),
                     ("false", "null"), ("store-card-address", "card"), ("</html>", "")):
        run(["store"], 6, STORE.replace(old, new))
    for old, new in (("ONE DAY", "DAILY"), ("$12", "n/a"), ("NZD", "AUD"), ("<tr>", "<th>")):
        run(search, 6, PAGE.replace(old, new))
    run(search, 6, "")
    run(search, 5, cli.nzfetch.FetchError("timeout"))
    run(search, 4, cli.nzfetch.Blocked("blocked"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(search, 4, limited)["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.datetime(2027, 1, 1, tzinfo=cli.NZ).tzname() == "NZDT"
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["hire rate and deposit", "store exceptions", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
