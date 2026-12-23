#!/usr/bin/env python3
"""Offline store directory checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE):
        assert run()[0] == 6
    with patch.object(cli, "STORES", {"Ashtonfield", "Penrith"}), patch.object(
            cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in (["--state", "XY"], [" "], ["--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("unknown suburb")[0] == 2
        for key in ("</html>", "Open 7 days", "Landscape:", "8:00am", "New South Wales", "Penrith", "View Store"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run()[0] == 6, key
        for change in (PAGE.replace("</html>", '<a rel="next">Next</a></html>'),
                       PAGE.replace("Open 7 days", "Open 7 days except Christmas Day 2020")):
            fetch.return_value = change
            assert run()[0] == 6
        fetch.return_value = ""
        assert run()[0] == 6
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
        result["checks"].extend(["schedules", "notices", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
