#!/usr/bin/env python3
"""Check selected ACT boat ramp and jetty records, then each full inventory."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time
from unittest.mock import patch

import cli


def offline(kind, *args, change=None, year=2026):
    snapshot = json.loads((Path(__file__).resolve().parents[1] / f"tests/fixtures/{kind}.json").read_text())
    view, rows = snapshot["view"], snapshot["rows"]
    column = next(c for c in view["columns"] if c["fieldName"] == "asset_id")
    column["cachedContents"]["non_null"] = str(len(rows))
    if change:
        change(view, rows)
    with patch.object(cli, "fetch", side_effect=[view, rows]), patch.object(cli.time, "sleep"), patch.object(
            cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(year, 12, 23, tzinfo=timezone.utc)
        return cli.lookup([kind, *args])


def check_fixtures():
    ramp, = offline("ramps", "--match", "googong")["results"]
    assert ramp["asset_id"] == "BORA9" and ramp["longitude"] == 149.259736127632
    geo = offline("ramps", "--bbox", "149.05,-35.24,149.08,-35.21", "--format", "geojson")
    feature, = geo["features"]
    assert feature["geometry"]["coordinates"] == [149.063684475849, -35.228277290193]
    data = offline("jetties", "--suburb", "KINGSTON")
    wharf, pier = data["results"]
    assert data["meta"]["partial"] and wharf["handrail"] == "NO HANDRAIL" and wharf["warnings"]
    assert pier["length"] == "15" and pier["width_unit"] == "Metre" and not pier["warnings"]
    missing, = offline("jetties", "--match", "jett21")["results"]
    assert missing["width"] is None and missing["handrail"] is None
    assert offline("ramps", "--suburb", "Unknown")["error"]["code"] == 2
    assert offline("ramps", "--bbox", "nan,0,1,1")["error"]["code"] == 2
    assert offline("ramps", year=2027)["meta"]["stale"]
    assert offline("ramps", year=2025)["error"]["code"] == 6
    for change in (lambda v, r: r.clear(), lambda v, r: r.pop(), lambda v, r: v["columns"].pop(),
                   lambda v, r: v.update(id="wrong")):
        assert offline("ramps", change=change)["error"]["code"] == 6
    for change in (lambda v, r: r[0].pop("width_unit"), lambda v, r: r[0].pop("asset_name"),
                   lambda v, r: r[0]["the_geom"].update(coordinates=[-35, 149])):
        data = offline("jetties", change=change)
        assert data["meta"]["partial"] and data["meta"]["skipped"][0]["id"] == "JETT14"
        assert data["results"] == [pier, missing]
        assert offline("jetties", "--match", "JETT14", change=change)["error"]["code"] == 6
    data = offline("ramps", change=lambda v, r: r[0].update(asset_id=r[1]["asset_id"]))
    assert data["meta"]["skipped_count"] == 2 and data["results"] == [ramp]
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["ramps"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: map filters, handrails, measurements, missing data and outages")
    for kind in cli.TABLES:
        data = cli.lookup([kind])
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP] live", data["error"]["message"])
                return 0
            print("[FAIL] live", data["error"])
            return 1
        assert data["meta"]["paging_complete"] and len(data["results"]) == data["meta"]["total"] > 0
        print("[PASS] live", kind, data["meta"]["total"])
        time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
