#!/usr/bin/env python3
"""Check ABS boundaries and one live point."""
import io
import json
from contextlib import redirect_stdout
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
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    feature = sample["features"][0]
    query = ("--point", "151.215,-33.857")
    with patch.object(cli.nzfetch, "fetch_json") as fetch:
        for args in ((), ("--point", "nan,0"), ("--point", "3,95"), ("--bbox", "2,3,1,1"),
                     ("--search", "%"), ("--search", "123"), ("--search", " ")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [{"count": 1}, sample]
        code, result = run(*query)
        assert code == 0 and result["meta"]["latest_data"] == "2026"
        assert result["results"][0]["area_sq_km"] == 26.6895
        assert "geometry=151.215%2C-33.857" in fetch.call_args.args[0]
        fetch.side_effect = [{"count": 0}]
        assert run("--search", "unknown")[0] == 2
        fetch.side_effect = [{"count": 6}]
        assert run("--search", "A", "--format", "geojson")[0] == 2
        for bad in (dict(sample, exceededTransferLimit=True), {"error": {}}, dict(sample, features=[]),
                    dict(sample, features=[dict(feature, properties={})])):
            fetch.side_effect = [{"count": 1}, bad]
            assert run(*query)[0] == 6
        fetch.side_effect = [{"count": 2}, sample]
        assert run(*query)[0] == 6
        ring = [[151,-34], [152,-34], [152,-33], [151,-34]]
        feature["geometry"] = {"type": "Polygon", "coordinates": [ring]}
        fetch.side_effect = [{"count": 1}, sample]
        code, geo = run("--bbox", "151,-34,152,-33", "--format", "geojson")
        assert code == 0 and geo["features"][0]["geometry"]["coordinates"] == [ring]
        assert "esriGeometryEnvelope" in fetch.call_args.args[0]
        ring.pop()
        fetch.side_effect = [{"count": 1}, sample]
        assert run("--search", "17200", "--format", "geojson")[0] == 6
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"


def main():
    fixtures()
    print("[PASS] fixture attributes, coordinates, polygon integrity, counts, transfer limits and failures")
    code, result = run("--point", "151.215,-33.857")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["total_count"] == 1 and result["results"][0]["lga_code"] == "17200"
    print("[PASS] live ABS LGA at Sydney point")


if __name__ == "__main__":
    main()
