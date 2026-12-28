#!/usr/bin/env python3
"""Exercise sample assets, failures and live inventories."""
import json
from pathlib import Path
import time
from unittest.mock import patch

import cli


def offline(kind, *args, change=None, count=None, paged=False):
    rows = json.loads((Path(__file__).resolve().parents[1] / f"tests/fixtures/{kind}.json").read_text())
    summary = {"count": count or str(len(rows)), "max_updated_at": max(r[":updated_at"] for r in rows)}
    if change:
        change(rows)
    if paged:
        summary["next"] = 2
    with patch.object(cli, "fetch", side_effect=[[summary], rows]), patch.object(cli.time, "sleep"):
        return cli.lookup([kind, *args])


def check_fixtures():
    assert offline("fitness", paged=True)["error"]["code"] == 6
    record, = offline("fitness", "--match", "rIngS", "--suburb", "Belconnen")["results"]
    assert record["asset_id"] == "FISI237" and record["longitude"] == 149.074348456919
    courts = offline("courts", "--suburb", "watson")["results"]
    assert courts[0]["court_type"] == "HALF COURT" and courts[1]["court_type"] is None
    geo = offline("skate", "--format", "geojson", "--match", "bowl")
    feature, = geo["features"]
    assert feature["geometry"]["type"] == "MultiPolygon" and feature["properties"]["surface_area"] == "126.15830566"
    assert "intersects" in cli.endpoint("fitness", "count(*)", (149, -36, 150, -35))
    assert offline("fitness", "--suburb", "unknown")["error"]["code"] == 2
    assert offline("fitness", "--bbox", "nan,0,1,1")["error"]["code"] == 2
    assert cli.lookup(["gym"])["error"]["code"] == 2
    assert offline("fitness", count="1001")["error"]["code"] == 6
    assert offline("skate", change=lambda r: r.clear())["error"]["code"] == 6
    with patch.object(cli, "fetch", side_effect=[[{"count": "0"}], []]), patch.object(cli.time, "sleep"):
        assert cli.lookup(["fitness", "--bbox", "1,2,3,4"])["results"] == []
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2027, 1, 1, tzinfo=cli.timezone.utc)
        assert offline("fitness")["meta"]["stale"] and not offline("courts")["meta"]["stale"]
    for change in (lambda r: r[0].pop("surface_area_unit"), lambda r: r[0].pop("asset_name"),
                   lambda r: r[0]["the_geom"]["coordinates"][0][0].pop(),
                   lambda r: r[0].update(last_edited_date="2099-01-01T00:00:00Z")):
        data = offline("courts", change=change)
        assert data["meta"]["partial"] and data["meta"]["skipped"][0]["id"] == "BSKT58"
        assert data["results"] == courts[1:]
        assert offline("courts", "--match", "BSKT58", change=change)["error"]["code"] == 6
    data = offline("fitness", change=lambda r: r[0].update(asset_id=r[1]["asset_id"]))
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["asset_id"] == "FISI371"
    for exc, code in [(cli.nzfetch.RateLimited("429", retry_after="30"), 4),
                      (cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli, "fetch", side_effect=exc):
            failure = cli.lookup(["skate"])
            assert failure["error"]["code"] == code and not failure["results"]
            if isinstance(exc, cli.nzfetch.RateLimited):
                assert failure["error"]["retry_after"] == "30"


def main():
    check_fixtures()
    print("[PASS] fixture: inventory fields, filtering, incomplete data and outages")
    for kind in cli.SETS:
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
