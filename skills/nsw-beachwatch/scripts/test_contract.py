#!/usr/bin/env python3
"""Exercise the CLI against captured GeoJSON and malformed responses offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import NOW, SAMPLE, check_fixture


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW.astimezone(tz)


def invoke(*args, code=0, data=None, failure=None):
    if data is None:
        data = json.loads(SAMPLE.read_text())
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_json", return_value=data, side_effect=failure
    ), redirect_stdout(io.StringIO()) as output:
        result = cli.main(list(args))
    obj = json.loads(output.getvalue())
    assert result == code, obj
    meta = obj["meta"]
    assert meta["source_url"] == cli.URL and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert obj["results"] == [] and obj["error"]["code"] == code
    return obj


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    meta = invoke("--site", "beach", "--limit", "1", "--json")["meta"]
    assert meta["truncated"] and meta["total_matches"] == 3 and meta["paging_complete"]
    assert meta["latest_data_kind"] == "forecast" and meta["latest_data"].startswith("2026-12-23")
    missing = invoke("--site", "moruya", "--json")
    assert missing["meta"]["partial"] and missing["meta"]["latest_data_kind"] == "sample"
    assert missing["meta"]["latest_data"].startswith("2026-12-14")
    box = invoke("--bbox=151.4,-33.5,151.5,-33.4", "--format", "geojson")
    assert box["type"] == "FeatureCollection" and len(box["features"]) == 1
    assert box["features"][0]["geometry"]["coordinates"] == [151.4447, -33.44603]
    for args in (["--limit", "0"], ["--site", " "], ["--site", "not a real site"],
                 ["--bbox=151,-34,nan,-33"], ["--bbox=160,-34,140,-33"]):
        invoke(*args, "--json", code=2)
    sample = json.loads(SAMPLE.read_text())
    for change in ({"features": []}, {"next": "page2"}, {"numberMatched": 4},
                   {"features": sample["features"] * 2}):
        invoke("--json", code=6, data={**sample, **change})
    for key, bad in (("pollutionForecast", "changed"), ("latestResultRating", True),
                     ("latestResultObservationDate", "2026-12-01T10:00:00"),
                     ("pollutionForecastTimeStamp", "2030-01-01T00:00:00Z")):
        data = json.loads(SAMPLE.read_text())
        data["features"][1]["properties"][key] = bad
        invoke("--json", code=6, data=data)
    del sample["features"][0]["properties"]["latestResult"]
    invoke("--json", code=6, data=sample)
    sample = json.loads(SAMPLE.read_text())
    p = sample["features"][1]["properties"]
    p["pollutionForecastTimeStamp"] = "2026-12-23T06:00:00+11:00"
    stale = invoke("--site", "newcastle", "--json", data=sample)
    assert stale["meta"]["partial"] and stale["results"][0]["forecast_state"] == "stale"
    assert stale["results"][0]["pollution_forecast"] is None
    # In NSW winter 03:00 UTC is still 13:00, before the afternoon refresh.
    p["latestResultObservationDate"] = "2026-06-02T11:00:00+10:00"
    p["pollutionForecastTimeStamp"] = "2026-06-02T20:00:00Z"
    data = {"type": "FeatureCollection", "features": [sample["features"][1]]}
    for hour, expected in ((3, "current"), (4, "stale"), (15, "stale")):
        now = datetime.fromisoformat(f"2026-06-03T{hour:02}:00:00+00:00")
        assert cli.parse_feed(data, now)[0]["forecast_state"] == expected
    invoke("--json", code=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke("--json", code=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke("--json", code=4, failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
