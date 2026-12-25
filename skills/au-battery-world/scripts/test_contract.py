#!/usr/bin/env python3
"""Offline Battery World product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["../" + ITEM], ["https://example.org/" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 6
        for key in ("</html>", "Monday to Friday", "8:30am", "Operating Hours", "Conditions apply",
                    "services-section", "postalCode", "openingHoursSpecification", "• Battery Testing"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        for bad in ("<html><title></title></html>", PAGE.replace("</html>", '<a href="?p=2">Next</a></html>'),
                    PAGE.replace("24/12", "31/11"),
                    PAGE.replace("25/12", "24/12"), PAGE.replace("Sunday</strong>", "Monday</strong>")):
            fetch.return_value = bad
            assert run(ITEM)[0] == 6
        fetch.return_value = PAGE.split("<p>Holiday Trading Hours")[0] + '<div class="row services-section">' + (
            PAGE.split('<div class="row services-section">')[1])
        code, doc = run(cli.ROOT + ITEM)
        assert not code and doc["meta"]["holiday_hours"] is None
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["conflicting hours", "conditions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
