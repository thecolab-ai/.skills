#!/usr/bin/env python3
"""Exercise receiver messages offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from smoke_test import NOW, expand, cli, datetime, fixture_checks
from contract_test import audit_skill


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
    found = check(0, "--beach", "sharpes beach", feed=feed)
    assert found["meta"]["partial"] and found["meta"]["returned"] == found["meta"]["feed_total"] == 1
    geo = check(0, "--bbox", "153,-30,154,-28", "--format", "geojson", feed=feed)
    assert geo["features"][0]["geometry"]["coordinates"] == [153.610383, -28.83348172]
    check(2, "--beach", "Unknown", feed=feed)
    check(2, "--beach", "Test 3", feed=feed)
    check(2, "--bbox", "1,2,3,4", feed=feed)
    check(2, "--bbox", "nan,2,3,4", feed=feed)
    raw = json.dumps(feed)
    for old, new in (("2026-12-23", "2026-12-20"), ("2026-12-23", "2026-12-24"),
                     ("Tagged shark detection", "Other"), ("_notifications", "entries"),
                     ("153.610383", "null"), ('"notifications": 1', '"notifications": 2'),
                     ('"id": 198', '"id": 2'), ("CRS84", "other")):
        check(6, feed=json.loads(raw.replace(old, new)))
    for bad in (None, {}, dict(feed, features=[]), dict(feed, features=feed["features"][:-1]),
                dict(feed, next="page2"), dict(feed, exceededTransferLimit=True)):
        check(6, feed=bad)
    first = feed["features"][0]["properties"]
    first["notifications"] = 2
    first["_notifications"] *= 2
    check(6, feed=feed)
    first.update(notifications=1, _notifications=[])
    check(6, feed=feed)
    check(4, failure=cli.nzfetch.Blocked("403"))
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    assert check(4, failure=cli.nzfetch.RateLimited("429", retry_after="120"))["error"]["retry_after"] == "120"
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
