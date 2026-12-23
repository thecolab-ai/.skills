#!/usr/bin/env python3
"""Offline NIAA filter, date, schema and network tests."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def check_cases():
    page = check_fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.request(["--state", "unknown"])["error"]["code"] == 2
        assert cli.request(["--match", " "])["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.request(["--match", "Outback Stores"])["meta"]["returned"] == 2
        assert cli.request(["--state", "NT", "--match", "Palm Island"])["error"]["code"] == 2
        for before, after in (("19 June 2026", "19 June 2024"), ("2026", "2030"), ("Managed By", "Operator"),
                              ("<td>Indulkana</td>", ""), ("Maningrida", ""), ("Queensland", "South Australia"),
                              ("</tr>", ""), ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = page.replace(before, after, 1)
            failure = cli.request([])
            assert failure["error"]["code"] == 6 and not failure["results"]
        fetch.return_value = ""
        assert cli.request([])["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request([])["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request([])["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request([])["error"]["code"] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("state_tables_dates_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
