#!/usr/bin/env python3
"""Offline tool listing checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in (["--page", "0"], ["--page", "1000"], ["--brand", "made-up"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run()[0] == 6
        for key in ("</html>", "640.00", "Item(s)", "AUD", "card-sku", "Clearance", "999.00", 'rel="prev"', "2</a>"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run("--page", "2")[0] == 6, key
        fetch.return_value = ""
        assert run()[0] == 6
        fetch.return_value = PAGE.replace("?page=2", "").replace("prev", "next").replace(
            "#x3D;1", "#x3D;2").replace("2</a>", "1</a>")
        code, doc = run()
        assert not code and doc["meta"]["next_page"] == 2 and not doc["meta"]["paging_complete"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run()
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "paging", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
