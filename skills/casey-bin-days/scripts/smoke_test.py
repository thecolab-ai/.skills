#!/usr/bin/env python3
"""Check collection zone groups and labels."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    catalog, page = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    query = ("--suburb", "berwick")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_json") as fetch:
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        for args in ((), ("--suburb", 'a"'), ("--point", "nan,-38"), ("--point", "145"), ("--point", "0,0")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [catalog, page]
        code, result = run(*query)
        assert code == 0 and result["meta"]["multiple_schedules"] and result["meta"]["matched_polygons"] == 4
        a, b = result["results"]
        assert a["polygons"] == 3 and a["wards"] == ["Akoonah", "Grevillea"]
        assert a["glass_week"] == "4" and b["fogo_week"] == "1" and b["recycling_week"] == "2"
        fetch.side_effect = [catalog, page]
        assert run("--point", "145.34,-38.04")[0] == 0
        assert "intersects" in fetch.call_args.args[0]
        fetch.side_effect = [catalog, dict(total_count=0, results=[])]
        code, empty = run("--suburb", "unknown")
        assert code == 0 and empty["results"] == [] and empty["meta"]["matched_polygons"] == 0
        fetch.side_effect = [catalog, dict(total_count=0, results=[], error="unavailable")]
        assert run("--suburb", "unknown")[0] == 6
        first, *rest = page["results"]
        for rows in (rest, [{}, *rest], [dict(first, zonedesc="Monday"), *rest],
                     [dict(first, zonedesc=first["zonedesc"].replace("Glass Week 4", "Glass Week 3")), *rest],
                     [dict(first, suburb="Hallam"), *rest]):
            fetch.side_effect = [catalog, dict(page, results=rows)]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime(2027, 4, 1, tzinfo=timezone.utc)
        fetch.side_effect = [catalog, page]
        old = run(*query)
        assert old[0] == 0
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"
        return old[1]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture collection labels, dates, coverage and failures")
    code, data = run("--suburb", "Warneet")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0 and data["results"][0]["suburb"] == "Warneet"
        print("[PASS] live collection areas", data["meta"]["latest_data"])
