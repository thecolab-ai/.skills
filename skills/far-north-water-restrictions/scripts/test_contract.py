#!/usr/bin/env python3
"""Offline Far North council levels checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, fixture


def check(source, expected, *args, now=NOW):
    kwargs = {"side_effect": source} if isinstance(source, Exception) else {"return_value": source}
    with patch.object(cli.nzfetch, "fetch_text", **kwargs) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        if expected == 2:
            fetch.assert_not_called()
        else:
            fetch.assert_called_once()
        return data


def checks():
    good = fixture()
    check(None, 2, "--town", "Keri")
    check(None, 2, "--town", " ")
    result = check(good, 0, "--town", "Rawene")
    assert result["results"] == [{"supply": "Ōmanaia-Rāwene", "level": 2, "rule": "Test rule G."}]
    assert result["meta"]["total"] == 1 and result["meta"]["supplies_checked"] == 8
    for name in ("Ōpua", "PAIHIA", "waitangi", "paihia-opua-waitangi"):
        assert check(good, 0, "--town", name)["results"][0]["rule"] == "Test rule E."
    old = check(good, 0, now=NOW + timedelta(days=31))
    assert "unknown" in old["meta"]["warnings"][-1]
    check(good, 6, now=NOW - timedelta(days=4))
    consistent = check(good.replace("Level 2", "Level 1"), 0)
    assert len(consistent["meta"]["warnings"]) == 1
    for bad in ("", good[:-80], good + good, good.replace("Level 2", "Level 5"),
                good.replace("Ōkaihau", "Kaitāia"), good.replace("Test rule H.", ""),
                good.replace("12:53pm", "12:53am"), good.replace("+13:00", "+12:00"),
                good.replace("dateModified", "datePublished"), good.replace("water restriction level", "rule")):
        check(bad, 6, "--town", "Rawene")
    check(cli.nzfetch.Blocked("403"), 4)
    check(cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["notices", "age", "filter", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
