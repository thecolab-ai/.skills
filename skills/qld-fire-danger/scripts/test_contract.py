#!/usr/bin/env python3
"""Build a synthetic statewide product from a synthetic district."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, SAMPLE, cli, datetime, fixture_checks
from contract_test import audit_skill


def expand(**fields):
    data = {"objectIdFieldName": "OBJECTID", "features": [
        {"attributes": dict(SAMPLE, OBJECTID=i, Area_Name=f"Test {i}")} for i in range(1, 15)
    ]}
    data["features"][0]["attributes"].update(fields)
    return data


def check(code, *args, feed=None, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_json", return_value=feed, side_effect=failure):
        clock.now.return_value = NOW
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"] == cli.SOURCE and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and not result["results"]
    return result


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixture_checks()
    feed = expand()
    assert check(0, feed=feed)["meta"]["returned"] == 56
    match = check(0, "--district", "test 2", "--date", "2026-01-04", feed=feed)
    assert match["results"][0]["fire_danger"] == "No Rating" and match["meta"]["returned"] == 1
    check(2, "--district", "unknown", feed=feed)
    check(2, "--date", "2026-01-01", feed=feed)
    check(2, "--date", "2026-02-29", feed=feed)
    missing = expand()
    del missing["features"][0]["attributes"]["Date1"]
    for bad in ({}, None, missing, dict(feed, features=[]), dict(feed, features=feed["features"][:-1]),
                dict(feed, error={"message": "failure"}), dict(feed, exceededTransferLimit=True),
                expand(OBJECTID=2), expand(Area_Name="Test 3"), expand(Day2="Unknown"),
                expand(Date4=SAMPLE["Date2"]), expand(Date1=None), expand(FMETimeStamp=0),
                expand(FMETimeStamp=SAMPLE["Date1"]), expand(FMETimeStamp=SAMPLE["FMETimeStamp"]+120000)):
        check(6, feed=bad)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
