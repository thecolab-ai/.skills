#!/usr/bin/env python3
"""Check the finder shape offline and look up a postcode live."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    data = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    def response(value):
        return json.dumps(value).encode(), "application/json", cli.URL

    args = ["--postcode", "0810"]
    with patch.object(cli, "STATES", {"NT"}), patch.object(cli, "MIN_ROWS", 2), \
            patch.object(cli.nzfetch, "fetch_bytes", return_value=response(data)) as fetch:
        out = cli.run(args + ["--limit", "1"])
        assert out["meta"]["truncated"] and out["meta"]["matched"] == 2
        assert out["meta"]["latest_data"] is None and out["meta"]["unnamed_listings"] == 1
        assert cli.run(["clinic"])["results"][0]["postcode"] == "0810"
        geo = cli.run(["--bbox", "130.87,-12.39,130.89,-12.37", "--format", "geojson"])
        assert geo["features"][0]["properties"]["practice"] is None
        assert geo["features"][0]["geometry"]["coordinates"] == [130.88, -12.38]
        for invalid in ([], ["unknown"], ["--postcode", "810"], ["--postcode", "9999"]):
            assert cli.run(invalid)["error"]["code"] == 2
        first, second = data["features"]
        for broken in (dict(data, next=2), {"features": []}, {"features": [first]},
                       {"features": [second, second]}):
            fetch.return_value = response(broken)
            assert cli.run(args)["error"]["code"] == 6
        for broken in (dict(second, address=""), dict(second, state="WA")):
            fetch.return_value = response({"features": [first, broken]})
            assert cli.run(args)["meta"]["skipped_count"] == 1
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(args)["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("offline")
        assert cli.run(args)["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    result = cli.run(["--postcode", "2648"])
    assert "error" not in result, result.get("error")
    assert all(r["postcode"] == "2648" for r in result["results"])
    print("PASS", result["meta"]["listed"], result["results"][0])
