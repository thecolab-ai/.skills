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
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in (["Brisbane"], [" "], ["logan", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for key in ("</html>", "IKEA Logan", "Restaurant", "Sunday</strong>10:00 am - 7",
                    "26/12/2020", "9:00 am - 4:00 pm", "hnf-store__hidden", "Thursday"):
            fetch.return_value = PAGE.replace(key, "changed")
            assert run("logan")[0] == 6, key
        fetch.return_value = PAGE.replace("</section>", '<a rel="next"></a></section>')
        assert run("logan")[0] == 6
        assert run("perth")[0] == 6
        fetch.return_value = ""
        assert run("logan")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("logan")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("logan")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("logan")[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["schedules", "notices", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
