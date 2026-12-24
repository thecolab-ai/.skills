#!/usr/bin/env python3
"""Offline schedule and announcement integrity checks."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def cases():
    page = check_fixture()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page) as fetch:
        for args in (["--day", "today"], [" "]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        for args in (["unknown"], ["--day", "Friday"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.return_value = "<html><ul " + page.split("<ul ", 1)[1]
        assert cli.request([])["meta"]["announcement"] is None
        for old, new in (("TUESDAYS", "WEEKDAYS"), ("8:30AM", "8:65AM"),
                         ("Fitzroy</h2>", "Other</h2>"), ("</li>", ""),
                         ("announcement-bar-text-inner-id", "changed"), ("</html>", ""),
                         ("</ul>", '</ul><a rel="next">')):
            fetch.return_value = page.replace(old, new)
            result = cli.request([])
            assert result["error"]["code"] == 6 and not result["results"], old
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
    result["checks"].append("announcements_venues_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
