#!/usr/bin/env python3
"""Offline PLE product checks."""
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
        for args in (["PLE-123"], ["681265/other"], ["681265", "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        bb_page = PAGE.replace("PLE-681265", "BB-633687").replace("/681265/", "/633687/")
        fetch.return_value = bb_page
        for arg in ("633687", "BB-633687"):
            code, doc = run(arg)
            assert code == 0 and doc["meta"]["ple_code"] == "BB-633687"
        fetch.return_value = PAGE
        assert run("681266")[0] == 6
        for key in ("</html>", "Dandenong", "Wangara", "99.00", "AUD", "2 stores", "PLE-681265",
                    "Out of stock", "Model Number</div>HOE0020GL", "viFulfilTabSummary"):
            fetch.return_value = PAGE.replace(key, "changed" if not key.startswith("Model") else "Model Number</div>ABC")
            assert run("681265")[0] == 6, key
        fetch.return_value = "<html>404 The page you requested could not be found!</html>"
        assert run("000000")[0] == 2
        fetch.return_value = PAGE.replace("</html>", "<a class='next page-numbers' href='?p=2'>2</a></html>")
        assert run("681265")[0] == 6
        hidden = "<script>'404 The page you requested could not be found!'</script></html>"
        fetch.return_value = PAGE.replace("</html>", hidden)
        assert run("681265")[0] == 0
        fetch.return_value = ""
        assert run("681265")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run("681265")
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("681265")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("681265")[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "store labels", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
