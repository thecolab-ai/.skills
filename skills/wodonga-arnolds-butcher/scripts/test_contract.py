#!/usr/bin/env python3
"""Offline tests of weekly table integrity, dates and transport errors."""
from datetime import date
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    page = check_fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        for args in (["--section", "none"], [" "]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.request(["missing"])["error"]["code"] == 2
        assert cli.request(["pork", "--section", "bulk"])["error"]["code"] == 2
        for old, new in (("Price / carton", "Price / kg"), ("$4.99 / kg", "$4.99 / pack"),
                         ("Monday 21 to", "Tuesday 21 to"), ("<tbody>", "<tbody><tr>"),
                         ("Lamb and goat", "Lamb"), ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = page.replace(old, new)
            data = cli.request([])
            assert data["error"]["code"] == 6 and not data["results"], old
        periods, _ = cli.parse(page, date(2027, 1, 5))
        assert all("unknown" in w["note"] for w in periods["specials"].values())
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert cli.request([])["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request([])["error"]["code"] == 5


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    cases()
    result["checks"].append("weekly_dates_units_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
