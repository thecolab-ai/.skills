#!/usr/bin/env python3
"""Exercise the local filters and one live directory read."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main(list(args))
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    with patch.object(cli.nzfetch, "fetch_json") as fetch:
        assert run("--state", "ABC", "--json")[0] == 2
        for box in ("1,2,3", "150,-35,149,-32", "1,nan,3,4"):
            assert run("--bbox", box, "--format", "geojson")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = sample
        code, data = run("--state", "wa", "--other-evs", "--json")
        assert code == 0 and data["meta"]["total_open_au"] == 1
        row, = data["results"]
        assert row["date_opened"] == "2023-02-01" and row["stalls"] == 8
        assert row["max_power_kw"] == 250 and row["other_evs"]
        assert row["hours"] == "09:00 to 18:00" and row["access_notes"] == "Car park"
        code, data = run("--bbox", "116.1,-32.5,117,-32", "--format", "geojson")
        assert code == 0 and data["type"] == "FeatureCollection"
        assert data["features"][0]["geometry"]["coordinates"] == [116.1, -32.5]
        assert run("--bbox", "140,-35,150,-30", "--json")[0] == 2
        assert run("--state", "ACT", "--json")[0] == 2
        fetch.return_value = [dict(sample[0], otherEVs=False)]
        assert run("--other-evs", "--json")[0] == 2
        for bad in ([], sample * 2, {"next": "page2"}, [dict(sample[0], status="NEW")],
                    [dict(sample[0], dateOpened="")], [dict(sample[0], otherEVs="false")],
                    [dict(sample[0], stallCount=0)], [dict(sample[0], gps={})]):
            fetch.return_value = bad
            assert run("--json")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run("--json")
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run("--json")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("--json")[0] == 5


def main():
    fixtures()
    print("[PASS] fixture site coverage, filters, GeoJSON and failures")
    code, data = run("--state", "NSW", "--json")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["state"] == "NSW" and r["directory_status"] == "OPEN"
                                   for r in data["results"])
    print("[PASS] live NSW open listings", len(data["results"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
