#!/usr/bin/env python3
"""Offline Makita promotion checks."""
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
        for args in (["--page", "2"], ["--model", ""], ["--model", "a/b"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for value in ("DK0248", "unknown", "DK0114G209A"):
            assert run("--model", value)[0] == 2
        for key in ("</html>", "bgm-promotion-banner", "APPLICABLE MODELS", "PROMOTION PERIOD",
                    "FINAL CLAIM DATE", "01/10/2026", "bgm-bonus-models", "/service-support/202610a"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run()[0] == 6, key
        for bad in (PAGE.replace("15/02/2027", "31/02/2027"), PAGE.replace("15/02/2027", "01/01/2027"),
                    PAGE.replace("DK0114G209", "DK0248G201"), PAGE.replace("/images/", "/private/"),
                    PAGE.replace("support/202609a", "support/202610a"), PAGE + '<a rel="next">', "",
                    PAGE.replace("</html>", '<a href="/two"><span>Next</span></a></html>')):
            fetch.return_value = bad
            assert run()[0] == 6
        for wrong in ("dateModified", "2025-01-14", '"Article"', "mainEntityOfPage", cli.ROOT):
            fetch.return_value = PAGE.replace(wrong, "unknown", 1)
            code, doc = run()
            assert not code and doc["meta"]["latest_data"] is None
        fetch.return_value = PAGE.replace("2026", "2016").replace("2027", "2017")
        code, doc = run()
        assert not code and "may have ended" in doc["meta"]["note"]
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
        result["checks"].extend(["model groups and dates", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
