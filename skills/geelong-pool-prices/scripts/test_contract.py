#!/usr/bin/env python3
"""Reject wrong venues, shifted prices and stale price lists."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, SAMPLE, check_fixture
from contract_test import run_contract_test


def reject(body, today=date(2026, 12, 23)):
    try:
        cli.parse(body, "Leisurelink", today)
    except ValueError:
        return
    raise AssertionError("Expected malformed or expired price page to fail")


def check():
    check_fixture()
    reject(PAGE, date(2027, 7, 1))
    reject(PAGE, date(2026, 6, 30))
    for before, after in [("Leisurelink", "BASC"), ("Wednesday", "Thursday"), ("$6.02", "$6"),
                          ("$5.01", ""), ("</html>", ""), ("alert-warning", "new"),
                          ("</table>", "<td>extra</td></table>"), ("Swim Concession", "Swim Adult"),
                          ("Free", "<s>Free</s>"), ("</html>", "Load more</html>"),
                          ("</html>", "<link href='?p=2' rel=next></html>"),
                          ("</html>", '<a href="?p=2">Next</a></html>')]:
        reject(PAGE.replace(before, after))
    for row in SAMPLE["table"][2:]:
        reject(PAGE.replace(row, ""))
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_text", side_effect=exc), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["lara", "--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "20"


if __name__ == "__main__":
    check()
    print("[PASS] venue, expiry, headings, cell alignment and errors")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
