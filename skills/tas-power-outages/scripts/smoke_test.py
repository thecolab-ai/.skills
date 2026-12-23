#!/usr/bin/env python3
"""Offline source fixtures and one bounded live request."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


class Python310DateTime(datetime):
    """Model the fractional second restriction before Python 3.11."""
    @classmethod
    def fromisoformat(cls, value):
        clock = value.split("+")[0]
        if "." in clock and len(clock.split(".")[1]) not in (3, 6):
            raise ValueError("Python 3.10 requires three or six fractional digits")
        return super().fromisoformat(value)


def check_fixture():
    sample = json.loads((FIXTURES / "source-sample.json").read_text())
    with patch.object(cli, "datetime", Python310DateTime):
        rows = cli.parse(sample)
        assert cli.timestamp(rows[0]["createdOn"]).microsecond == 940000
        assert cli.timestamp(rows[1]["modifiedOn"]).microsecond == 600000
        assert rows[1]["modifiedOn"] == "2026-12-22T23:53:31.6+11:00"
    with patch.object(cli.nzfetch, "fetch_json", return_value=sample) as fetch:
        assert invoke("--postcode", "7")[0] == 2 and not fetch.called
        code, data = invoke("--area", "isLand")
        assert code == 0 and data["meta"]["listed"] == 2
        row, = data["results"]
        assert row["customer_count"] is None and row["geometry"] is None
        assert "check back" in row["estimatedTimeOfRestoration"]
        assert data["meta"]["latest_data"] == row["modifiedOn"]
        assert invoke("--area", "unknown")[0] == 2
        code, data = invoke("--postcode", "7001")
        assert not code and data["results"][0]["customer_count"] == 25
        code, data = invoke("--area", "north", "--bbox", "147.4,-43,148,-42", "--format", "geojson")
        assert not code and data["meta"]["spatially_excluded_unknown"] == 1
        feature, = data["features"]
        assert feature["geometry"]["coordinates"] == [147.4, -42.8]
        assert invoke("--bbox", "nan,-43,148,-42")[0] == 2
        row = sample[0]
        for bad in ([], {"next": 2}, sample * 2, [{}], [dict(row, postcodes="")],
                    [dict(row, modifiedOn="2026-01-01")], [dict(row, outageCentroid_WKT="POINT (0 0)")]):
            fetch.return_value = bad
            assert invoke()[0] == 6
    for exc, expected in [(cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                          (cli.nzfetch.RateLimited("429", retry_after="30"), 4)]:
        with patch.object(cli.nzfetch, "fetch_json", side_effect=exc):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source rows, filters and failures")
    code, data = invoke()
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["meta"]["listed"] == len(data["results"]) > 0
    print(f"[PASS] live: {len(data['results'])} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
