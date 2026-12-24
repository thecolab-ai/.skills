#!/usr/bin/env python3
"""Offline verification of market, price, part identity and visibility."""
from datetime import datetime
import json
import sys
from unittest.mock import patch

import cli
from smoke_test import PAGE, PART, ROOT, fixture_checks, run
from contract_test import audit_skill


def checks():
    fixture_checks()
    with patch.object(cli, "datetime") as clock, patch.object(cli.nzfetch, "fetch_text") as fetch:
        clock.now.return_value = datetime(2026, 12, 24)
        for args in ([""], ["../product"], ["https://example.org/" + PART], ["cart"], [PART, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.return_value = PAGE
        assert run("different-product")[0] == 6
        fetch.return_value = PAGE.replace("Example filter", "Example filter TWC 220 WP", 1)
        code, data = run(PART)
        assert not code and data["results"][0]["name"] == "5231JA2002A Example filter"
        for old, new in (("</html>", ""), ("2027-", "2025-"), ("canonical", "other"),
                         ("Example filter", "Example seal"), ("5231JA2002A", "other"),
                         ("46.00", ""), ("46.00", "46.01"), ("AUD", "NZD"), ("AUD", "USD"),
                         ("<h4", "<h4 hidden"), ("<h4", "<del><h4"), ("<h4", "<div hidden><h4"),
                         ("<h4", '<div style="opacity:0.00"><h4')):
            fetch.return_value = PAGE.replace(old, new, 1)
            assert run(PART)[0] == 6, old
        fetch.return_value = PAGE.replace("AUD", "NZD").replace(" </h4>", " NZ</h4>")
        with patch.object(cli, "ZoneInfo", side_effect=AssertionError):
            code, data = run(PART)
        assert not code and data["results"][0]["currency"] == "NZD"
        assert str(clock.now.call_args.args[0]) == "Pacific/Auckland"
        for key, field in (("ADQ72910911, ADQ72910901", "replaces"), ("In Stock", "availability")):
            fetch.return_value = PAGE.replace(key, "")
            code, data = run(PART)
            assert not code and data["meta"]["partial"] and data["meta"]["unknown_fields"] == [field]
            assert data["results"][0][field] is None
        fetch.return_value = PAGE.replace("In Stock", "Special Order").replace("InStock", "BackOrder")
        assert run(PART)[1]["results"][0]["availability"] == "Special Order"
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
        code, data = run(PART)
        assert code == 4 and data["error"]["retry_after"] == "45"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run(PART)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(PART)[0] == 5
        fetch.side_effect.status = 404
        assert run(PART)[0] == 2


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    sys.exit(0 if report["ok"] else 1)
